#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <oleauto.h>
#include <tlhelp32.h>
#include <xamlOM.h>
#include <wrl/client.h>
#include <wrl/implements.h>
#include <aclapi.h>
#include <sddl.h>
#include <vector>
#include <string>
#include <mutex>
#include <cstdint>
#include <cstdio>
#include <cstdarg>

using namespace Microsoft::WRL;

struct SharedTaskbarState {
    bool enabled;
    float opacity;
    uint32_t seq;
};

struct TargetElement {
    InstanceHandle handle;
    bool isLeafBg;
};

static const wchar_t* SHM_NAME = L"Local\\GlassDeckTaskbarConfig";
static const wchar_t* LOG_PATH = L"C:\\Users\\Public\\glassdeck_tap.log";
static const wchar_t* RUNTIME_DLL_PATH = L"C:\\Users\\Public\\glassdeck_tap_runtime.dll";
static HANDLE g_hMap = nullptr;
static SharedTaskbarState* g_pState = nullptr;
static HMODULE g_hSelf = nullptr;

typedef HRESULT(WINAPI* PFN_InitializeXamlDiagnosticsEx)(
    LPCWSTR endPointName,
    DWORD pid,
    LPCWSTR wszDllXamlDiagnostics,
    LPCWSTR wszTAPDllName,
    CLSID tapClsid,
    LPCWSTR wszInitializationData
);

// {7D4A1B2C-8E9F-4A10-B123-456789ABCDEF}
static const GUID CLSID_GlassDeckTap = {
    0x7d4a1b2c, 0x8e9f, 0x4a10, { 0xb1, 0x23, 0x45, 0x67, 0x89, 0xab, 0xcd, 0xef }
};

static void WriteDebugLog(const char* fmt, ...) {
    FILE* f = nullptr;
    if (_wfopen_s(&f, LOG_PATH, L"a") == 0 && f) {
        fprintf(f, "[PID %lu] ", GetCurrentProcessId());
        va_list args;
        va_start(args, fmt);
        vfprintf(f, fmt, args);
        va_end(args);
        fprintf(f, "\n");
        fclose(f);
    }
}

static void GrantSidAccess(const wchar_t* path, const wchar_t* sidStr) {
    PSID pSid = nullptr;
    if (!ConvertStringSidToSidW(sidStr, &pSid)) return;

    EXPLICIT_ACCESSW ea = {};
    ea.grfAccessPermissions = GENERIC_READ | GENERIC_EXECUTE;
    ea.grfAccessMode = GRANT_ACCESS;
    ea.grfInheritance = NO_INHERITANCE;
    ea.Trustee.TrusteeForm = TRUSTEE_IS_SID;
    ea.Trustee.ptstrName = (LPWSTR)pSid;

    PACL pOldDacl = nullptr, pNewDacl = nullptr;
    PSECURITY_DESCRIPTOR pSD = nullptr;
    if (GetNamedSecurityInfoW(path, SE_FILE_OBJECT, DACL_SECURITY_INFORMATION, nullptr, nullptr, &pOldDacl, nullptr, &pSD) == ERROR_SUCCESS) {
        if (SetEntriesInAclW(1, &ea, pOldDacl, &pNewDacl) == ERROR_SUCCESS) {
            SetNamedSecurityInfoW((LPWSTR)path, SE_FILE_OBJECT, DACL_SECURITY_INFORMATION, nullptr, nullptr, pNewDacl, nullptr);
            LocalFree(pNewDacl);
        }
        LocalFree(pSD);
    }
    LocalFree(pSid);
}

static bool GetExplorerModulePath(DWORD pid, const wchar_t* moduleName, wchar_t* outPath, size_t maxLen) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return false;

    MODULEENTRY32W me = {};
    me.dwSize = sizeof(me);
    bool found = false;
    if (Module32FirstW(snap, &me)) {
        do {
            if (_wcsicmp(me.szModule, moduleName) == 0) {
                wcsncpy_s(outPath, maxLen, me.szExePath, _TRUNCATE);
                found = true;
                break;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return found;
}

bool InitSharedMemory(bool create) {
    if (g_pState) return true;
    if (create) {
        g_hMap = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(SharedTaskbarState), SHM_NAME);
    } else {
        g_hMap = OpenFileMappingW(FILE_MAP_ALL_ACCESS, FALSE, SHM_NAME);
    }
    if (!g_hMap) return false;
    g_pState = (SharedTaskbarState*)MapViewOfFile(g_hMap, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(SharedTaskbarState));
    return g_pState != nullptr;
}

class GlassDeckVisualTreeTap : public RuntimeClass<
    RuntimeClassFlags<ClassicCom>,
    IObjectWithSite,
    IVisualTreeServiceCallback> {
private:
    ComPtr<IVisualTreeService> m_treeService;
    std::vector<TargetElement> m_targets;
    std::mutex m_mtx;
    HANDLE m_workerThread = nullptr;
    bool m_running = true;
    int m_loggedCount = 0;

    InstanceHandle CreateXamlInstance(const wchar_t* typeName, const wchar_t* valueStr) {
        if (!m_treeService) return 0;
        BSTR bType = SysAllocString(typeName);
        BSTR bVal = SysAllocString(valueStr);
        InstanceHandle handle = 0;
        HRESULT hr = m_treeService->CreateInstance(bType, bVal, &handle);
        SysFreeString(bType);
        SysFreeString(bVal);
        return SUCCEEDED(hr) ? handle : 0;
    }

    InstanceHandle CreateSolidBrush(const wchar_t* colorHex) {
        InstanceHandle brush = CreateXamlInstance(L"Microsoft.UI.Xaml.Media.SolidColorBrush", colorHex);
        if (brush) return brush;
        return CreateXamlInstance(L"Windows.UI.Xaml.Media.SolidColorBrush", colorHex);
    }

    void ApplyBrushToTargets(bool enabled, float opacity) {
        std::lock_guard<std::mutex> lock(m_mtx);
        if (!m_treeService) return;

        uint8_t alpha = enabled ? (uint8_t)(opacity * 235.0f) : 210;
        wchar_t colorHex[16];
        swprintf_s(colorHex, L"#%02X0F141A", alpha);

        wchar_t opBuf[32];
        swprintf_s(opBuf, L"%.3f", enabled ? (double)opacity : 1.0);

        for (const auto& target : m_targets) {
            unsigned int propCount = 0;
            PropertyChainSource* sources = nullptr;
            unsigned int valCount = 0;
            PropertyChainValue* values = nullptr;

            if (SUCCEEDED(m_treeService->GetPropertyValuesChain(target.handle, &propCount, &sources, &valCount, &values))) {
                for (unsigned int i = 0; i < valCount; ++i) {
                    if (!values[i].PropertyName) continue;

                    if (wcscmp(values[i].PropertyName, L"Background") == 0 ||
                        wcscmp(values[i].PropertyName, L"Fill") == 0) {
                        InstanceHandle brush = CreateSolidBrush(colorHex);
                        if (brush) {
                            m_treeService->SetProperty(target.handle, brush, values[i].Index);
                        }
                    } else if (target.isLeafBg && wcscmp(values[i].PropertyName, L"Opacity") == 0) {
                        InstanceHandle valHandle = CreateXamlInstance(L"System.Double", opBuf);
                        if (valHandle) {
                            m_treeService->SetProperty(target.handle, valHandle, values[i].Index);
                        }
                    }
                }
                CoTaskMemFree(sources);
                CoTaskMemFree(values);
            }
        }
    }

    static DWORD WINAPI SyncThreadProc(LPVOID param) {
        auto* self = static_cast<GlassDeckVisualTreeTap*>(param);
        uint32_t lastSeq = 0xFFFFFFFF;
        bool lastEnabled = false;

        while (self->m_running) {
            if (InitSharedMemory(false) && g_pState) {
                if (g_pState->seq != lastSeq || g_pState->enabled != lastEnabled) {
                    lastSeq = g_pState->seq;
                    lastEnabled = g_pState->enabled;
                    self->ApplyBrushToTargets(g_pState->enabled, g_pState->opacity);
                }
            }
            Sleep(80);
        }
        return 0;
    }

public:
    GlassDeckVisualTreeTap() {
        WriteDebugLog("GlassDeckVisualTreeTap constructed inside explorer.exe!");
        m_workerThread = CreateThread(nullptr, 0, SyncThreadProc, this, 0, nullptr);
    }

    ~GlassDeckVisualTreeTap() {
        m_running = false;
        if (m_workerThread) {
            WaitForSingleObject(m_workerThread, 500);
            CloseHandle(m_workerThread);
        }
    }

    IFACEMETHODIMP SetSite(IUnknown* pUnkSite) override {
        if (pUnkSite) {
            pUnkSite->QueryInterface(IID_PPV_ARGS(&m_treeService));
            if (m_treeService) {
                HRESULT hr = m_treeService->AdviseVisualTreeChange(this);
                WriteDebugLog("AdviseVisualTreeChange hr=0x%08X", hr);
            }
        } else if (m_treeService) {
            m_treeService->UnadviseVisualTreeChange(this);
            m_treeService.Reset();
        }
        return S_OK;
    }

    IFACEMETHODIMP GetSite(REFIID riid, void** ppvSite) override {
        if (!m_treeService) return E_FAIL;
        return m_treeService.CopyTo(riid, ppvSite);
    }

    IFACEMETHODIMP OnVisualTreeChange(ParentChildRelation relation, VisualElement element, VisualMutationType mutationType) override {
        if (mutationType == Add && element.Type) {
            const wchar_t* name = element.Name ? element.Name : L"";
            if (m_loggedCount < 80) {
                WriteDebugLog("Tree Add: Name='%ls' Type='%ls'", name, element.Type);
                m_loggedCount++;
            }

            bool isLeafBg =
                wcscmp(name, L"BackgroundFill") == 0 ||
                wcscmp(name, L"BackgroundStroke") == 0;

            bool isContainerBg =
                wcsstr(element.Type, L"TaskbarFrame") != nullptr ||
                wcscmp(name, L"RootGrid") == 0;

            if (isLeafBg || isContainerBg) {
                {
                    std::lock_guard<std::mutex> lock(m_mtx);
                    m_targets.push_back({ element.Handle, isLeafBg });
                }
                if (InitSharedMemory(false) && g_pState && g_pState->enabled) {
                    ApplyBrushToTargets(true, g_pState->opacity);
                }
            }
        } else if (mutationType == Remove) {
            std::lock_guard<std::mutex> lock(m_mtx);
            for (auto it = m_targets.begin(); it != m_targets.end(); ++it) {
                if (it->handle == element.Handle) {
                    m_targets.erase(it);
                    break;
                }
            }
        }
        return S_OK;
    }
};

class TapClassFactory : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IClassFactory> {
public:
    IFACEMETHODIMP CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppvObject) override {
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        ComPtr<GlassDeckVisualTreeTap> tap = Make<GlassDeckVisualTreeTap>();
        return tap.CopyTo(riid, ppvObject);
    }
    IFACEMETHODIMP LockServer(BOOL) override { return S_OK; }
};

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    WriteDebugLog("DllGetClassObject called!");
    if (IsEqualCLSID(rclsid, CLSID_GlassDeckTap)) {
        ComPtr<TapClassFactory> factory = Make<TapClassFactory>();
        return factory.CopyTo(riid, ppv);
    }
    return CLASS_E_CLASSNOTAVAILABLE;
}

STDAPI DllCanUnloadNow() {
    return S_FALSE;
}

extern "C" __declspec(dllexport) long StartTaskbarHookEx() {
    if (!InitSharedMemory(true)) return E_FAIL;
    g_pState->enabled = true;
    g_pState->opacity = 0.0f;
    g_pState->seq++;

    HWND hTaskbar = FindWindowW(L"Shell_TrayWnd", nullptr);
    if (!hTaskbar) return E_HANDLE;

    DWORD explorerPid = 0;
    GetWindowThreadProcessId(hTaskbar, &explorerPid);
    if (!explorerPid) return E_INVALIDARG;

    wchar_t dllPath[MAX_PATH] = { 0 };
    GetModuleFileNameW(g_hSelf, dllPath, MAX_PATH);

    CopyFileW(dllPath, RUNTIME_DLL_PATH, FALSE);
    GrantSidAccess(RUNTIME_DLL_PATH, L"S-1-15-2-1");
    GrantSidAccess(RUNTIME_DLL_PATH, L"S-1-15-2-2");

    // 1. Try WinUI 3 endpoint (WinUIVisualDiagConnection1) via Windows.UI.Xaml.dll
    HMODULE hXaml = LoadLibraryW(L"Windows.UI.Xaml.dll");
    if (hXaml) {
        auto pfnInit = (PFN_InitializeXamlDiagnosticsEx)GetProcAddress(hXaml, "InitializeXamlDiagnosticsEx");
        if (pfnInit) {
            HRESULT hr = pfnInit(L"WinUIVisualDiagConnection1", explorerPid, L"", RUNTIME_DLL_PATH, CLSID_GlassDeckTap, L"");
            WriteDebugLog("Windows.UI.Xaml -> WinUIVisualDiagConnection1 hr=0x%08X", hr);
            if (SUCCEEDED(hr)) return hr;
        }
    }

    // 2. Try Microsoft.UI.Xaml.Internal.dll inside explorer's CBS directory
    wchar_t winuiPath[MAX_PATH] = { 0 };
    if (GetExplorerModulePath(explorerPid, L"Microsoft.UI.Xaml.dll", winuiPath, MAX_PATH)) {
        std::wstring internalDll(winuiPath);
        size_t slash = internalDll.find_last_of(L"\\/");
        if (slash != std::wstring::npos) {
            internalDll = internalDll.substr(0, slash + 1) + L"Microsoft.UI.Xaml.Internal.dll";
            HMODULE hInternal = LoadLibraryExW(internalDll.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
            if (hInternal) {
                auto pfnInternalInit = (PFN_InitializeXamlDiagnosticsEx)GetProcAddress(hInternal, "InitializeXamlDiagnosticsEx");
                if (pfnInternalInit) {
                    HRESULT hr = pfnInternalInit(L"WinUIVisualDiagConnection1", explorerPid, L"", RUNTIME_DLL_PATH, CLSID_GlassDeckTap, L"");
                    WriteDebugLog("Microsoft.UI.Xaml.Internal -> WinUIVisualDiagConnection1 hr=0x%08X", hr);
                    if (SUCCEEDED(hr)) return hr;
                }
            }
        }
    }

    // 3. Fallback to UWP VisualDiagConnection1
    if (hXaml) {
        auto pfnInit = (PFN_InitializeXamlDiagnosticsEx)GetProcAddress(hXaml, "InitializeXamlDiagnosticsEx");
        if (pfnInit) {
            HRESULT hr = pfnInit(L"VisualDiagConnection1", explorerPid, L"", RUNTIME_DLL_PATH, CLSID_GlassDeckTap, L"");
            WriteDebugLog("Fallback VisualDiagConnection1 hr=0x%08X", hr);
            return hr;
        }
    }
    return E_FAIL;
}

extern "C" __declspec(dllexport) bool StartTaskbarHook() {
    return SUCCEEDED(StartTaskbarHookEx());
}

extern "C" __declspec(dllexport) void UpdateTaskbarConfig(bool enabled, float opacity) {
    if (!InitSharedMemory(true)) return;
    g_pState->enabled = enabled;
    g_pState->opacity = opacity;
    g_pState->seq++;
}

extern "C" __declspec(dllexport) void StopTaskbarHook() {
    if (InitSharedMemory(true)) {
        g_pState->enabled = false;
        g_pState->opacity = 1.0f;
        g_pState->seq++;
    }
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hSelf = hModule;
        DisableThreadLibraryCalls(hModule);
        WriteDebugLog("DLL_PROCESS_ATTACH");
    }
    return TRUE;
}
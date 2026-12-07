# Wallpaper Engine Py Background

import ctypes, os, sys, threading, time
from ctypes import wintypes

if getattr(sys, "frozen", False):
    _BASE_DIR = os.path.dirname(sys.executable)
else:
    _BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

os.environ["PATH"] = _BASE_DIR + os.pathsep + os.environ.get("PATH", "")

try:
    import mpv
    HAS_MPV = True
except (ImportError, OSError):
    mpv = None
    HAS_MPV = False

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsZoomed.restype = wintypes.BOOL
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.BOOL]
user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.OpenInputDesktop.restype = wintypes.HANDLE
user32.CloseDesktop.argtypes = [wintypes.HANDLE]
kernel32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
psapi.EmptyWorkingSet.restype = wintypes.BOOL

try:
    user32.SetProcessDPIAware()
except Exception:
    pass

WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_CLIPSIBLINGS = 0x04000000
WS_CLIPCHILDREN = 0x02000000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
SW_SHOW = 5
SW_HIDE = 0
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SPI_SETDESKWALLPAPER = 0x0014
SPIF_SENDCHANGE = 0x0002
DESKTOP_SWITCHDESKTOP = 0x0100


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),       # 0 = Offline (Battery), 1 = Online (AC)
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),   # 1 = Battery Saver ON
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def trim_working_set():
    try:
        psapi.EmptyWorkingSet(kernel32.GetCurrentProcess())
    except Exception:
        pass


def is_workstation_locked() -> bool:
    h_desk = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    if not h_desk:
        return True
    user32.CloseDesktop(h_desk)
    return False


def is_power_paused(pause_on_saver: bool, pause_on_battery: bool) -> bool:
    if not (pause_on_saver or pause_on_battery):
        return False
    status = SYSTEM_POWER_STATUS()
    if kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        if pause_on_saver and status.SystemStatusFlag == 1:
            return True
        if pause_on_battery and status.ACLineStatus == 0:
            return True
    return False


def setup_desktop_layer() -> tuple[int, int]:
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return 0, 0

    result = ctypes.c_ulong()
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0x0000, 1000, ctypes.byref(result))
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0x0000, 1000, ctypes.byref(result))

    def_view_parent = 0
    workerw = 0

    def enum_proc(hwnd, _lparam):
        nonlocal def_view_parent, workerw
        def_view = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
        if def_view:
            def_view_parent = hwnd
            sib = user32.FindWindowExW(None, hwnd, "WorkerW", None)
            if sib:
                workerw = sib
            return False
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(WNDENUMPROC(enum_proc), 0)

    if not workerw:
        child_w = user32.FindWindowExW(progman, None, "WorkerW", None)
        workerw = child_w if child_w else progman
        if not def_view_parent:
            def_view_parent = progman

    user32.ShowWindow(workerw, SW_SHOW)
    return workerw, def_view_parent


def is_foreground_maximized() -> bool:
    fg = user32.GetForegroundWindow()
    if not fg or not user32.IsWindowVisible(fg):
        return False

    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(fg, buf, 64)
    if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False

    if user32.IsZoomed(fg):
        return True

    rect = wintypes.RECT()
    if user32.GetWindowRect(fg, ctypes.byref(rect)):
        screen_w = user32.GetSystemMetrics(0)
        screen_h = user32.GetSystemMetrics(1)
        return (rect.right - rect.left) >= int(screen_w * 0.96) and (rect.bottom - rect.top) >= int(screen_h * 0.94)

    return False


class WallpaperEngine:
    def __init__(self, storage):
        self.storage = storage
        self._lock = threading.Lock()
        self._wake_event = threading.Event()
        self._running = False
        self._thread = None
        self._player = None
        self._host_hwnd = 0
        self._parent_hwnd = 0
        self._current_video = ""
        self._verified_video = ""
        self._current_fps = None
        self._current_fit = None
        self._current_muted = None
        self._current_volume = None
        self._is_paused = False

    @property
    def is_available(self) -> bool:
        return HAS_MPV

    @property
    def is_playing(self) -> bool:
        return self._player is not None and bool(self._current_video) and not self._is_paused

    def start(self):
        if self._running or not HAS_MPV:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        self._wake_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def apply_once(self):
        """Thread-safe wake signal called by _watch_settings when settings.yml changes."""
        self._wake_event.set()

    def _create_host_window(self, parent_hwnd: int) -> int:
        width = user32.GetSystemMetrics(0)
        height = user32.GetSystemMetrics(1)

        hwnd = user32.CreateWindowExW(
            WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW,
            "Static",
            "PaperDeskWallpaperHost",
            WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS | WS_CLIPCHILDREN,
            0,
            0,
            width,
            height,
            parent_hwnd,
            None,
            None,
            None,
        )

        def_view = user32.FindWindowExW(parent_hwnd, None, "SHELLDLL_DefView", None)
        if def_view and hwnd:
            user32.SetWindowPos(
                hwnd,
                def_view,
                0,
                0,
                width,
                height,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )

        user32.ShowWindow(hwnd, SW_SHOW)
        user32.UpdateWindow(hwnd)
        return hwnd

    def _init_player(self):
        if self._player is not None or not HAS_MPV:
            return

        parent_hwnd, _ = setup_desktop_layer()
        if not parent_hwnd:
            return

        self._parent_hwnd = parent_hwnd
        self._host_hwnd = self._create_host_window(parent_hwnd)
        if not self._host_hwnd:
            return

        self._player = mpv.MPV(
            wid=int(self._host_hwnd),
            vo="gpu",
            gpu_context="d3d11",
            hwdec="d3d11va",
            profile="fast",
            loop_file="inf",
            mute=True,
            volume=0,
            aid="auto",
            ao="wasapi",
            sub="no",
            cache="no",
            demuxer_max_bytes="4MiB",
            demuxer_max_back_bytes="1MiB",
            demuxer_readahead_secs=1,
            vd_lavc_threads=1,
            dither_depth="no",
            deband="no",
            panscan=1.0,
            keepaspect=True,
            osc=False,
            osd_level=0,
            input_default_bindings=False,
            input_vo_keyboard=False,
            cursor_autohide="no",
        )

    def _teardown_player(self):
        if self._player is not None:
            try:
                self._player.terminate()
            except Exception:
                pass
            self._player = None

        if self._host_hwnd:
            try:
                user32.ShowWindow(self._host_hwnd, SW_HIDE)
                user32.DestroyWindow(self._host_hwnd)
            except Exception:
                pass
            self._host_hwnd = 0

        if self._parent_hwnd:
            try:
                user32.InvalidateRect(self._parent_hwnd, None, True)
            except Exception:
                pass
            self._parent_hwnd = 0

        self._current_video = ""
        self._verified_video = ""
        self._current_fps = None
        self._current_fit = None
        self._current_muted = None
        self._current_volume = None
        self._is_paused = False
        user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, None, SPIF_SENDCHANGE)
        trim_working_set()

    def _apply_scaling(self, fit_mode: str):
        if fit_mode == self._current_fit or self._player is None:
            return
        self._current_fit = fit_mode
        try:
            if fit_mode == "Fit (Letterbox)":
                self._player["keepaspect"] = True
                self._player["panscan"] = 0.0
            elif fit_mode == "Stretch":
                self._player["keepaspect"] = False
                self._player["panscan"] = 0.0
            else:  # "Fill (Crop)" default
                self._player["keepaspect"] = True
                self._player["panscan"] = 1.0
        except Exception:
            pass

    def _apply_audio(self, muted: bool, volume: float):
        vol_pct = int(round(max(0.0, min(1.0, float(volume))) * 100))
        if muted != self._current_muted and self._player is not None:
            self._current_muted = muted
            try:
                self._player["mute"] = bool(muted)
                self._player["aid"] = "no" if muted else "auto"
            except Exception:
                pass
        if vol_pct != self._current_volume and self._player is not None:
            self._current_volume = vol_pct
            try:
                self._player["volume"] = vol_pct
            except Exception:
                pass

    def _sync_state(self):
        if not HAS_MPV:
            return

        with self._lock:
            cfg = self.storage.data.get("wallpaper", {})
            enabled = bool(cfg.get("enabled", False))
            video_path = cfg.get("video_path", "")
            fit_mode = cfg.get("fit_mode", "Fill (Crop)")
            muted = bool(cfg.get("muted", True))
            volume = float(cfg.get("volume", 0.0))
            fps_limit = int(cfg.get("fps_limit", 30))

            pause_on_max = bool(cfg.get("pause_on_maximize", True))
            pause_on_lock = bool(cfg.get("pause_on_lock", True))
            pause_on_saver = bool(cfg.get("pause_on_battery_saver", True))
            pause_on_battery = bool(cfg.get("pause_on_battery", False))

            if not enabled or not video_path:
                if self._player is not None or self._host_hwnd:
                    self._teardown_player()
                return

            norm_path = os.path.normpath(video_path)
            if norm_path != self._verified_video:
                if not os.path.exists(norm_path):
                    if self._player is not None or self._host_hwnd:
                        self._teardown_player()
                    return
                self._verified_video = norm_path

            if self._player is None:
                self._init_player()
                if self._player is None:
                    return

            if norm_path != self._current_video:
                self._current_video = norm_path
                self._player.play(norm_path)
                threading.Timer(0.6, trim_working_set).start()

            self._apply_scaling(fit_mode)
            self._apply_audio(muted, volume)

            if fps_limit != self._current_fps:
                self._current_fps = fps_limit
                try:
                    self._player["vf"] = f"fps={fps_limit}" if 0 < fps_limit < 30 else ""
                except Exception:
                    pass

            should_pause = (
                (pause_on_lock and is_workstation_locked())
                or (pause_on_max and is_foreground_maximized())
                or is_power_paused(pause_on_saver, pause_on_battery)
            )
            if should_pause != self._is_paused:
                self._is_paused = should_pause
                self._player.pause = should_pause
                if should_pause:
                    trim_working_set()

    def _loop(self):
        while self._running:
            try:
                self._sync_state()
            except Exception as e:
                print(f"[WallpaperEngine] Error: {e}")
            self._wake_event.wait(timeout=0.5 if self._is_paused else 0.35)
            self._wake_event.clear()

        with self._lock:
            self._teardown_player()
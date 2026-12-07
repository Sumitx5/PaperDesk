import ctypes
from ctypes import wintypes
import os
import subprocess
import sys
import threading
import time
import winreg

if getattr(sys, "frozen", False):
    _BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
else:
    _BASE_DIR = (
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if os.path.basename(os.path.dirname(os.path.abspath(__file__))) == "ui"
        else os.path.dirname(os.path.abspath(__file__))
    )

os.environ["PATH"] = _BASE_DIR + os.pathsep + os.environ.get("PATH", "")
if hasattr(os, "add_dll_directory") and os.path.isdir(_BASE_DIR):
    os.add_dll_directory(_BASE_DIR)

APP_NAME = "Paper Desk"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
MUTEX_NAME = "Local\\PaperDeskSingleInstanceMutex"
OPEN_EVENT_NAME = "Local\\PaperDeskOpenDashboardEvent"

ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
INFINITE = 0xFFFFFFFF
SW_RESTORE = 9

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
psapi = ctypes.windll.psapi

kernel32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
psapi.EmptyWorkingSet.restype = wintypes.BOOL
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


def trim_memory():
    """Releases unused working-set pages back to Windows."""
    try:
        psapi.EmptyWorkingSet(kernel32.GetCurrentProcess())
    except Exception:
        pass


def set_windows_startup(enable: bool):
    """Adds or removes PaperDesk from Windows startup registry."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE)
        if enable:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --minimized'
            else:
                cmd = f'"{sys.executable}" "{os.path.abspath(__file__)}" --minimized'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception:
        pass


def _focus_process_window(target_pid: int):
    """Restores and brings the existing dashboard window to the foreground."""
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def enum_cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == target_pid:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            return False
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)


def _acquire_single_instance():
    """Prevents duplicate background daemons; signals existing daemon to open UI."""
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        evt = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, OPEN_EVENT_NAME)
        if evt:
            kernel32.SetEvent(evt)
            kernel32.CloseHandle(evt)
        if mutex:
            kernel32.CloseHandle(mutex)
        return None
    return mutex


def run_daemon(start_minimized: bool = False):
    """Starts the background daemon with tray icon, taskbar, and wallpaper engines."""
    mutex = _acquire_single_instance()
    if not mutex:
        return

    from PIL import Image, ImageDraw
    import pystray
    from pystray import MenuItem as item

    from engine import TaskbarEngine, WallpaperEngine
    from storage import SettingsHandler

    def create_tray_icon() -> Image.Image:
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((6, 6, 58, 58), radius=16, fill=(10, 10, 15, 255), outline=(0, 255, 255, 255), width=3)
        draw.rounded_rectangle((18, 18, 46, 46), radius=8, fill=(0, 255, 255, 65), outline=(0, 255, 255, 220), width=2)
        return img

    class TrayHostApp:
        def __init__(self):
            self.storage = SettingsHandler()
            self.taskbar = TaskbarEngine(self.storage)
            self.wallpaper = WallpaperEngine(self.storage)
            self._ui_proc = None
            self._running = True
            self._open_event = kernel32.CreateEventW(None, False, False, OPEN_EVENT_NAME)

        def open_dashboard(self, icon=None, menu_item=None):
            """Spawns the lightweight Tkinter dashboard or focuses it if already open."""
            if self._ui_proc and self._ui_proc.poll() is None:
                _focus_process_window(self._ui_proc.pid)
                return

            env = os.environ.copy()
            env["PaperDesk_HOST_PID"] = str(os.getpid())

            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--ui"]
            else:
                cmd = [sys.executable, os.path.abspath(__file__), "--ui"]

            self._ui_proc = subprocess.Popen(cmd, env=env)

        def _watch_ipc_events(self):
            """Zero-CPU wait for a second instance requesting the dashboard window."""
            while self._running and self._open_event:
                res = kernel32.WaitForSingleObject(self._open_event, 500)
                if res == 0 and self._running:
                    self.open_dashboard()

        def _watch_settings(self):
            """Reloads settings.yml immediately on UI save and wakes engines."""
            last_startup = bool(self.storage.data.get("app", {}).get("start_with_windows", False))
            while self._running:
                try:
                    if self.storage.reload_if_changed():
                        startup_now = bool(self.storage.data.get("app", {}).get("start_with_windows", False))
                        if startup_now != last_startup:
                            last_startup = startup_now
                            set_windows_startup(startup_now)

                        if hasattr(self.wallpaper, "apply_once"):
                            self.wallpaper.apply_once()
                        if hasattr(self.taskbar, "apply_once"):
                            self.taskbar.apply_once()
                except Exception:
                    pass
                time.sleep(0.25)

        def quit_app(self, icon=None, menu_item=None):
            self._running = False
            if self._open_event:
                kernel32.SetEvent(self._open_event)
            if self._ui_proc and self._ui_proc.poll() is None:
                self._ui_proc.terminate()
            self.taskbar.stop()
            self.wallpaper.stop()
            if icon:
                icon.stop()

        def run(self, minimized: bool = False):
            self.taskbar.start()
            self.wallpaper.start()

            threading.Thread(target=self._watch_settings, daemon=True).start()
            threading.Thread(target=self._watch_ipc_events, daemon=True).start()

            if not minimized:
                self.open_dashboard()

            threading.Timer(1.0, trim_memory).start()

            menu = pystray.Menu(
                item("Open PaperDesk", self.open_dashboard, default=True),
                item("Exit", self.quit_app),
            )
            tray = pystray.Icon(APP_NAME, create_tray_icon(), APP_NAME, menu)
            tray.run()

            if self._open_event:
                kernel32.CloseHandle(self._open_event)
            kernel32.CloseHandle(mutex)

    TrayHostApp().run(minimized=start_minimized)


def run_ui_process():
    """Runs ONLY the lightweight Tkinter dashboard. Exits completely when closed."""
    from ui.dashboard import run_tk_dashboard
    run_tk_dashboard(set_startup_fn=set_windows_startup)


if __name__ == "__main__":
    if "--ui" in sys.argv:
        run_ui_process()
    else:
        run_daemon(start_minimized="--minimized" in sys.argv)
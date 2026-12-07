import ctypes
import os
import sys
import threading
import time


def _resolve_dll_path(name: str) -> str:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


class TaskbarEngine:
    def __init__(self, storage):
        self.storage = storage
        self._running = False
        self._thread = None
        self._dll = None
        self._hooked = False
        self._last_sig = None

        dll_path = _resolve_dll_path("glassdeck_taskbar.dll")
        if os.path.exists(dll_path):
            self._dll = ctypes.CDLL(dll_path)
            self._dll.StartTaskbarHook.restype = ctypes.c_bool
            self._dll.UpdateTaskbarConfig.argtypes = [ctypes.c_bool, ctypes.c_float]
            self._dll.StopTaskbarHook.argtypes = []

    def start(self):
        if self._running or not self._dll:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.5)
        if self._dll:
            self._dll.StopTaskbarHook()

    def apply_once(self):
        if not self._dll:
            return

        cfg = self.storage.data.get("taskbar", {})
        enabled = bool(cfg.get("enabled", False))
        opacity = float(cfg.get("opacity", 0.0))

        if enabled:
            if not self._hooked:
                self._hooked = self._dll.StartTaskbarHook()
            self._dll.UpdateTaskbarConfig(True, opacity)
            self._last_sig = (True, round(opacity, 3))
        elif self._last_sig != (False, 0.0):
            self._last_sig = (False, 0.0)
            self._dll.UpdateTaskbarConfig(False, 1.0)

    def _loop(self):
        while self._running:
            try:
                self.apply_once()
            except Exception:
                pass
            time.sleep(0.15)
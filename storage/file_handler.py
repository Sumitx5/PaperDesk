import os, sys, copy, yaml

class SettingsHandler:
    DEFAULT_CONFIG = {
        "taskbar": {
            "enabled": False,
            "mode": "Acrylic",
            "tint_hex": "#121218",
            "opacity": 0.25,
        },
        "wallpaper": {
            "enabled": False,
            "video_path": "",
            "pause_on_maximize": True,
            "fps_limit": 30,
        },
        "app": {
            "start_with_windows": False,
            "minimize_to_tray": True,
        },
    }

    def __init__(self):
        if getattr(sys, "frozen", False):
            self.base_dir = os.path.dirname(sys.executable)
        else:
            self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        self.settings_dir = os.path.join(self.base_dir, "data", "settings")
        self.settings_path = os.path.join(self.settings_dir, "settings.yml")
        os.makedirs(self.settings_dir, exist_ok=True)

        self._last_mtime = None
        self.data = self.load()

    def load(self) -> dict:
        if not os.path.exists(self.settings_path):
            default = copy.deepcopy(self.DEFAULT_CONFIG)
            self.save(default)
            return default

        with open(self.settings_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}

        merged = copy.deepcopy(self.DEFAULT_CONFIG)
        for section, values in loaded.items():
            if section in merged and isinstance(values, dict):
                merged[section].update(values)
            else:
                merged[section] = values

        self.data = merged
        try:
            self._last_mtime = os.path.getmtime(self.settings_path)
        except OSError:
            pass
        return self.data

    def save(self, data: dict = None):
        if data is not None:
            self.data = data
        with open(self.settings_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(self.data, f, sort_keys=False)
        try:
            self._last_mtime = os.path.getmtime(self.settings_path)
        except OSError:
            pass

    def reset_defaults(self) -> dict:
        self.data = copy.deepcopy(self.DEFAULT_CONFIG)
        self.save()
        return self.data

    def reload_if_changed(self) -> bool:
        """Reloads settings.yml only if another process (e.g. UI window) modified it."""
        if not os.path.exists(self.settings_path):
            return False
        try:
            mtime = os.path.getmtime(self.settings_path)
            if self._last_mtime != mtime:
                self.load()
                return True
        except Exception:
            pass
        return False
from ui.assets import Card, Text, Toggle, Divider, ScrollColumn, Select, THEME


def build_settings_tab(parent, cfg: dict, save_fn):
    app_cfg = cfg.get("app", {})
    wall_cfg = cfg.get("wallpaper", {})
    tb_cfg = cfg.get("taskbar", {})

    with ScrollColumn(padx=(0, 4)):
        # 1. Smart Wallpaper Pause & Laptop Power Rules
        Text("Smart Wallpaper Automation", size=10, weight="bold", color=THEME["muted"], pady=(0, 4))
        with Card(
            title="Performance & Power Rules",
            label="Eco Engine",
            description="Automatically pause live video decoding when the desktop is hidden or on battery.",
        ):
            Toggle(
                "Pause on Fullscreen / Maximized Window",
                description="Stops video playback when any app or game covers the desktop.",
                initial=wall_cfg.get("pause_on_maximize", True),
                on_change=lambda v: save_fn("wallpaper", "pause_on_maximize", v),
            )
            Divider()
            Toggle(
                "Pause on Windows Battery Saver",
                description="Stops live wallpaper automatically when Energy Saver turns on.",
                initial=wall_cfg.get("pause_on_battery_saver", True),
                on_change=lambda v: save_fn("wallpaper", "pause_on_battery_saver", v),
            )
            Divider()
            Toggle(
                "Pause Whenever Unplugged (On Battery)",
                description="Freezes wallpaper on battery power even if Battery Saver is off.",
                initial=wall_cfg.get("pause_on_battery", False),
                on_change=lambda v: save_fn("wallpaper", "pause_on_battery", v),
            )
            Divider()
            Toggle(
                "Pause on Lock Screen & Display Sleep",
                description="Suspends rendering when Windows is locked (Win + L) or monitor sleeps.",
                initial=wall_cfg.get("pause_on_lock", True),
                on_change=lambda v: save_fn("wallpaper", "pause_on_lock", v),
            )

        # 2. Dynamic Taskbar Rules
        Text("Taskbar Automation", size=10, weight="bold", color=THEME["muted"], pady=(8, 4))
        with Card(
            title="Context-Aware Taskbar",
            label="Win32",
            description="Adapt taskbar transparency automatically based on active windows.",
        ):
            Select(
                "When Any Window is Maximized",
                options=["Keep Current", "Blur", "Acrylic", "Opaque"],
                initial=tb_cfg.get("maximized_style", "Blur"),
                description="Improves taskbar icon legibility when bright apps are maximized.",
                on_change=lambda v: save_fn("taskbar", "maximized_style", v),
            )
            Divider()
            Toggle(
                "Hide Taskbar Accent Line",
                description="Removes the subtle top border line above the Windows taskbar.",
                initial=tb_cfg.get("hide_border", True),
                on_change=lambda v: save_fn("taskbar", "hide_border", v),
            )

        Text("Startup & App Window", size=10, weight="bold", color=THEME["muted"], pady=(8, 4))
        with Card(
            title="System & Appearance",
            label="App",
            description="Control background daemon startup and dashboard window style.",
        ):
            Toggle(
                "Start with Windows",
                description="Launch background wallpaper & taskbar daemon on sign-in.",
                initial=app_cfg.get("start_with_windows", False),
                on_change=lambda v: save_fn("app", "start_with_windows", v),
            )
            Divider()
            Toggle(
                "Start Minimized to System Tray",
                description="Start silently in the tray without opening the dashboard window.",
                initial=app_cfg.get("start_minimized", True),
                on_change=lambda v: save_fn("app", "start_minimized", v),
            )
            Divider()
            Toggle(
                "Minimize to Tray on Close",
                description="Closing the dashboard unloads UI RAM while keeping engines active.",
                initial=app_cfg.get("minimize_to_tray", True),
                on_change=lambda v: save_fn("app", "minimize_to_tray", v),
            )
            Divider()
            Select(
                "Dashboard Window Backdrop",
                options=["Acrylic", "Normal"],
                initial=app_cfg.get("style", "Normal"),
                description="Applies Windows DWM acrylic blur behind the dashboard window.",
                on_change=lambda v: save_fn("app", "style", v),
            )
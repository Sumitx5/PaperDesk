import os
import pywinstyles
from storage import SettingsHandler
from ui.assets import (
    Window, Frame, Row, Column, Text, Divider, Spacer,
    Container, NavButton, THEME
)
from ui.pages import (
    build_home_tab,
    build_taskbar_tab,
    build_wallpaper_tab,
    build_settings_tab,
)


def run_tk_dashboard(set_startup_fn=None):
    storage = SettingsHandler()

    root = Window(
        title="Paper Desk",
        width=820,
        height=470,
        resizable=True,
        min_width=660,
        min_height=420,
    )
    try:
        pywinstyles.apply_style(root, style="acrylic")
    except Exception:
        pass

    def save(section: str, key: str, value):
        storage.data.setdefault(section, {})[key] = value
        storage.save()
        if section == "app" and key == "start_with_windows" and set_startup_fn:
            set_startup_fn(bool(value))

    with Frame(
        bg="#000000",
        border_color=THEME["border"],
        radius=20,
        fill="both",
        expand=True,
        padx=8,
        pady=8,
    ):
        with Row(fill="both", expand=True, padx=14, pady=14):
            with Column(fill="y", expand=False, padx=(0, 14)):
                Text("Paper Desk", size=14, weight="bold", color=THEME["accent"], pady=(4, 0))
                Text("Win32 Lite Engine", size=9, color=THEME["muted"], pady=(0, 8))
                Divider(alignment="h")

                with Frame(bg="transparent", pady=(4, 12)) as nav_container:
                    pass

            Divider(alignment="v")

            with Column(fill="both", expand=True) as page_host:
                pass

    def select_tab(tab_id: str):
        for child in nav_container.winfo_children():
            child.destroy()
        for child in page_host.winfo_children():
            child.destroy()

        tabs = [
            ("dashboard", "Dashboard", "data/icons/home.png"),
            ("taskbar", "Taskbar", "data/icons/taskbar.png"),
            ("wallpaper", "Wallpaper", "data/icons/wallpaper.png"),
            ("settings", "Settings", "data/icons/settings.png"),
        ]
        with Container(nav_container):
            for tid, label, iconpath in tabs:
                NavButton(label, icon_path=iconpath, icon_size=18, active=(tid == tab_id), on_click=lambda t=tid: select_tab(t))

        with Container(page_host):
            if tab_id == "dashboard":
                build_home_tab(page_host, storage.data, save, select_tab)
            elif tab_id == "taskbar":
                build_taskbar_tab(page_host, storage.data, save)
            elif tab_id == "wallpaper":
                build_wallpaper_tab(page_host, storage.data, save)
            elif tab_id == "settings":
                build_settings_tab(page_host, storage.data, save)

    select_tab("dashboard")
    root.mainloop()
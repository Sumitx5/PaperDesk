import tkinter as tk
from ui.assets import (
    ScrollColumn, Card, Row, Column, Text, Toggle,
    Slider, Select, Button, Divider, THEME
)

TINT_PRESETS = [
    ("Obsidian", "#0B0D14"),
    ("Crimson", "#3B0D11"),
    ("Cyber Red", "#7F1D1D"),
    ("Cyan Frost", "#083344"),
    ("Slate", "#1E293B"),
]


def _blend_hex(bg_hex: str, fg_hex: str, alpha: float) -> str:
    """Blends fg_hex over bg_hex at alpha (0.0..1.0) for the live taskbar preview."""
    a = max(0.0, min(1.0, float(alpha)))
    bg = bg_hex.lstrip("#")
    fg = fg_hex.lstrip("#")
    br, bg_c, bb = int(bg[0:2], 16), int(bg[2:4], 16), int(bg[4:6], 16)
    fr, fg_c, fb = int(fg[0:2], 16), int(fg[2:4], 16), int(fg[4:6], 16)
    r = int(br + (fr - br) * a)
    g = int(bg_c + (fg_c - bg_c) * a)
    b = int(bb + (fb - bb) * a)
    return f"#{r:02x}{g:02x}{b:02x}"


def build_taskbar_tab(parent, cfg: dict, save_fn):
    tb_cfg = cfg.get("taskbar", {})

    state = {
        "enabled": bool(tb_cfg.get("enabled", False)),
        "style": tb_cfg.get("style", "Clear"),
        "opacity": float(tb_cfg.get("opacity", 0.15)),
        "tint_color": tb_cfg.get("tint_color", "#0B0D14"),
        "show_border": bool(tb_cfg.get("show_border", False)),
    }

    with ScrollColumn(padx=(0, 4)):
        # 1. Main Taskbar Frost & Live Visual Preview Card
        with Card(
            title="Taskbar Frost",
            label="Win11 DWM",
            description="Customize Windows 11 taskbar transparency, blur mode, and tint.",
        ):
            # Live Simulated Desktop + Taskbar Preview Strip
            with Row(pady=(2, 8)) as preview_wrap:
                preview_cvs = tk.Canvas(
                    preview_wrap,
                    height=74,
                    bg="#121520",
                    highlightthickness=1,
                    highlightbackground=THEME["border"],
                    bd=0,
                )
                preview_cvs.pack(fill="x", expand=True)

            Toggle(
                "Enable Taskbar Transparency",
                description="Apply custom transparency and tint effects to the Windows taskbar.",
                initial=state["enabled"],
                on_change=lambda v: _update("enabled", v),
            )
            Divider()
            Select(
                "Appearance Mode",
                options=["Clear", "Blur", "Acrylic", "Opaque"],
                initial=state["style"],
                description="Clear is fully see-through; Acrylic adds frosted glass texture.",
                on_change=lambda v: _update("style", v),
            )
            Divider()
            Slider(
                "Tint Opacity (0 = Crystal Clear)",
                initial=state["opacity"],
                from_=0.0,
                to=1.0,
                on_change=lambda v: _update("opacity", round(v, 2)),
            )
            Divider()

            # Tint Color Swatch Row
            with Row(pady=(4, 2)):
                with Column(expand=True):
                    Text("Taskbar Tint Color", size=10, weight="bold", color=THEME["text"])
                    tint_lbl = Text(
                        f"Active Hex: {state['tint_color'].upper()}",
                        size=8.5,
                        color=THEME["muted"],
                    )

                for cname, chex in TINT_PRESETS:
                    btn = Button(
                        "",
                        on_click=lambda c=chex: _pick_tint(c),
                        shape="circle",
                        size=26,
                        padx=3,
                        border_color=THEME["accent"] if chex.lower() == state["tint_color"].lower() else THEME["border"],
                    )
                    # Override swatch fill color to show preset directly
                    btn.bind(
                        "<Configure>",
                        lambda _e, b=btn, col=chex: _paint_swatch(b, col),
                        add="+",
                    )

        # 2. Dynamic Context Rules Card
        Text("Dynamic Window States", size=10, weight="bold", color=THEME["muted"], pady=(8, 4))
        with Card(
            title="Smart Taskbar States",
            label="Auto-Switch",
            description="Automatically adapt the taskbar when windows or system menus open.",
        ):
            Select(
                "Maximized Window State",
                options=["Keep Current", "Blur", "Acrylic", "Opaque"],
                initial=tb_cfg.get("maximized_style", "Blur"),
                description="Switches style when an app is maximized for better icon contrast.",
                on_change=lambda v: save_fn("taskbar", "maximized_style", v),
            )
            Divider()
            Select(
                "Start Menu & Search Open",
                options=["Keep Current", "Blur", "Acrylic", "Normal"],
                initial=tb_cfg.get("start_menu_style", "Acrylic"),
                description="Style applied while the Windows Start Menu or Search flyout is open.",
                on_change=lambda v: save_fn("taskbar", "start_menu_style", v),
            )
            Divider()
            Toggle(
                "Show Taskbar Top Border Line",
                description="Keep the 1px divider line along the top edge of the taskbar.",
                initial=state["show_border"],
                on_change=lambda v: _update("show_border", v),
            )
            Divider()
            Toggle(
                "Blur on Desktop Peek (Win + ,)",
                description="Temporarily reveal desktop wallpaper when peeking at the desktop.",
                initial=tb_cfg.get("peek_clear", True),
                on_change=lambda v: save_fn("taskbar", "peek_clear", v),
            )

    def _paint_swatch(cvs: tk.Canvas, hex_col: str):
        w = max(cvs.winfo_width(), 26)
        h = max(cvs.winfo_height(), 26)
        cvs.delete("swatch")
        is_sel = hex_col.lower() == state["tint_color"].lower()
        cvs.create_oval(
            3, 3, w - 3, h - 3,
            fill=hex_col,
            outline=THEME["accent"] if is_sel else "#3A3F54",
            width=2 if is_sel else 1,
            tags="swatch",
        )

    def _render_preview(_event=None):
        if not preview_cvs.winfo_exists():
            return
        preview_cvs.delete("all")
        w = max(preview_cvs.winfo_width(), 380)
        h = 74

        # Simulated wallpaper backdrop gradient strips
        preview_cvs.create_rectangle(0, 0, w, h, fill="#141824", outline="")
        preview_cvs.create_oval(w * 0.12, -18, w * 0.45, 58, fill="#2A121A", outline="")
        preview_cvs.create_oval(w * 0.55, -10, w * 0.88, 64, fill="#162238", outline="")

        # Status badge top-left
        mode_txt = f"PREVIEW • {state['style'].upper()}" if state["enabled"] else "PREVIEW • WINDOWS DEFAULT"
        preview_cvs.create_text(
            12, 14,
            text=mode_txt,
            fill=THEME["accent"] if state["enabled"] else THEME["muted"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )

        # Taskbar bar at bottom (height 34px)
        tb_y = h - 34
        if not state["enabled"]:
            tb_fill = "#1C1E26"
        elif state["style"] == "Opaque":
            tb_fill = state["tint_color"]
        elif state["style"] == "Clear":
            tb_fill = _blend_hex("#191D2B", state["tint_color"], state["opacity"] * 0.75)
        elif state["style"] == "Blur":
            tb_fill = _blend_hex("#222738", state["tint_color"], max(0.25, state["opacity"]))
        else:  # Acrylic
            tb_fill = _blend_hex("#262B3D", state["tint_color"], max(0.35, state["opacity"]))

        preview_cvs.create_rectangle(0, tb_y, w, h, fill=tb_fill, outline="")

        # Optional 1px top border line
        if state["show_border"] or not state["enabled"]:
            preview_cvs.create_line(0, tb_y, w, tb_y, fill="#383E52", width=1)

        # Centered Win11 Start + 4 App Icons
        cx = w / 2
        cy = tb_y + 17
        # Win11 4-square Start logo
        s = 4
        for dx, dy in [(-6, -6), (1, -6), (-6, 1), (1, 1)]:
            preview_cvs.create_rectangle(cx - 46 + dx, cy + dy, cx - 46 + dx + s, cy + dy + s, fill="#38BDF8", outline="")

        # Pinned app pills
        icon_cols = ["#F87171", "#FBBF24", "#34D399", "#A78BFA"]
        for i, ic in enumerate(icon_cols):
            ix = cx - 20 + i * 22
            preview_cvs.create_rectangle(ix, cy - 6, ix + 12, cy + 6, fill=ic, outline="")
            if i == 0:
                preview_cvs.create_line(ix + 2, cy + 10, ix + 10, cy + 10, fill=THEME["accent"], width=2)

        # Right system tray clock
        preview_cvs.create_text(
            w - 14, cy,
            text="20:07\n07-12-2026",
            fill=THEME["text"],
            font=("Segoe UI", 7),
            anchor="e",
            justify="right",
        )

    def _update(key: str, value):
        state[key] = value
        tb_cfg[key] = value
        save_fn("taskbar", key, value)
        _render_preview()

    def _pick_tint(hex_col: str):
        state["tint_color"] = hex_col
        tb_cfg["tint_color"] = hex_col
        save_fn("taskbar", "tint_color", hex_col)
        tint_lbl.configure(text=f"Active Hex: {hex_col.upper()}")
        _render_preview()

    preview_cvs.bind("<Configure>", _render_preview)
    _render_preview()
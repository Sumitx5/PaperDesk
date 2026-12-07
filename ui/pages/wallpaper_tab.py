import os
import ctypes
from ctypes import wintypes
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk, ImageDraw
from ui.assets import (
    ScrollColumn, Card, Row, Column, Text, Toggle,
    Slider, Select, Button, Divider, Container, THEME
)


def _extract_windows_thumbnail(video_path: str, width: int = 360, height: int = 180) -> Image.Image | None:
    """
    Grabs a high-speed frame preview directly from Windows Shell's built-in media thumbnailer.
    Returns a resized PIL.Image or None.
    """
    if not video_path or not os.path.isfile(video_path):
        return None
    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        gdi32 = ctypes.windll.gdi32

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", wintypes.BYTE * 8),
            ]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

        class BITMAP(ctypes.Structure):
            _fields_ = [
                ("bmType", wintypes.LONG),
                ("bmWidth", wintypes.LONG),
                ("bmHeight", wintypes.LONG),
                ("bmWidthBytes", wintypes.LONG),
                ("bmPlanes", wintypes.WORD),
                ("bmBitsPixel", wintypes.WORD),
                ("bmBits", ctypes.c_void_p),
            ]

        iid = GUID(0xBCC18B79, 0xBA16, 0x442F, (wintypes.BYTE * 8)(0x80, 0xC4, 0x8A, 0x59, 0xC3, 0x0C, 0x46, 0x3B))
        ole32.CoInitialize(None)
        item_ptr = ctypes.c_void_p()
        hr = shell32.SHCreateItemFromParsingName(
            os.path.abspath(video_path), None, ctypes.byref(iid), ctypes.byref(item_ptr)
        )
        if hr != 0 or not item_ptr.value:
            return None

        vtable = ctypes.cast(item_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        get_image_fn = ctypes.WINFUNCTYPE(
            ctypes.HRESULT, ctypes.c_void_p, SIZE, wintypes.UINT, ctypes.POINTER(wintypes.HBITMAP)
        )(vtable[3])

        hbitmap = wintypes.HBITMAP()
        if get_image_fn(item_ptr, SIZE(width, height), 0x00000008, ctypes.byref(hbitmap)) != 0 or not hbitmap.value:
            return None

        bmp = BITMAP()
        gdi32.GetObjectW(hbitmap, ctypes.sizeof(BITMAP), ctypes.byref(bmp))
        bw, bh = bmp.bmWidth, bmp.bmHeight
        buf = ctypes.create_string_buffer(bw * bh * 4)
        gdi32.GetBitmapBits(hbitmap, len(buf), buf)
        gdi32.DeleteObject(hbitmap)

        img = Image.frombuffer("RGBA", (bw, bh), buf, "raw", "BGRA", 0, 1).convert("RGB")
        img = img.resize((width, height), Image.Resampling.LANCZOS)
        return img
    except Exception:
        return None


def _make_placeholder_preview(width: int = 360, height: int = 180, label: str = "No Wallpaper Selected") -> Image.Image:
    img = Image.new("RGB", (width, height), "#0E1017")
    draw = ImageDraw.Draw(img)
    draw.rectangle([1, 1, width - 2, height - 2], outline="#262936", width=2)
    cx, cy = width // 2, height // 2 - 8
    draw.polygon([(cx - 12, cy - 14), (cx - 12, cy + 14), (cx + 16, cy)], fill="#FF0000")
    draw.text((width // 2, cy + 28), label, fill="#969BA5", anchor="mm")
    return img


def build_wallpaper_tab(parent, cfg: dict, save_fn):
    wall_cfg = cfg.get("wallpaper", {})

    raw_recent = wall_cfg.get("recent_paths", [])
    if not isinstance(raw_recent, list):
        raw_recent = []

    current_path = wall_cfg.get("video_path", "")
    if current_path and os.path.isfile(current_path) and current_path not in raw_recent:
        raw_recent.insert(0, current_path)

    recent_walls: list[str] = [p for p in raw_recent if isinstance(p, str) and os.path.isfile(p)][:8]
    if recent_walls != raw_recent:
        save_fn("wallpaper", "recent_paths", recent_walls)

    with ScrollColumn(padx=(0, 4)):
        # 1. Live Wallpaper Card (Preview Image on top -> Filename -> Buttons -> Toggle)
        with Card(
            title="Live Wallpaper",
            label="libmpv",
            description="Hardware-accelerated WorkerW desktop playback.",
        ):
            # Preview Image Box directly inside the Card, above the filename
            with Row(pady=(2, 8)) as preview_box:
                preview_lbl = tk.Label(
                    preview_box,
                    bg="#0E1017",
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=THEME["border"],
                )
                preview_lbl.pack(anchor="w")

            name_lbl = Text(
                os.path.basename(current_path) if os.path.isfile(current_path) else "No video selected",
                size=11,
                weight="bold",
                color=THEME["accent"] if os.path.isfile(current_path) else THEME["text"],
            )
            path_lbl = Text(
                current_path if os.path.isfile(current_path) else "Choose an .mp4, .webm, or .mkv file",
                size=8.5,
                color=THEME["muted"],
                pady=(2, 8),
            )
            with Row(pady=(0, 6)):
                Button("Choose Video...", on_click=lambda: pick_video(), accent=True)
                Button("Clear", on_click=lambda: apply_wallpaper(""), padx=8)

            Divider()
            Toggle(
                "Enable Live Wallpaper",
                description="Render animated video behind desktop icons.",
                initial=wall_cfg.get("enabled", False),
                on_change=lambda v: save_fn("wallpaper", "enabled", v),
            )

        # 2. Recently Used Wallpapers
        Text("Recent Wallpapers", size=10, weight="bold", color=THEME["muted"], pady=(8, 4))
        with Card(
            title="Recent Walls",
            label=f"{len(recent_walls)} Saved",
            description="Click any saved wallpaper to load it. Missing files are removed automatically.",
        ) as recent_card_body:
            with Column() as recent_host:
                pass

        # 3. Playback & Scaling Options
        Text("Playback & Scaling", size=10, weight="bold", color=THEME["muted"], pady=(8, 4))
        with Card(
            title="Display & Audio",
            label="D3D11VA",
        ):
            Select(
                "Scaling Mode",
                options=["Fill (Crop)", "Fit (Letterbox)", "Stretch"],
                initial=wall_cfg.get("fit_mode", "Fill (Crop)"),
                description="How the video adapts to your monitor aspect ratio.",
                on_change=lambda v: save_fn("wallpaper", "fit_mode", v),
            )
            Divider()
            Toggle(
                "Mute Wallpaper Audio",
                description="Keep background video silent (recommended).",
                initial=wall_cfg.get("muted", True),
                on_change=lambda v: save_fn("wallpaper", "muted", v),
            )
            Divider()
            Slider(
                "Audio Volume",
                initial=float(wall_cfg.get("volume", 0.0)),
                from_=0.0,
                to=1.0,
                on_change=lambda v: save_fn("wallpaper", "volume", round(v, 2)),
            )

    def _update_preview(path: str):
        if not preview_lbl.winfo_exists():
            return
        if path and os.path.isfile(path):
            thumb = _extract_windows_thumbnail(path, 360, 180) or _make_placeholder_preview(
                360, 180, os.path.basename(path)[:32]
            )
            name_lbl.configure(text=os.path.basename(path), fg=THEME["accent"])
            short_dir = os.path.dirname(path)
            if len(short_dir) > 54:
                short_dir = "..." + short_dir[-51:]
            path_lbl.configure(text=short_dir)
        else:
            thumb = _make_placeholder_preview(360, 180, "No Wallpaper Selected")
            name_lbl.configure(text="No video selected", fg=THEME["text"])
            path_lbl.configure(text="Choose an .mp4, .webm, or .mkv file")

        tk_img = ImageTk.PhotoImage(thumb)
        preview_lbl.configure(image=tk_img)
        preview_lbl._img_ref = tk_img

    def _render_recent_list():
        if not recent_host.winfo_exists():
            return
        for child in recent_host.winfo_children():
            child.destroy()

        valid = [p for p in recent_walls if os.path.isfile(p)]
        if len(valid) != len(recent_walls):
            recent_walls[:] = valid
            save_fn("wallpaper", "recent_paths", recent_walls)

        active_now = wall_cfg.get("video_path", "")

        with Container(recent_host):
            if not recent_walls:
                Text(
                    "No recent wallpapers yet. Select a video above to save it here.",
                    size=9,
                    color=THEME["muted"],
                    pady=4,
                )
                return

            for idx, wpath in enumerate(recent_walls):
                is_active = os.path.normcase(wpath) == os.path.normcase(active_now)
                if idx > 0:
                    Divider(pady=4)

                with Row(pady=2) as item_row:
                    mini_pil = _extract_windows_thumbnail(wpath, 64, 36) or _make_placeholder_preview(64, 36, "▶")
                    mini_tk = ImageTk.PhotoImage(mini_pil)
                    mini_lbl = tk.Label(
                        item_row,
                        image=mini_tk,
                        bg="#0E1017",
                        bd=0,
                        highlightthickness=1,
                        highlightbackground=THEME["accent"] if is_active else THEME["border"],
                    )
                    mini_lbl._img_ref = mini_tk
                    mini_lbl.pack(side="left", padx=(0, 10))

                    with Column(expand=True):
                        Text(
                            os.path.basename(wpath),
                            size=9.5,
                            weight="bold",
                            color=THEME["accent"] if is_active else THEME["text"],
                        )
                        folder = os.path.dirname(wpath)
                        if len(folder) > 46:
                            folder = "..." + folder[-43:]
                        Text(folder, size=8.5, color=THEME["muted"])

                    if is_active:
                        Text("● Active", size=9, weight="bold", color=THEME["success"], side="left", padx=8)
                    else:
                        Button("Use", on_click=lambda p=wpath: apply_wallpaper(p), radius=8)

                    Button(
                        "✕",
                        on_click=lambda p=wpath: remove_recent(p),
                        shape="circle",
                        size=28,
                        padx=6,
                    )

    def apply_wallpaper(path: str):
        if path and not os.path.isfile(path):
            if path in recent_walls:
                recent_walls.remove(path)
                save_fn("wallpaper", "recent_paths", recent_walls)
            _render_recent_list()
            return

        wall_cfg["video_path"] = path
        save_fn("wallpaper", "video_path", path)

        if path:
            norm = os.path.normcase(path)
            recent_walls[:] = [path] + [p for p in recent_walls if os.path.normcase(p) != norm and os.path.isfile(p)]
            recent_walls[:] = recent_walls[:8]
            save_fn("wallpaper", "recent_paths", recent_walls)

        _update_preview(path)
        _render_recent_list()

    def remove_recent(path: str):
        norm = os.path.normcase(path)
        recent_walls[:] = [p for p in recent_walls if os.path.normcase(p) != norm]
        save_fn("wallpaper", "recent_paths", recent_walls)
        _render_recent_list()

    def pick_video():
        path = filedialog.askopenfilename(
            title="Select Wallpaper Video",
            filetypes=[("Video Files", "*.mp4 *.webm *.mkv *.mov")],
        )
        if path:
            apply_wallpaper(path)

    _update_preview(current_path if os.path.isfile(current_path) else "")
    _render_recent_list()
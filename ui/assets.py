import tkinter as tk

THEME = {
    "bg": "#000000",
    "surface": "#16171A",
    "surface_hover": "#22242A",
    "border": "#262936",
    "accent": "#FF0000",
    "accent_dim": "#3B0D11",
    "text": "#F1F5F9",
    "muted": "#969BA5",
    "success": "#10B981",
    "danger": "#EF4444",
}

_parent_stack: list[tk.Widget] = []


def _font(size: int | float, weight: str = "normal") -> tuple[str, int, str]:
    return ("Segoe UI", int(round(size)), weight)


def _current_parent() -> tk.Widget:
    if not _parent_stack:
        raise RuntimeError("Compose component called outside a Window, Frame, Column, Row, or Card scope.")
    return _parent_stack[-1]


def _resolve_bg(bg: str | None, parent: tk.Widget) -> str:
    """Supports 'transparent' or None by inheriting the parent's background color."""
    if not bg or str(bg).lower() == "transparent":
        try:
            return parent.cget("bg")
        except Exception:
            return THEME["bg"]
    return bg


def _draw_round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r=24, **kwargs):
    if r <= 0:
        return canvas.create_rectangle(x1, y1, x2, y2, **kwargs)
    r = min(r, max(1, (x2 - x1) / 2), max(1, (y2 - y1) / 2))
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class _Scope:
    """Allows `with Frame(...):`, `with Column(...):`, or `with Card(...):` nesting."""
    def __init__(self, widget: tk.Widget):
        self.widget = widget

    def __enter__(self):
        _parent_stack.append(self.widget)
        return self.widget

    def __exit__(self, exc_type, exc_val, exc_tb):
        _parent_stack.pop()


def Container(widget: tk.Widget) -> _Scope:
    """Wraps any existing tk.Frame/widget so `with Container(frame):` routes child DSL widgets into it."""
    return _Scope(widget)


def Window(
    title="Paper Desk",
    width=820,
    height=470,
    bg=THEME["bg"],
    resizable: bool = True,
    min_width: int = 640,
    min_height: int = 400,
    alpha: float = 1.0,
) -> tk.Tk:
    root = tk.Tk()
    root.title(title)
    root.geometry(f"{width}x{height}")
    root.resizable(resizable, resizable)
    if resizable:
        root.minsize(min_width, min_height)
    root.configure(bg=bg)
    if alpha < 1.0:
        root.attributes("-alpha", max(0.2, min(1.0, alpha)))
    _parent_stack.clear()
    _parent_stack.append(root)
    return root

def ImageView(
    source,
    width: int | None = None,
    height: int | None = None,
    side: str = "top",
    anchor: str = "center",
    padx=0,
    pady=0,
) -> tk.Label:
    """
    Renders a PNG/JPG/WEBP path or PIL.Image inside the current container.
    """
    parent = _current_parent()
    bg = parent.cget("bg")

    try:
        from PIL import Image, ImageTk
        pil_img = source if isinstance(source, Image.Image) else Image.open(source)
        if width and height:
            pil_img = pil_img.resize((width, height), Image.Resampling.LANCZOS)
        tk_img = ImageTk.PhotoImage(pil_img)
    except Exception:
        tk_img = tk.PhotoImage(file=str(source))

    lbl = tk.Label(parent, image=tk_img, bg=bg, bd=0, highlightthickness=0)
    lbl._img_ref = tk_img  # Prevent garbage collection
    lbl.pack(side=side, anchor=anchor, padx=padx, pady=pady)
    return lbl

def Frame(
    width: int | None = None,
    height: int | None = None,
    bg: str | None = "transparent",
    shape: str = "rectangle",
    radius: int = 0,
    border_color: str = "",
    border_width: float = 1.0,
    padding: int = 0,
    side: str = "top",
    fill: str = "x",
    expand: bool = False,
    padx=0,
    pady=0,
) -> _Scope:
    """
    Flexible container box (`with Frame(...):`).
    - bg: hex color OR 'transparent' / None (inherits parent background).
    - shape: 'rectangle' (set radius=0 for sharp, radius>0 for rounded) or 'circle'.
    """
    parent = _current_parent()
    parent_bg = _resolve_bg("transparent", parent)
    is_transparent = not bg or str(bg).lower() == "transparent"
    fill_color = parent_bg if is_transparent else bg
    shape_norm = shape.lower().strip()

    # Fast path: plain or transparent rectangular Frame with no rounded corners or custom shape
    if shape_norm == "rectangle" and radius <= 0 and not border_color:
        box = tk.Frame(parent, bg=fill_color, padx=padding, pady=padding)
        if width:
            box.configure(width=width)
        if height:
            box.configure(height=height)
        if width and height:
            box.pack_propagate(False)
        box.pack(side=side, fill=fill, expand=expand, padx=padx, pady=pady)
        return _Scope(box)

    outer = tk.Frame(parent, bg=parent_bg)
    if width:
        outer.configure(width=width)
    if height:
        outer.configure(height=height)
    if width and height:
        outer.pack_propagate(False)
    outer.pack(side=side, fill=fill, expand=expand, padx=padx, pady=pady)

    canvas = tk.Canvas(outer, bg=parent_bg, height=1, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)

    inner = tk.Frame(canvas, bg=fill_color)
    win_id = canvas.create_window(padding, padding, anchor="nw", window=inner)

    def _redraw(event=None):
        w = outer.winfo_width()
        req_h = inner.winfo_reqheight() + padding * 2
        if w <= 2:
            return
        if expand:
            h = max(outer.winfo_height(), req_h, 24)
        else:
            h = height if height else max(req_h, 24)

        if shape_norm == "circle":
            d = min(w, h) if (width and height) else max(w, h)
            w = h = d
            outer.configure(width=d, height=d)
            canvas.configure(width=d, height=d)
        elif not height and not expand:
            outer.configure(height=h)
            canvas.configure(height=h)

        canvas.delete("frame_shape")
        outline = border_color if border_color else ("" if is_transparent else fill_color)
        b_w = border_width if border_color else 0
        pad_edge = max(1, int(b_w))

        if shape_norm == "circle":
            canvas.create_oval(
                pad_edge, pad_edge, w - pad_edge, h - pad_edge,
                fill="" if is_transparent else fill_color,
                outline=outline,
                width=b_w,
                tags="frame_shape",
            )
            canvas.coords(win_id, w / 2, h / 2)
            canvas.itemconfigure(win_id, anchor="center")
        else:
            _draw_round_rect(
                canvas, pad_edge, pad_edge, w - pad_edge, h - pad_edge, r=radius,
                fill="" if is_transparent else fill_color,
                outline=outline,
                width=b_w,
                tags="frame_shape",
            )
            canvas.coords(win_id, padding, padding)
            if expand:
                canvas.itemconfigure(
                    win_id,
                    anchor="nw",
                    width=max(10, w - padding * 2),
                    height=max(10, h - padding * 2),
                )
            else:
                canvas.itemconfigure(win_id, anchor="nw", width=max(10, w - padding * 2))

        canvas.tag_lower("frame_shape")

    outer.bind("<Configure>", _redraw)
    inner.bind("<Configure>", _redraw)
    return _Scope(inner)


def Divider(
    alignment: str = "horizontal",
    color: str = THEME["border"],
    thickness: int = 1,
    padx=0,
    pady=6,
) -> tk.Frame:
    """
    Renders a clean horizontal or vertical separator line.
    - alignment: 'horizontal' / 'h' OR 'vertical' / 'v'
    """
    parent = _current_parent()
    mode = alignment.lower().strip()

    if mode in ("v", "vertical"):
        line = tk.Frame(parent, bg=color, width=thickness)
        line.pack(side="left", fill="y", padx=padx if padx else 6, pady=pady)
    else:
        line = tk.Frame(parent, bg=color, height=thickness)
        line.pack(side="top", fill="x", padx=padx, pady=pady)

    return line


def Column(pady=0, padx=0, fill="both", expand=False, side="left", bg=None) -> _Scope:
    parent = _current_parent()
    frame = tk.Frame(parent, bg=_resolve_bg(bg, parent))
    frame.pack(side=side, fill=fill, expand=expand, padx=padx, pady=pady)
    return _Scope(frame)


def Row(pady=0, padx=0, fill="x", expand=False, side="top", bg=None) -> _Scope:
    parent = _current_parent()
    frame = tk.Frame(parent, bg=_resolve_bg(bg, parent))
    frame.pack(side=side, fill=fill, expand=expand, padx=padx, pady=pady)
    return _Scope(frame)


def Text(
    text: str,
    size: int | float = 11,
    weight: str = "normal",
    color: str = THEME["text"],
    align: str = "w",
    pady=0,
    padx=0,
    side: str = "top",
) -> tk.Label:
    parent = _current_parent()
    lbl = tk.Label(
        parent,
        text=text,
        font=_font(size, weight),
        fg=color,
        bg=parent.cget("bg"),
        anchor=align,
        justify="left" if align == "w" else "center",
    )
    lbl.pack(side=side, anchor=align, padx=padx, pady=pady)
    return lbl


def Card(
    title: str = "",
    label: str = "",
    description: str = "",
    width: int | None = None,
    height: int | None = None,
    align: str = "top",
    shape: str = "rectangle",
    radius: int = 14,
    padding: int = 14,
    border_color: str = THEME["border"],
    bg: str = THEME["surface"],
    accent_bar: bool = False,
    padx: int = 0,
    pady: int = 6,
) -> _Scope:
    """
    Modern Composable Card (`with Card(...):`).
    - shape: 'rectangle' (radius=0 for sharp corners, radius=14 for rounded) or 'circle'
    - accent_bar: adds a thin accent highlight line under the header
    """
    parent = _current_parent()
    parent_bg = _resolve_bg("transparent", parent)
    fill_color = _resolve_bg(bg, parent)
    shape_norm = shape.lower().strip()

    outer = tk.Frame(parent, bg=parent_bg)
    if align in ("left", "right"):
        outer.pack(side=align, fill="both", expand=True, padx=padx, pady=pady)
    else:
        outer.pack(side=align, fill="x", expand=False, padx=padx, pady=pady)

    if width:
        outer.configure(width=width)
    if height:
        outer.configure(height=height)
        outer.pack_propagate(False)

    canvas = tk.Canvas(outer, bg=parent_bg, height=1, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)

    inner = tk.Frame(canvas, bg=fill_color)
    win_id = canvas.create_window(padding, padding, anchor="nw", window=inner)

    def _redraw(event=None):
        w = outer.winfo_width()
        req_h = inner.winfo_reqheight() + padding * 2
        h = height if height else max(req_h, 24)
        if w <= 2:
            return
        if shape_norm == "circle":
            d = min(w, h) if (width and height) else max(w, h)
            w = h = d
            outer.configure(width=d, height=d)
            canvas.configure(width=d, height=d)
        elif not height:
            outer.configure(height=h)
            canvas.configure(height=h)

        canvas.delete("card_bg")
        if shape_norm == "circle":
            canvas.create_oval(
                1, 1, w - 1, h - 1,
                fill=fill_color, outline=border_color, width=1.5, tags="card_bg"
            )
            canvas.coords(win_id, w / 2, h / 2)
            canvas.itemconfigure(win_id, anchor="center")
        else:
            _draw_round_rect(
                canvas, 1, 1, w - 1, h - 1, r=radius,
                fill=fill_color, outline=border_color, width=1.5, tags="card_bg"
            )
            canvas.coords(win_id, padding, padding)
            canvas.itemconfigure(win_id, anchor="nw", width=max(10, w - padding * 2))

        canvas.tag_lower("card_bg")

    outer.bind("<Configure>", _redraw)
    inner.bind("<Configure>", _redraw)

    if title or label:
        hdr = tk.Frame(inner, bg=fill_color)
        hdr.pack(fill="x", pady=(0, 4 if (description or accent_bar) else 2))
        if title:
            tk.Label(
                hdr, text=title, font=_font(11, "bold"),
                fg=THEME["text"], bg=fill_color
            ).pack(side="left")
        if label:
            tk.Label(
                hdr, text=label, font=_font(9, "bold"),
                fg=THEME["accent"], bg=fill_color
            ).pack(side="right")

    if accent_bar:
        tk.Frame(inner, bg=THEME["accent"], height=2).pack(fill="x", pady=(0, 6))

    if description:
        tk.Label(
            inner, text=description, font=_font(9),
            fg=THEME["muted"], bg=fill_color, anchor="w", justify="left"
        ).pack(fill="x", pady=(0, 6))

    return _Scope(inner)


def Toggle(
    title: str,
    description: str = "",
    initial: bool = False,
    on_change=None,
) -> tk.BooleanVar:
    parent = _current_parent()
    bg = parent.cget("bg")
    var = tk.BooleanVar(value=initial)

    row = tk.Frame(parent, bg=bg)
    row.pack(fill="x", pady=4)

    left = tk.Frame(row, bg=bg)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=title, font=_font(10, "bold"), fg=THEME["text"], bg=bg).pack(anchor="w")
    if description:
        tk.Label(left, text=description, font=_font(9), fg=THEME["muted"], bg=bg).pack(anchor="w")

    sw = tk.Canvas(row, width=44, height=24, bg=bg, highlightthickness=0, cursor="hand2")
    sw.pack(side="right")

    def _paint():
        sw.delete("all")
        on = var.get()
        track = THEME["accent"] if on else "#26293A"
        knob_x = 24 if on else 4
        _draw_round_rect(sw, 1, 2, 43, 22, r=10, fill=track, outline="")
        sw.create_oval(knob_x, 4, knob_x + 16, 20, fill="#0A0A0F" if on else "#CBD5E1", outline="")

    def _toggle(event=None):
        var.set(not var.get())
        _paint()
        if on_change:
            on_change(var.get())

    sw.bind("<Button-1>", _toggle)
    _paint()
    return var


def Slider(
    label: str,
    initial: float = 0.25,
    from_: float = 0.0,
    to: float = 1.0,
    on_change=None,
) -> tk.DoubleVar:
    parent = _current_parent()
    bg = parent.cget("bg")
    var = tk.DoubleVar(value=initial)

    box = tk.Frame(parent, bg=bg)
    box.pack(fill="x", pady=4)

    top = tk.Frame(box, bg=bg)
    top.pack(fill="x")
    tk.Label(top, text=label, font=_font(10, "bold"), fg=THEME["text"], bg=bg).pack(side="left")
    val_lbl = tk.Label(top, text=f"{initial:.2f}", font=_font(9, "bold"), fg=THEME["accent"], bg=bg)
    val_lbl.pack(side="right")

    def _moved(val_str):
        v = float(val_str)
        val_lbl.configure(text=f"{v:.2f}")
        if on_change:
            on_change(v)

    scale = tk.Scale(
        box,
        from_=from_,
        to=to,
        resolution=0.01,
        orient="horizontal",
        variable=var,
        showvalue=False,
        bg=bg,
        fg=THEME["accent"],
        troughcolor="#1E2130",
        activebackground=THEME["accent"],
        highlightthickness=0,
        bd=0,
        sliderrelief="flat",
        command=_moved,
    )
    scale.pack(fill="x", pady=(4, 0))
    return var


def _load_tk_icon(icon_path, size: int = 16):
    if not icon_path:
        return None
    try:
        from PIL import Image, ImageTk
        img = icon_path if isinstance(icon_path, Image.Image) else Image.open(icon_path)
        img = img.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(img)
    except Exception:
        try:
            if isinstance(icon_path, str):
                return tk.PhotoImage(file=icon_path)
        except Exception:
            pass
    return None


def _build_canvas_button(
    parent: tk.Widget,
    text: str,
    on_click=None,
    bg_normal: str = "#1D2030",
    bg_hover: str = "#282C42",
    fg_normal: str = THEME["text"],
    fg_hover: str = THEME["text"],
    font_spec: tuple = ("Segoe UI", 10, "bold"),
    shape: str = "rectangle",
    radius: int | str = 10,
    size: int = 38,
    padx: int = 14,
    pady: int = 7,
    align: str = "center",
    icon_path: str | None = None,
    icon_size: int = 16,
    border_color: str = "",
) -> tk.Canvas:
    parent_bg = _resolve_bg("transparent", parent)
    tk_icon = _load_tk_icon(icon_path, icon_size)
    shape_norm = shape.lower().strip()

    cvs = tk.Canvas(
        parent,
        bg=parent_bg,
        highlightthickness=0,
        bd=0,
        cursor="hand2",
    )
    if tk_icon:
        cvs._icon_ref = tk_icon

    if shape_norm == "circle":
        cvs.configure(width=size, height=size)
    else:
        tmp = tk.Label(parent, text=text, font=font_spec)
        txt_w = tmp.winfo_reqwidth() if text else 0
        txt_h = tmp.winfo_reqheight() if text else icon_size
        tmp.destroy()

        icon_w = (icon_size + (8 if text else 0)) if tk_icon else 0
        req_w = max(36, txt_w + icon_w + padx * 2)
        req_h = max(icon_size, txt_h) + pady * 2
        cvs.configure(width=req_w, height=req_h)

    state = {"hover": False, "pressed": False}

    def _paint(event=None):
        cvs.delete("all")
        w = max(cvs.winfo_width(), int(cvs.cget("width")))
        h = max(cvs.winfo_height(), int(cvs.cget("height")))

        fill_col = bg_hover if (state["hover"] or state["pressed"]) else bg_normal
        txt_col = fg_hover if (state["hover"] or state["pressed"]) else fg_normal
        outline_col = border_color if border_color else ""
        b_w = 1.2 if border_color else 0

        if shape_norm == "circle":
            d = min(w, h)
            x0, y0 = (w - d) / 2 + 1, (h - d) / 2 + 1
            cvs.create_oval(
                x0, y0, x0 + d - 2, y0 + d - 2,
                fill=fill_col, outline=outline_col, width=b_w
            )
            cx, cy = w / 2, h / 2
            if tk_icon and text:
                cvs.create_image(cx - 10, cy, image=tk_icon, anchor="center")
                cvs.create_text(cx + 8, cy, text=text, fill=txt_col, font=font_spec, anchor="center")
            elif tk_icon:
                cvs.create_image(cx, cy, image=tk_icon, anchor="center")
            else:
                cvs.create_text(cx, cy, text=text, fill=txt_col, font=font_spec, anchor="center")
        else:
            r = (h / 2) if str(radius).lower() == "full" else int(radius)
            _draw_round_rect(
                cvs, 1, 1, w - 1, h - 1, r=r,
                fill=fill_col, outline=outline_col, width=b_w
            )
            cy = h / 2
            if align == "w":
                cur_x = padx
                if tk_icon:
                    cvs.create_image(cur_x, cy, image=tk_icon, anchor="w")
                    cur_x += icon_size + 8
                if text:
                    cvs.create_text(cur_x, cy, text=text, fill=txt_col, font=font_spec, anchor="w")
            else:
                cx = w / 2
                if tk_icon and text:
                    # Center icon + text pair together
                    tmp_lbl = tk.Label(parent, text=text, font=font_spec)
                    tw = tmp_lbl.winfo_reqwidth()
                    tmp_lbl.destroy()
                    total_w = icon_size + 6 + tw
                    start_x = cx - (total_w / 2)
                    cvs.create_image(start_x, cy, image=tk_icon, anchor="w")
                    cvs.create_text(start_x + icon_size + 6, cy, text=text, fill=txt_col, font=font_spec, anchor="w")
                elif tk_icon:
                    cvs.create_image(cx, cy, image=tk_icon, anchor="center")
                else:
                    cvs.create_text(cx, cy, text=text, fill=txt_col, font=font_spec, anchor="center")

    def _on_enter(_e):
        state["hover"] = True
        _paint()

    def _on_leave(_e):
        state["hover"] = False
        state["pressed"] = False
        _paint()

    def _on_press(_e):
        state["pressed"] = True
        _paint()

    def _on_release(_e):
        was_pressed = state["pressed"]
        state["pressed"] = False
        _paint()
        if was_pressed and state["hover"] and on_click:
            on_click()

    cvs.bind("<Configure>", _paint)
    cvs.bind("<Enter>", _on_enter)
    cvs.bind("<Leave>", _on_leave)
    cvs.bind("<ButtonPress-1>", _on_press)
    cvs.bind("<ButtonRelease-1>", _on_release)
    _paint()
    return cvs


def Button(
    text: str = "",
    on_click=None,
    accent: bool = False,
    side: str = "left",
    padx: int = 0,
    shape: str = "rectangle",
    radius: int | str = 10,
    size: int = 38,
    icon_path: str | None = None,
    icon_size: int = 16,
    border_color: str = "",
) -> tk.Canvas:
    """
    Rounded or Circular Button:
    - shape='rectangle', radius=10 (or radius='full' for pill, radius=0 for sharp)
    - shape='circle', size=38 (perfect circular icon/action button)
    """
    parent = _current_parent()
    btn = _build_canvas_button(
        parent=parent,
        text=text,
        on_click=on_click,
        bg_normal=THEME["accent"] if accent else "#1D2030",
        bg_hover="#FF3333" if accent else "#282C42",
        fg_normal="#080A0F" if accent else THEME["text"],
        fg_hover="#080A0F" if accent else THEME["text"],
        font_spec=_font(10, "bold"),
        shape=shape,
        radius=radius,
        size=size,
        padx=14,
        pady=7,
        align="center",
        icon_path=icon_path,
        icon_size=icon_size,
        border_color=border_color,
    )
    btn.pack(side=side, padx=padx)
    return btn


def NavButton(
    text: str = "",
    active: bool = False,
    on_click=None,
    shape: str = "rectangle",
    radius: int | str = 10,
    size: int = 40,
    icon_path: str | None = None,
    icon_size: int = 16,
) -> tk.Canvas:
    """
    Sidebar Navigation Button with rounded corners, pill option (radius='full'),
    or compact circular icon mode (shape='circle').
    """
    parent = _current_parent()
    parent_bg = _resolve_bg("transparent", parent)
    btn = _build_canvas_button(
        parent=parent,
        text=text,
        on_click=on_click,
        bg_normal=THEME["accent_dim"] if active else parent_bg,
        bg_hover=THEME["accent_dim"] if active else THEME["surface_hover"],
        fg_normal=THEME["accent"] if active else THEME["muted"],
        fg_hover=THEME["accent"] if active else THEME["text"],
        font_spec=_font(10, "bold" if active else "normal"),
        shape=shape,
        radius=radius,
        size=size,
        padx=12,
        pady=8,
        align="w",
        icon_path=icon_path,
        icon_size=icon_size,
    )
    if shape.lower().strip() == "circle":
        btn.pack(pady=3)
    else:
        btn.pack(fill="x", pady=2)
    return btn


def Select(
    label: str,
    options: list[str],
    initial: str | None = None,
    description: str = "",
    on_change=None,
) -> tk.StringVar:
    parent = _current_parent()
    bg = parent.cget("bg")
    current_val = initial if (initial in options) else (options[0] if options else "")
    var = tk.StringVar(value=current_val)

    row = tk.Frame(parent, bg=bg)
    row.pack(fill="x", pady=4)

    left = tk.Frame(row, bg=bg)
    left.pack(side="left", fill="x", expand=True)
    tk.Label(left, text=label, font=_font(10, "bold"), fg=THEME["text"], bg=bg).pack(anchor="w")
    if description:
        tk.Label(left, text=description, font=_font(9), fg=THEME["muted"], bg=bg).pack(anchor="w")

    menu = tk.Menu(
        row,
        tearoff=0,
        bg=THEME["surface_hover"],
        fg=THEME["text"],
        activebackground=THEME["accent"],
        activeforeground="#080A0F",
        font=_font(9.5, "bold"),
        bd=0,
    )

    def _choose(opt: str):
        var.set(opt)
        pill.configure(text=f"{opt}   ▾")
        if on_change:
            on_change(opt)

    for opt in options:
        menu.add_command(label=f"  {opt}  ", command=lambda o=opt: _choose(o))

    pill = tk.Button(
        row,
        text=f"{current_val}   ▾",
        font=_font(9.5, "bold"),
        bg="#1D2030",
        fg=THEME["text"],
        activebackground=THEME["surface_hover"],
        activeforeground=THEME["accent"],
        relief="flat",
        bd=0,
        padx=12,
        pady=5,
        cursor="hand2",
    )
    pill.pack(side="right")

    def _open_menu():
        x = pill.winfo_rootx()
        y = pill.winfo_rooty() + pill.winfo_height() + 4
        menu.tk_popup(x, y)

    pill.configure(command=_open_menu)
    return var


def ScrollColumn(pady=0, padx=0, bg=None) -> _Scope:
    """Mouse-wheel scrollable vertical container with a slim dark rounded scrollbar."""
    parent = _current_parent()
    fill_bg = _resolve_bg(bg, parent)

    outer = tk.Frame(parent, bg=fill_bg)
    outer.pack(side="left", fill="both", expand=True, padx=padx, pady=pady)

    cvs = tk.Canvas(outer, bg=fill_bg, highlightthickness=0, bd=0)
    bar = tk.Canvas(outer, width=8, bg=fill_bg, highlightthickness=0, bd=0, cursor="hand2")

    bar.pack(side="right", fill="y", padx=(4, 0))
    cvs.pack(side="left", fill="both", expand=True)

    inner = tk.Frame(cvs, bg=fill_bg)
    win_id = cvs.create_window((0, 0), window=inner, anchor="nw")

    drag = {"active": False, "hover": False, "offset_y": 0.0, "lo": 0.0, "hi": 1.0}

    def _paint_bar(*_args):
        if not bar.winfo_exists():
            return
        bar.delete("all")
        lo, hi = cvs.yview()
        drag["lo"], drag["hi"] = lo, hi
        if hi - lo >= 0.999:
            return  # Hide thumb when everything fits on screen

        h = max(1, bar.winfo_height())
        w = max(1, bar.winfo_width())
        _draw_round_rect(bar, 2, 2, w - 2, h - 2, r=3, fill="#161822", outline="")

        y1 = max(2, lo * h)
        y2 = min(h - 2, max(y1 + 24, hi * h))
        thumb_col = THEME["accent"] if (drag["active"] or drag["hover"]) else "#32364A"
        _draw_round_rect(bar, 2, y1, w - 2, y2, r=3, fill=thumb_col, outline="")

    def _yscroll(lo, hi):
        _paint_bar()

    cvs.configure(yscrollcommand=_yscroll)

    def _on_press(e):
        h = max(1, bar.winfo_height())
        lo, hi = drag["lo"], drag["hi"]
        if hi - lo >= 0.999:
            return
        y1, y2 = lo * h, max(lo * h + 24, hi * h)
        if y1 <= e.y <= y2:
            drag["active"] = True
            drag["offset_y"] = e.y - y1
        else:
            frac = max(0.0, min(1.0 - (hi - lo), (e.y / h) - (hi - lo) / 2))
            cvs.yview_moveto(frac)
        _paint_bar()

    def _on_drag(e):
        if not drag["active"]:
            return
        h = max(1, bar.winfo_height())
        span = drag["hi"] - drag["lo"]
        new_lo = max(0.0, min(1.0 - span, (e.y - drag["offset_y"]) / h))
        cvs.yview_moveto(new_lo)
        _paint_bar()

    def _on_release(_e):
        drag["active"] = False
        _paint_bar()

    def _on_wheel(e):
        if not cvs.winfo_exists():
            return
        lo, hi = cvs.yview()
        if hi - lo < 0.999:
            cvs.yview_scroll(int(-1 * (e.delta / 120)), "units")

    bar.bind("<Configure>", _paint_bar)
    bar.bind("<Enter>", lambda _e: (drag.update(hover=True), _paint_bar()))
    bar.bind("<Leave>", lambda _e: (drag.update(hover=False), _paint_bar()))
    bar.bind("<ButtonPress-1>", _on_press)
    bar.bind("<B1-Motion>", _on_drag)
    bar.bind("<ButtonRelease-1>", _on_release)

    inner.bind("<Configure>", lambda _e: (cvs.configure(scrollregion=cvs.bbox("all")), _paint_bar()))
    cvs.bind("<Configure>", lambda e: (cvs.itemconfigure(win_id, width=e.width), _paint_bar()))
    cvs.bind_all("<MouseWheel>", _on_wheel)

    return _Scope(inner)


def Spacer(height: int = 8, width: int = 0):
    parent = _current_parent()
    sp = tk.Frame(parent, bg=parent.cget("bg"), height=height, width=width)
    sp.pack(fill="x" if height else "none")
    return sp
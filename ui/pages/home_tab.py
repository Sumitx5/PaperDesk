import os
import ctypes
from collections import deque
import tkinter as tk
import psutil
from ui.assets import (
    ScrollColumn, Row, Card, Text, Button, Divider, THEME
)


class _WinGpuCounter:
    """
    Lightweight Windows PDH GPU Engine query (works on Intel iGPU, AMD, and NVIDIA
    with zero external libraries). Safely returns 0.0 if unsupported.
    """
    def __init__(self):
        self.ok = False
        self.query = ctypes.c_void_p()
        self.counter = ctypes.c_void_p()
        try:
            self.pdh = ctypes.windll.pdh
            if self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query)) == 0:
                path = r"\GPU Engine(*)\Utilization Percentage"
                if self.pdh.PdhAddEnglishCounterW(self.query, path, 0, ctypes.byref(self.counter)) == 0:
                    self.pdh.PdhCollectQueryData(self.query)
                    self.ok = True
        except Exception:
            self.ok = False

    def read(self) -> float:
        if not self.ok:
            return 0.0
        try:
            if self.pdh.PdhCollectQueryData(self.query) != 0:
                return 0.0

            class PDH_FMT_COUNTERVALUE(ctypes.Structure):
                _fields_ = [("CStatus", ctypes.c_ulong), ("doubleValue", ctypes.c_double)]

            val = PDH_FMT_COUNTERVALUE()
            if self.pdh.PdhGetFormattedCounterValue(self.counter, 0x00000200, None, ctypes.byref(val)) == 0:
                return max(0.0, min(100.0, float(val.doubleValue)))
        except Exception:
            pass
        return 0.0


def _draw_ring_gauge(
    cvs: tk.Canvas,
    pct: float,
    title: str,
    subtitle: str,
    accent: str,
):
    cvs.delete("all")
    w = max(cvs.winfo_width(), 120)
    cx = w / 2
    cy = 40
    r = 28

    # Outer dark track ring
    cvs.create_oval(
        cx - r, cy - r, cx + r, cy + r,
        outline="#222534", width=6,
    )

    # Progress arc (starts at 12 o'clock, sweeps clockwise)
    clamped = max(0.0, min(100.0, pct))
    extent = -(clamped / 100.0) * 359.9
    if clamped > 0.5:
        cvs.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=90, extent=extent,
            style="arc", outline=accent, width=6,
        )

    cvs.create_text(
        cx, cy,
        text=f"{int(round(clamped))}%",
        fill=THEME["text"],
        font=("Segoe UI", 11, "bold"),
    )
    cvs.create_text(
        cx, cy + r + 15,
        text=title,
        fill=THEME["text"],
        font=("Segoe UI", 9, "bold"),
    )
    cvs.create_text(
        cx, cy + r + 30,
        text=subtitle,
        fill=THEME["muted"],
        font=("Segoe UI", 8),
    )


def _draw_sparkline(
    cvs: tk.Canvas,
    cpu_hist: deque[float],
    ram_hist: deque[float],
    gpu_hist: deque[float],
):
    cvs.delete("all")
    w = max(cvs.winfo_width(), 400)
    h = max(cvs.winfo_height(), 96)
    pad_l, pad_r, pad_t, pad_b = 10, 10, 22, 10
    plot_w = max(10, w - pad_l - pad_r)
    plot_h = max(10, h - pad_t - pad_b)

    cvs.create_rectangle(0, 0, w, h, fill="#0E1017", outline=THEME["border"], width=1)
    for frac in (0.25, 0.5, 0.75):
        gy = pad_t + plot_h * frac
        cvs.create_line(pad_l, gy, w - pad_r, gy, fill="#191C28", dash=(2, 4))

    legend = [
        ("● CPU", THEME["accent"], 12),
        ("● RAM", "#38BDF8", 68),
        ("● GPU", THEME["success"], 126),
    ]
    for label, col, lx in legend:
        cvs.create_text(lx, 11, text=label, fill=col, font=("Segoe UI", 8, "bold"), anchor="w")

    cvs.create_text(
        w - 12, 11,
        text="Last 45s",
        fill=THEME["muted"],
        font=("Segoe UI", 7.5),
        anchor="e",
    )

    def _plot_series(data: deque[float], color: str, fill_poly: str | None = None):
        pts = list(data)
        if len(pts) < 2:
            return
        pts_max = 29
        step_x = plot_w / pts_max
        offset_x = pad_l + (pts_max - (len(pts) - 1)) * step_x
        coords = []
        for i, val in enumerate(pts):
            x = offset_x + i * step_x
            y = pad_t + plot_h * (1.0 - max(0.0, min(100.0, val)) / 100.0)
            coords.extend([x, y])

        if fill_poly and len(coords) >= 4:
            poly = [coords[0], pad_t + plot_h] + coords + [coords[-2], pad_t + plot_h]
            cvs.create_polygon(poly, fill=fill_poly, outline="")

        cvs.create_line(*coords, fill=color, width=2, smooth=True)
        lx, ly = coords[-2], coords[-1]
        cvs.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, fill=color, outline="")

    _plot_series(ram_hist, "#38BDF8")
    _plot_series(gpu_hist, THEME["success"])
    _plot_series(cpu_hist, THEME["accent"], fill_poly="#240C12")


def build_home_tab(parent, cfg: dict, save_fn, switch_tab_fn):
    ui_proc = psutil.Process(os.getpid())
    psutil.cpu_percent(interval=None)
    gpu_reader = _WinGpuCounter()

    host_pid = int(os.environ.get("PaperDesk_HOST_PID", "0") or "0")
    host_proc = None
    if host_pid > 0:
        try:
            host_proc = psutil.Process(host_pid)
            host_proc.cpu_percent(interval=None)
        except Exception:
            host_proc = None

    cpu_hist: deque[float] = deque([0.0] * 12, maxlen=30)
    ram_hist: deque[float] = deque([psutil.virtual_memory().percent] * 12, maxlen=30)
    gpu_hist: deque[float] = deque([0.0] * 12, maxlen=30)

    taskbar_cfg = cfg.get("taskbar", {})
    wall_cfg = cfg.get("wallpaper", {})
    active_video = os.path.basename(wall_cfg.get("video_path", "")) or "None selected"

    with ScrollColumn(padx=(0, 4)):
        # 1. Live System & Engine Telemetry Card
        with Card(
            title="System & Engine Telemetry",
            label="● Live",
            description="Real-time CPU, Memory, and GPU utilization across your desktop session.",
        ):
            # Explicit width=130 lets all 3 canvases split the Row evenly!
            with Row(pady=(2, 4)) as gauge_row:
                cpu_cvs = tk.Canvas(gauge_row, width=130, height=112, bg=THEME["surface"], highlightthickness=0, bd=0)
                cpu_cvs.pack(side="left", fill="x", expand=True)

                ram_cvs = tk.Canvas(gauge_row, width=130, height=112, bg=THEME["surface"], highlightthickness=0, bd=0)
                ram_cvs.pack(side="left", fill="x", expand=True)

                gpu_cvs = tk.Canvas(gauge_row, width=130, height=112, bg=THEME["surface"], highlightthickness=0, bd=0)
                gpu_cvs.pack(side="left", fill="x", expand=True)

            Divider(pady=4)

            with Row(pady=(2, 0)):
                engine_lbl = Text(
                    "Engine: Standalone UI Mode",
                    size=9,
                    weight="bold",
                    color=THEME["text"],
                    side="left",
                )
                ui_ram_lbl = Text(
                    "Dashboard UI: -- MB",
                    size=9,
                    color=THEME["muted"],
                    side="right",
                )

        # 2. Active Modules & Quick Navigation Card
        Text("Session Modules", size=10, weight="bold", color=THEME["muted"], pady=(8, 4))
        with Card(
            title="Active Configuration",
            label="D3D11VA",
            description="Current status of your wallpaper and taskbar modules.",
        ):
            with Row(pady=(2, 2)):
                Text("Live Wallpaper:", size=9.5, weight="bold", color=THEME["text"], side="left")
                Text(
                    f"  {'Enabled' if wall_cfg.get('enabled', False) else 'Disabled'}  ({active_video})",
                    size=9.5,
                    color=THEME["accent"],
                    side="left",
                )

            with Row(pady=(2, 2)):
                Text("Taskbar Frost:", size=9.5, weight="bold", color=THEME["text"], side="left")
                tb_mode = taskbar_cfg.get("style", "Clear")
                Text(
                    f"  {'Enabled' if taskbar_cfg.get('enabled', False) else 'Disabled'}  •  {tb_mode}",
                    size=9.5,
                    color="#38BDF8" if taskbar_cfg.get("enabled", False) else THEME["muted"],
                    side="left",
                )

            with Row(pady=(2, 8)):
                Text("Smart Pause:", size=9.5, weight="bold", color=THEME["text"], side="left")
                Text(
                    f"  {'Enabled' if wall_cfg.get('pause_on_maximize', True) else 'Disabled'}",
                    size=9.5,
                    color=THEME["success"] if wall_cfg.get("pause_on_maximize", True) else THEME["muted"],
                    side="left",
                )

            with Row():
                Button("Configure Wallpaper", on_click=lambda: switch_tab_fn("wallpaper"), accent=True)
                Button("Configure Taskbar", on_click=lambda: switch_tab_fn("taskbar"), padx=8)

    def refresh_stats():
        if not ui_ram_lbl.winfo_exists():
            return
        try:
            sys_cpu = psutil.cpu_percent(interval=None)
            vm = psutil.virtual_memory()
            sys_ram_pct = vm.percent
            used_gb = vm.used / (1024 ** 3)
            total_gb = vm.total / (1024 ** 3)
            sys_gpu = gpu_reader.read()

            cpu_hist.append(sys_cpu)
            ram_hist.append(sys_ram_pct)
            gpu_hist.append(sys_gpu)

            _draw_ring_gauge(
                cpu_cvs,
                sys_cpu,
                "CPU Load",
                f"{psutil.cpu_count(logical=True) or 4} Threads",
                THEME["accent"],
            )
            _draw_ring_gauge(
                ram_cvs,
                sys_ram_pct,
                "System RAM",
                f"{used_gb:.1f} / {total_gb:.1f} GB",
                "#38BDF8",
            )
            _draw_ring_gauge(
                gpu_cvs,
                sys_gpu,
                "GPU Engine",
                "D3D11 / Media",
                THEME["success"],
            )

            _draw_sparkline(cpu_hist, ram_hist, gpu_hist)

            ui_mb = ui_proc.memory_info().rss / (1024 * 1024)
            ui_ram_lbl.configure(text=f"Dashboard UI: {ui_mb:.1f} MB")

            if host_proc and host_proc.is_running():
                eng_mb = host_proc.memory_info().rss / (1024 * 1024)
                eng_cpu = host_proc.cpu_percent(interval=None) / max(1, psutil.cpu_count() or 1)
                engine_lbl.configure(text=f"Paper Desk Engine: {eng_mb:.1f} MB  |  {eng_cpu:.1f}% CPU")
            else:
                engine_lbl.configure(text="Paper Desk Engine: Standalone UI Mode")
        except Exception:
            pass

        parent.after(1500, refresh_stats)

    refresh_stats()
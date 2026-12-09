# PaperDesk
**Ultra-Lightweight Win32 Live Wallpaper & Taskbar Engine for Windows 11**

> [!NOTE]
> Some features are still under Development 😞 it's just a beta release of app. Taskbar doesn't works properly too.

PaperDesk is a minimal, high-performance Windows 11 desktop customization utility built in Python. By separating the background rendering daemon from a composable Tkinter dashboard UI, PaperDesk delivers hardware-accelerated video wallpapers (`libmpv` + `D3D11VA`) and custom taskbar transparency (`Clear`, `Blur`, `Acrylic`) while keeping idle RAM usage around **~40-80 MB** and **0.0%-4% idle CPU**.

---

## Key Features

### Live Video Wallpaper Engine (`libmpv` + `WorkerW`)
* **Hardware-Accelerated Playback:** Zero-copy D3D11 GPU decoding (`hwdec=d3d11va`) mounted directly behind desktop icons via Windows `WorkerW`.
* **16:9 Live Preview & Recent Walls:** Instant Windows Shell thumbnail previews and an auto-pruned **Recent Walls** history that automatically removes moved or deleted files.
* **Smart Eco Auto-Pause:** Automatically pauses video decoding and trims working-set memory when:
  * Any window is maximized or running in fullscreen (0% GPU overhead while gaming).
  * Windows **Battery Saver** turns on or the laptop is unplugged on battery power.
  * The workstation is locked (`Win + L`) or the display sleeps.
* **Scaling & Audio Controls:** Supports **Fill (Crop)**, **Fit (Letterbox)**, and **Stretch** modes alongside mute and volume controls.

### Windows 11 Taskbar Frost
* **Multiple Transparency Styles:** Switch between **Clear**, **Blur**, **Acrylic**, and **Opaque** modes with adjustable tint opacity and custom color presets.
* **Context-Aware Auto-Switch:** Automatically adapts taskbar appearance when a window is maximized or when the Start Menu / Search flyout opens.
* **Live Preview Strip:** Real-time interactive taskbar preview inside the dashboard before applying changes.

### Dual-Process Architecture & Live Telemetry
* **Zero UI RAM Overhead When Closed:** Closing the dashboard completely terminates the Tkinter UI process and frees all UI RAM while the lightweight system-tray daemon continues running in the background.
* **Real-Time Telemetry Dashboard:** Live radial gauges and a 45-second rolling sparkline chart tracking system **CPU**, **RAM**, **GPU Engine**, and PaperDesk process memory.

---

## Project Structure

```text
PaperDesk/
├── app.py                  # Single-instance background tray daemon & IPC launcher
├── filehandler.py          # YAML settings persistence & live mtime reloader
├── engine/
│   ├── wallpaper.py        # Win32 WorkerW host & libmpv D3D11VA playback loop
│   └── taskbar.py          # Windows 11 taskbar DWM transparency controller
├── storage/
│   └── __init__.py         # SettingsHandler exports
├── ui/
│   ├── assets.py           # Custom composable dark-mode Tkinter DSL (Card, Toggle, Slider, Select, ScrollColumn)
│   ├── dashboard.py        # Multi-tab dashboard shell with Windows Acrylic backdrop
│   └── pages/
│       ├── home_tab.py     # Live CPU/RAM/GPU radial gauges & sparkline telemetry
│       ├── taskbar_tab.py  # Taskbar style, opacity, tint & dynamic state controls
│       ├── wallpaper_tab.py# Video picker, thumbnail preview & Recent Walls manager
│       └── settings_tab.py # Eco power rules, fullscreen pause & startup settings
└── data/
    └── icons/              # Sidebar navigation & UI icons

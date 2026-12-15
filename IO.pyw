
"""
I&O - System Tray Audio Control
Shows an "I&O" icon in the system tray.
Click it -> opens a window with:
  - Volume control
  - Input device dropdown
  - Output device dropdown

Install:
    pip install pystray pillow sounddevice

On Windows, volume control uses pycaw if available:
    pip install pycaw comtypes
Otherwise it falls back to a slider that just shows / stores the value.

Run:
    python io_tray.py
"""

import threading
import tkinter as tk
from tkinter import ttk
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None

try:
    import pystray
except ImportError:
    pystray = None

# --- Audio backends (optional, graceful fallback) ---
try:
    import sounddevice as sd
    HAS_SD = True
except Exception:
    HAS_SD = False
    sd = None

# Windows volume via pycaw
_volume_backend = None
if sys.platform == "win32":
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        _volume_backend = interface.QueryInterface(IAudioEndpointVolume)
        HAS_PYCAW = True
    except Exception:
        HAS_PYCAW = False
        _volume_backend = None
else:
    HAS_PYCAW = False


def get_volume():
    if HAS_PYCAW and _volume_backend:
        try:
            return int(round(_volume_backend.GetMasterVolumeLevelScalar() * 100))
        except Exception:
            pass
    return 50

def set_volume(val: int):
    val = max(0, min(100, int(val)))
    if HAS_PYCAW and _volume_backend:
        try:
            _volume_backend.SetMasterVolumeLevelScalar(val / 100.0, None)
        except Exception:
            pass
    print(f"Volume set to {val}%")

def get_devices():
    """Returns (inputs, outputs) lists of device names."""
    if HAS_SD:
        try:
            devices = sd.query_devices()
            inputs = []
            outputs = []
            for d in devices:
                name = d['name']
                if d['max_input_channels'] > 0 and name not in inputs:
                    inputs.append(name)
                if d['max_output_channels'] > 0 and name not in outputs:
                    outputs.append(name)
            if not inputs:
                inputs = ["Default Microphone"]
            if not outputs:
                outputs = ["Default Speakers"]
            return inputs, outputs
        except Exception as e:
            print("sounddevice error:", e)
    # Fallback - so UI still works without sounddevice
    return ["Default Microphone", "Microphone (Built-in)"], ["Default Speakers", "Headphones", "Speakers (Built-in)"]

def set_default_device(name, kind):
    # sounddevice can't change OS default on all platforms.
    # This is where you'd hook OS-specific code.
    # For now we store it and print it - the dropdown still works as a selector.
    print(f"Selected {kind} device: {name}")
    # On Windows you could use pycaw / nircmd / PowerShell Set-AudioDevice here.
    # On macOS: SwitchAudioSource, on Linux: pactl / wpctl


# --- Tray icon image: "I&O" ---
def make_icon_image():
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Rounded dark background
    draw.rounded_rectangle([2, 2, size-2, size-2], radius=14, fill=(30, 30, 38, 255))
    draw.rounded_rectangle([2, 2, size-2, size-2], radius=14, outline=(0, 200, 255, 255), width=3)
    # Text
    try:
        font = ImageFont.truetype("arial.ttf", 20)
        font_small = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
        font_small = font
    draw.text((size//2, 22), "I&O", fill=(255, 255, 255, 255), font=font, anchor="mm")
    draw.text((size//2, 44), "AUDIO", fill=(0, 200, 255, 255), font=font_small, anchor="mm")
    return img


# --- Main window ---
_window = None
_window_lock = threading.Lock()

def open_window(icon=None):
    global _window
    with _window_lock:
        if _window is not None and _window.winfo_exists():
            _window.lift()
            _window.focus_force()
            return
        # Must create Tk in main-ish thread - we use a new thread with its own loop
        # To keep it simple, create window in this thread (called from tray click)
        pass

    # Create window
    root = tk.Tk()
    _window = root
    root.title("I&O - Audio")
    root.geometry("380x480")
    root.resizable(True, True)
    root.minsize(360, 440)
    # Keep on top so it feels like a tray popup
    root.attributes("-topmost", True)

    def on_close():
        global _window
        _window = None
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    main = ttk.Frame(root, padding=20)
    main.pack(fill="both", expand=True)

    ttk.Label(main, text="I&O", font=("Segoe UI", 20, "bold")).pack(anchor="w")
    ttk.Label(main, text="Audio Controls", font=("Segoe UI", 10), foreground="gray").pack(anchor="w", pady=(0, 10))

    inputs, outputs = get_devices()
    current_vol = get_volume()

    # --- Volume ---
    ttk.Label(main, text="Volume", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    vol_row = ttk.Frame(main)
    vol_row.pack(fill="x", pady=(4, 12))

    vol_var = tk.IntVar(value=current_vol)
    vol_label = ttk.Label(vol_row, text=f"{current_vol}%", width=5)
    vol_label.pack(side="right")

    def on_vol_change(val):
        v = int(float(val))
        vol_var.set(v)
        vol_label.config(text=f"{v}%")
        set_volume(v)

    vol_slider = ttk.Scale(vol_row, from_=0, to=100, orient="horizontal",
                          variable=vol_var, command=on_vol_change)
    vol_slider.pack(side="left", fill="x", expand=True)

    # Also a Volume dropdown (as requested: dropdowns) - presets
    ttk.Label(main, text="Volume Preset", font=("Segoe UI", 9)).pack(anchor="w")
    vol_presets = ["Mute (0%)", "Quiet (25%)", "Medium (50%)", "Loud (75%)", "Max (100%)"]
    vol_preset_var = tk.StringVar(value=vol_presets[2] if current_vol == 50 else f"Custom ({current_vol}%)")
    def on_preset_change(*_):
        mapping = {"Mute (0%)": 0, "Quiet (25%)": 25, "Medium (50%)": 50, "Loud (75%)": 75, "Max (100%)": 100}
        sel = vol_preset_var.get()
        if sel in mapping:
            vol_var.set(mapping[sel])
            vol_slider.set(mapping[sel])
            vol_label.config(text=f"{mapping[sel]}%")
            set_volume(mapping[sel])
    vol_preset_var.trace_add("write", on_preset_change)
    vol_combo = ttk.Combobox(main, textvariable=vol_preset_var, values=vol_presets, state="readonly")
    vol_combo.pack(fill="x", pady=(2, 14))

    # --- Input device ---
    ttk.Label(main, text="Input device", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    input_var = tk.StringVar(value=inputs[0])
    input_combo = ttk.Combobox(main, textvariable=input_var, values=inputs, state="readonly")
    input_combo.pack(fill="x", pady=(4, 14))
    input_combo.bind("<<ComboboxSelected>>", lambda e: set_default_device(input_var.get(), "Input"))

    # --- Output device ---
    ttk.Label(main, text="Output device", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    output_var = tk.StringVar(value=outputs[0])
    output_combo = ttk.Combobox(main, textvariable=output_var, values=outputs, state="readonly")
    output_combo.pack(fill="x", pady=(4, 10))
    output_combo.bind("<<ComboboxSelected>>", lambda e: set_default_device(output_var.get(), "Output"))

    # Refresh button
    def refresh():
        ins, outs = get_devices()
        input_combo.config(values=ins)
        output_combo.config(values=outs)
        if ins and input_var.get() not in ins:
            input_var.set(ins[0])
        if outs and output_var.get() not in outs:
            output_var.set(outs[0])
    ttk.Button(main, text="Refresh devices", command=refresh).pack(fill="x", pady=(10, 0), side="bottom")

    root.mainloop()
    _window = None


def main():
    if pystray is None or Image is None:
        print("Missing deps. Run: pip install pystray pillow sounddevice")
        # Fallback: just open window without tray
        open_window()
        return

    def on_click(icon, item):
        # Run window in separate thread so tray stays alive
        threading.Thread(target=open_window, daemon=True).start()

    def on_quit(icon, item):
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open I&O", on_click, default=True),
        pystray.MenuItem("Quit", on_quit),
    )
    icon = pystray.Icon("I&O", make_icon_image(), "I&O Audio", menu)
    icon.run()

if __name__ == "__main__":
    main()

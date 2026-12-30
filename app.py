"""MTA Model Mod Builder - desktop app (experimental).

Makes a ready MTA model resource from a .txd and a .dff file.
Works for vehicles, peds, weapons and any custom model ID.

The 3D preview opens only when you click "View 3D Preview".
Output folder: meta.xml, client.lua, the .txd file and the .dff file.
"""

import base64
import json
import os
import re
import shutil
import sys
import threading
import urllib.request
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import dff_view
import models_data as md

APP_TITLE = "Model Mod Builder"
APP_VERSION = "1.0.2"
SETTINGS_FILE = "settings.json"

# Update patches (changelog) shown in Settings -> Update patches
CHANGELOG = [
    ("1.0.2", "Current version",
     "- Added MTA-style vehicle color support to the 3D preview.\n"
     "- Color panel with up to 4 color slots; unused slots are grayed out.\n"
     "- Hex color input, color picker, darken/contrast slider, palette.\n"
     "- Icons across the UI; settings button is now an icon.\n"
     "- Update check and credits moved into Settings.\n"
     "- Update patches viewer shows this and past updates.\n"
     "- 3D preview window stays on top of the app."),
    ("1.0.1", "Previous update",
     "- Refreshed the UI: modern theme, cards, buttons and layout.\n"
     "- Improved model list selection and preview canvas spacing."),
    ("1.0.0", "First release",
     "- First release of Model Mod Builder.\n"
     "- Turn a TXD and a DFF into a ready MTA resource.\n"
     "- 3D preview of the DFF on demand.\n"
     "- Settings for author name and output folder.\n"
     "- GitHub update check with installer download."),
]

# Theme
BG = "#070a10"
PANEL = "#0f1520"
FIELD = "#0a0f18"
BORDER = "#1c2636"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#60a5fa"
GREEN = "#10b981"
GREEN_HOVER = "#34d399"
TEXT = "#e5e7eb"
DIM = "#94a3b8"
RED = "#ef4444"

FONT = "Segoe UI"
FONT_BOLD = "Segoe UI Semibold"

RESOURCE_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def resource_path(name):
    """Path of a bundled file (works in the source folder and in the .exe)."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, name)


def settings_path():
    """Settings file: %APPDATA%\\ModelModBuilder for the installed .exe,
    next to the script when run from source."""
    if getattr(sys, "frozen", False):
        base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                            "ModelModBuilder")
        try:
            os.makedirs(base, exist_ok=True)
        except OSError:
            base = os.path.dirname(os.path.abspath(sys.executable))
        return os.path.join(base, SETTINGS_FILE)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), SETTINGS_FILE)


# ---------------------------------------------------------------------------
# File generation
# ---------------------------------------------------------------------------
def xml_escape(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def lua_escape(text):
    return str(text).replace("\\", "\\\\").replace("'", "\\'")


def render_meta_xml(author, mod_name, txd_name, dff_name):
    return (
        "<meta>\n"
        f'    <info author="{xml_escape(author)}" type="misc" name="{xml_escape(mod_name)}" version="1.0.0" />\n'
        "\n"
        '    <script src="client.lua" type="client" />\n'
        "\n"
        f'    <file src="{xml_escape(txd_name)}" />\n'
        f'    <file src="{xml_escape(dff_name)}" />\n'
        "</meta>\n"
    )


def render_client_lua(model_id, txd_name, dff_name):
    return (
        "addEventHandler('onClientResourceStart', resourceRoot,\n"
        "function()\n"
        f"    local modelID = {int(model_id)}\n"
        "\n"
        f"    local txd = engineLoadTXD('{lua_escape(txd_name)}')\n"
        "    engineImportTXD(txd, modelID)\n"
        "\n"
        f"    local dff = engineLoadDFF('{lua_escape(dff_name)}', modelID)\n"
        "    engineReplaceModel(dff, modelID)\n"
        "end\n"
        ")\n"
    )


def is_valid_resource_name(name):
    return bool(RESOURCE_NAME_RE.match(name or ""))


def parse_version(text):
    """Turn a version string like 'v1.2.3' into a tuple of ints."""
    text = (text or "").strip().lstrip("vV").split("-")[0]
    parts = []
    for piece in text.split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def create_resource(output_parent, resource_name, txd_path, dff_path,
                    model_id, author, mod_name):
    """Create the resource folder with all 4 files. Returns the folder path."""
    folder = os.path.join(output_parent, resource_name)
    os.makedirs(folder, exist_ok=True)

    txd_name = os.path.basename(txd_path)
    dff_name = os.path.basename(dff_path)
    dst_txd = os.path.join(folder, txd_name)
    dst_dff = os.path.join(folder, dff_name)

    if os.path.abspath(txd_path) != os.path.abspath(dst_txd):
        shutil.copy2(txd_path, dst_txd)
    if os.path.abspath(dff_path) != os.path.abspath(dst_dff):
        shutil.copy2(dff_path, dst_dff)

    with open(os.path.join(folder, "meta.xml"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(render_meta_xml(author, mod_name, txd_name, dff_name))

    with open(os.path.join(folder, "client.lua"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(render_client_lua(model_id, txd_name, dff_name))

    return folder


# ---------------------------------------------------------------------------
# Settings (saved in settings.json next to the app)
# ---------------------------------------------------------------------------
class Settings:
    DEFAULTS = {
        "author": "",
        "output_dir": "",
        "open_after_save": True,
        "update_repo": "homeless-sasquatch69/VehicleModBuilder",
        "check_updates_on_start": False,
        "accent": "#3b82f6",
    }

    def __init__(self, path=None):
        if path is None:
            path = settings_path()
        self.path = path
        self.data = dict(self.DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for key in self.DEFAULTS:
                    if key in saved:
                        self.data[key] = saved[key]
        except Exception:
            pass

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
        except Exception:
            pass

    def get(self, key):
        return self.data.get(key, self.DEFAULTS.get(key))

    def set(self, key, value):
        self.data[key] = value


# ---------------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------------
def flat_entry(parent, textvariable, width=20, font=None):
    e = tk.Entry(parent, textvariable=textvariable, width=width,
                 bg=FIELD, fg=TEXT, insertbackground=ACCENT,
                 selectbackground="#1d4ed8", selectforeground="#ffffff",
                 relief="flat", highlightthickness=1,
                 highlightbackground=BORDER, highlightcolor=ACCENT,
                 font=font or (FONT, 10))
    return e


def hex_to_rgb(h):
    h = (h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        return (96, 165, 250)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (96, 165, 250)


# App color presets (accent color). The whole UI follows ACCENT.
ACCENT_PRESETS = [
    ("Blue", "#3b82f6"),
    ("Indigo", "#6366f1"),
    ("Purple", "#8b5cf6"),
    ("Pink", "#ec4899"),
    ("Red", "#ef4444"),
    ("Orange", "#f97316"),
    ("Amber", "#f59e0b"),
    ("Green", "#10b981"),
    ("Teal", "#14b8a6"),
    ("Cyan", "#06b6d4"),
]


def _lighten(hexcolor, factor=0.25):
    r, g, b = hex_to_rgb(hexcolor)
    return "#%02x%02x%02x" % (
        min(255, int(r + (255 - r) * factor)),
        min(255, int(g + (255 - g) * factor)),
        min(255, int(b + (255 - b) * factor)),
    )


def apply_accent(color):
    """Set the global ACCENT / ACCENT_HOVER used across the app."""
    global ACCENT, ACCENT_HOVER
    if not color:
        color = "#3b82f6"
    ACCENT = color
    ACCENT_HOVER = _lighten(color, 0.22)


_ICON_CACHE = {}


def load_icon(name, size=18):
    """Load a bundled icon PNG as a tk.PhotoImage (cached)."""
    key = (name, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    path = resource_path(os.path.join("icons", name + ".png"))
    img = None
    try:
        img = tk.PhotoImage(file=path)
        if img.width() != size or img.height() != size:
            # Nearest-ish resize via subsample/zoom is coarse; icons are 18px already.
            pass
    except tk.TclError:
        img = None
    _ICON_CACHE[key] = img
    return img


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


# ---------------------------------------------------------------------------
# 3D Preview window (opened on demand)
# ---------------------------------------------------------------------------
class PreviewWindow:
    def __init__(self, app, dff_path, vehicle_mode=False):
        self.app = app
        self.path = dff_path
        self.vehicle_mode = bool(vehicle_mode)
        self.mesh = None
        self.yaw = -0.75
        self.pitch = 0.32
        self.zoom = 1.0
        self.photo = None
        self._drag = None
        self._pending = None
        self._csize = (480, 420)

        # Vehicle color slots (up to 4, like MTA)
        self.max_slots = 4 if self.vehicle_mode else 1
        self.color_slots = self.max_slots
        self.slot_hex = [tk.StringVar(value="#60a5fa") for _ in range(4)]
        self.slot_dark = [tk.DoubleVar(value=0.0) for _ in range(4)]
        self.active_slot = 0
        self.slot_widgets = []
        self._color_debounce = None

        win = tk.Toplevel(app.root)
        self.win = win
        win.title("3D Preview - " + os.path.basename(dff_path))
        win.configure(bg=BG)
        win.geometry("960x780")
        win.minsize(640, 520)
        win.transient(app.root)
        try:
            win.attributes("-topmost", True)
            win.lift()
            win.focus_force()
        except tk.TclError:
            pass

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=22, pady=(16, 10))
        tk.Label(head, text="3D Preview", bg=BG, fg=TEXT,
                 font=(FONT_BOLD, 15)).pack(side="left")
        tk.Label(head, text=os.path.basename(dff_path), bg=BG, fg=ACCENT,
                 font=(FONT, 10)).pack(side="left", padx=(12, 0), pady=(4, 0))
        tk.Label(head, text="Drag to rotate  ·  Wheel to zoom", bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side="right", pady=(4, 0))

        wrap = tk.Frame(win, bg=BORDER)
        wrap.pack(fill="both", expand=True, padx=22)
        self.canvas = tk.Canvas(wrap, bg="#0b1017", highlightthickness=0, bd=0,
                                cursor="hand2")
        self.canvas.pack(fill="both", expand=True, padx=1, pady=1)
        self.img_id = self.canvas.create_image(0, 0, anchor="center",
                                               state="hidden")
        self.placeholder = self.canvas.create_text(
            0, 0, text="Reading the model...", fill=DIM, font=(FONT, 11))
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._on_drag_start)
        self.canvas.bind("<B1-Motion>", self._on_drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_drag_end)
        self.canvas.bind("<MouseWheel>", self._on_wheel)

        bar = tk.Frame(win, bg=BG)
        bar.pack(fill="x", padx=22, pady=(12, 16))
        self.info = tk.Label(bar, text="", bg=BG, fg=DIM, font=(FONT, 9),
                             justify="left", anchor="w")
        self.info.pack(side="left", fill="x", expand=True)
        self.app._btn(bar, "Reset view", self._reset_view, kind="ghost",
                      padx=12, pady=6, font=(FONT, 9),
                      image=self.app._icon("refresh"),
                      compound="left").pack(side="right")
        self.app._btn(bar, "Close", win.destroy, kind="outline",
                      padx=12, pady=6, font=(FONT, 9),
                      image=self.app._icon("close"),
                      compound="left").pack(side="right", padx=(0, 8))

        win.update_idletasks()
        try:
            px = app.root.winfo_rootx() + (app.root.winfo_width() - win.winfo_width()) // 2
            py = app.root.winfo_rooty() + (app.root.winfo_height() - win.winfo_height()) // 2
            win.geometry(f"+{max(0, px)}+{max(0, py)}")
        except tk.TclError:
            pass
        win.update()

        try:
            self.mesh = dff_view.parse_dff(dff_path)
        except Exception:
            self.mesh = None

        if not self.mesh:
            self.canvas.itemconfigure(
                self.placeholder,
                text="This DFF cannot be previewed.\n"
                     "Its format is not supported (native or compressed).\n"
                     "You can still save the mod.",
                justify="center")
            self.info.configure(text="Preview not available for this file.")
            self.app._set_preview_info("Preview not available for this file.")
            return

        sx, sy, sz = self.mesh["size"]
        self.info.configure(
            text=(f"{self.mesh['tri_count']:,} triangles  ·  "
                  f"{self.mesh['vert_count']:,} vertices  ·  "
                  f"{self.mesh['geometry_count']} mesh parts\n"
                  f"Size: {sx:.2f} × {sy:.2f} × {sz:.2f} m  (X × Y × Z)")
        )
        self.app._set_preview_info(
            f"Verification: {self.mesh['vert_count']:,} vertices, "
            f"{self.mesh['tri_count']:,} triangles, "
            f"{self.mesh['geometry_count']} mesh parts.\n"
            f"Size: {sx:.2f} × {sy:.2f} × {sz:.2f} m (X × Y × Z)"
        )
        self._schedule("full", 30)

    # ---------------- color panel ----------------
    def _build_color_panel(self, win):
        panel = tk.Frame(win, bg=PANEL, highlightthickness=1,
                         highlightbackground=BORDER)
        panel.pack(fill="x", padx=22, pady=(0, 8))

        head = tk.Frame(panel, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(head, text="VEHICLE COLORS", bg=PANEL, fg=TEXT,
                 font=(FONT_BOLD, 9)).pack(side="left")
        tk.Label(head, text="MTA-style color slots. Unused slots are grayed out.",
                 bg=PANEL, fg=DIM, font=(FONT, 8)).pack(side="left", padx=(10, 0))

        slots_row = tk.Frame(panel, bg=PANEL)
        slots_row.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(slots_row, text="Color slots", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left")
        values = [str(n) for n in (1, 2, 3, 4) if n <= self.max_slots]
        if not values:
            values = ["1"]
        self.slots_var = tk.StringVar(value=str(self.color_slots))
        box = ttk.Combobox(slots_row, textvariable=self.slots_var,
                           state="readonly", values=values, width=5,
                           font=(FONT, 9))
        box.pack(side="left", padx=(8, 12))
        box.bind("<<ComboboxSelected>>", lambda _e: self._on_slots_change())

        palette_btn = self.app._btn(slots_row, "🎨 Palette", self._open_palette,
                                    kind="outline", padx=10, pady=3,
                                    font=(FONT, 8))
        palette_btn.pack(side="right")
        self.app._btn(slots_row, "↺ Reset colors", self._reset_colors,
                      kind="ghost", padx=10, pady=3, font=(FONT, 8)).pack(side="right", padx=(0, 6))

        self.slots_frame = tk.Frame(panel, bg=PANEL)
        self.slots_frame.pack(fill="x", padx=12, pady=(0, 8))
        for i in range(4):
            self._make_slot(self.slots_frame, i)

        self._apply_slot_state()
        self._bind_color_traces()

    def _make_slot(self, parent, i):
        col = tk.Frame(parent, bg=FIELD, highlightthickness=1,
                       highlightbackground=BORDER, padx=8, pady=6)
        col.grid(row=0, column=i, padx=4, pady=2, sticky="nsew")
        parent.columnconfigure(i, weight=1)

        tk.Label(col, text=f"Color {i + 1}", bg=FIELD, fg=DIM,
                 font=(FONT, 8)).pack(anchor="w")

        swatch = tk.Button(col, text="", bg=self.slot_hex[i].get(),
                           width=4, height=1, relief="flat", bd=0,
                           highlightthickness=1, highlightbackground=BORDER,
                           cursor="hand2",
                           command=lambda idx=i: self._pick_slot(idx))
        swatch.pack(anchor="w", pady=(2, 4))

        entry = flat_entry(col, self.slot_hex[i], width=9, font=(FONT, 9))
        entry.pack(fill="x", pady=(0, 4))

        tk.Label(col, text="Darken", bg=FIELD, fg=DIM, font=(FONT, 8)).pack(anchor="w")
        scale = tk.Scale(col, from_=0, to=70, orient="horizontal",
                         variable=self.slot_dark[i], showvalue=False,
                         bg=FIELD, fg=TEXT, troughcolor=BORDER,
                         highlightthickness=0, bd=0, length=120,
                         command=lambda _v: self._schedule_color())
        scale.pack(fill="x")

        self.slot_widgets.append({
            "frame": col, "swatch": swatch, "entry": entry, "scale": scale,
        })

    def _pick_slot(self, idx):
        self.active_slot = idx
        try:
            import tkinter.colorchooser as cc
            color = cc.askcolor(color=self.slot_hex[idx].get(),
                                parent=self.win, title=f"Pick color {idx + 1}")
            if color and color[1]:
                self.slot_hex[idx].set(color[1])
        except Exception:
            pass
        self._schedule_color()

    def _apply_slot_state(self):
        n = self.color_slots
        for i, w in enumerate(self.slot_widgets):
            enabled = i < n
            state = "normal" if enabled else "disabled"
            try:
                w["swatch"].configure(state=state,
                                      bg=(self.slot_hex[i].get() if enabled else "#2a3444"))
                w["entry"].configure(state=state)
                w["scale"].configure(state=state)
                w["frame"].configure(bg=(FIELD if enabled else "#1a2230"))
            except tk.TclError:
                pass

    def _bind_color_traces(self):
        for i in range(4):
            self.slot_hex[i].trace_add("write", lambda *_: self._on_hex_change())

    def _on_hex_change(self):
        # update swatches
        for i, w in enumerate(self.slot_widgets):
            try:
                w["swatch"].configure(bg=self.slot_hex[i].get())
            except tk.TclError:
                pass
        self._schedule_color()

    def _on_slots_change(self):
        try:
            self.color_slots = int(self.slots_var.get())
        except ValueError:
            self.color_slots = 1
        self._apply_slot_state()
        self._schedule_color()

    def _reset_colors(self):
        for i in range(4):
            self.slot_hex[i].set("#60a5fa")
            self.slot_dark[i].set(0.0)
        self._schedule_color()

    def _open_palette(self):
        # Build a quick palette popup
        win = tk.Toplevel(self.win)
        win.title("Color palette")
        win.configure(bg=BG)
        win.transient(self.win)
        win.grab_set()
        presets = ["#000000", "#FFFFFF", "#808080", "#C0C0C0", "#FF0000",
                   "#800000", "#FF4500", "#FF8C00", "#FFD700", "#FFFF00",
                   "#00FF00", "#008000", "#32CD32", "#00FFFF", "#008080",
                   "#0000FF", "#000080", "#1E90FF", "#FF00FF", "#800080",
                   "#DDA0DD", "#FF69B4", "#A52A2A", "#8B4513", "#DEB887",
                   "#D2B48C", "#F5DEB3", "#2F4F4F", "#708090", "#B0C4DE"]
        frame = tk.Frame(win, bg=BG)
        frame.pack(padx=12, pady=12)
        for idx, col in enumerate(presets):
            r, c = divmod(idx, 8)
            b = tk.Button(frame, bg=col, width=3, height=1, relief="flat", bd=0,
                          highlightthickness=1, highlightbackground=BORDER,
                          cursor="hand2",
                          command=lambda cc=col: self._apply_palette(cc, win))
            b.grid(row=r, column=c, padx=2, pady=2)
        self.app._btn(win, "✕ Close", win.destroy, kind="ghost", padx=12, pady=6,
                      font=(FONT, 9)).pack(pady=(0, 10))

    def _apply_palette(self, color, win):
        idx = self.active_slot
        if idx >= self.color_slots:
            idx = 0
        self.slot_hex[idx].set(color)
        try:
            win.destroy()
        except tk.TclError:
            pass
        self._schedule_color()

    def _current_colors(self):
        n = self.color_slots
        out = []
        for i in range(n):
            try:
                rgb = hex_to_rgb(self.slot_hex[i].get())
            except Exception:
                rgb = (96, 165, 250)
            d = (self.slot_dark[i].get() or 0.0) / 100.0
            out.append((int(rgb[0] * (1 - d)), int(rgb[1] * (1 - d)),
                        int(rgb[2] * (1 - d))))
        if not out:
            out = [(96, 165, 250)]
        return out

    def _schedule_color(self):
        if self._color_debounce is not None:
            try:
                self.win.after_cancel(self._color_debounce)
            except tk.TclError:
                pass
        self._color_debounce = self.win.after(80, lambda: self._do_render("full"))

    # ---------------- rendering ----------------
    def _schedule(self, kind, delay):
        if not self.win.winfo_exists():
            return
        if self._pending is not None:
            try:
                self.win.after_cancel(self._pending)
            except tk.TclError:
                pass
        self._pending = self.win.after(delay, lambda: self._do_render(kind))

    def _do_render(self, kind):
        self._pending = None
        if not self.mesh or not self.win.winfo_exists():
            return
        cw, ch = self._csize
        if cw < 20 or ch < 20:
            return
        if kind == "drag":
            scale = 2
            w, h = max(32, cw // scale), max(32, ch // scale)
            ntri = dff_view.DRAG_PREVIEW_TRIS
        else:
            scale = 1
            w, h = cw, ch
            ntri = dff_view.MAX_PREVIEW_TRIS
        png = dff_view.render_png(self.mesh, self.yaw, self.pitch, w, h,
                                  self.zoom, ntri)
        photo = tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
        if scale > 1:
            photo = photo.zoom(scale, scale)
        self.photo = photo
        self.canvas.itemconfigure(self.img_id, image=photo, state="normal")
        self.canvas.coords(self.img_id, cw / 2.0, ch / 2.0)
        self.canvas.itemconfigure(self.placeholder, state="hidden")

    def _on_resize(self, event):
        self._csize = (max(20, event.width), max(20, event.height))
        self.canvas.coords(self.placeholder, event.width / 2.0, event.height / 2.0)
        self.canvas.coords(self.img_id, event.width / 2.0, event.height / 2.0)
        if self.mesh:
            self._schedule("full", 180)

    def _on_drag_start(self, event):
        self._drag = (event.x, event.y)
        self.canvas.configure(cursor="fleur")

    def _on_drag_move(self, event):
        if not self._drag or not self.mesh:
            return
        dx = event.x - self._drag[0]
        dy = event.y - self._drag[1]
        self._drag = (event.x, event.y)
        self.yaw += dx * 0.011
        self.pitch = max(-1.45, min(1.45, self.pitch + dy * 0.011))
        self._schedule("drag", 5)

    def _on_drag_end(self, _event):
        self._drag = None
        if self.win.winfo_exists():
            self.canvas.configure(cursor="hand2")
        if self.mesh:
            self._schedule("full", 20)

    def _on_wheel(self, event):
        if not self.mesh:
            return
        step = 1.12 if event.delta > 0 else (1 / 1.12)
        self.zoom = max(0.4, min(3.0, self.zoom * step))
        self._schedule("drag", 10)
        try:
            self.win.after(180, lambda: self._schedule("full", 10)
                          if self.mesh and self.win.winfo_exists() else None)
        except tk.TclError:
            pass

    def _reset_view(self):
        self.yaw = -0.75
        self.pitch = 0.32
        self.zoom = 1.0
        if self.mesh:
            self._schedule("full", 10)


# ---------------------------------------------------------------------------
# Main app
# ---------------------------------------------------------------------------
class BuilderApp:
    def __init__(self, root, settings=None):
        self.root = root
        self.settings = settings or Settings()
        apply_accent(self.settings.get("accent"))
        self.txd_path = ""
        self.dff_path = ""
        self.selected_target = None  # (model_id, name)
        self.filtered = []
        self.mesh = None
        self.preview_error = False
        self._drag = None
        self._preview = None
        self._settings_open = False
        self._settings_anim_target = 0
        self._settings_on_done = None
        self._settings_overlay = None
        self._settings_done_var = None

        root.title(APP_TITLE)
        root.configure(bg=BG)
        try:
            root.iconbitmap(resource_path("icon.ico"))
        except tk.TclError:
            pass
        root.geometry("1200x820")
        root.minsize(1080, 760)

        self._make_style()
        self._build_ui()
        self._on_type_change()
        self._update_author_label()
        if self.settings.get("check_updates_on_start"):
            self.root.after(3000, lambda: self._check_for_updates(silent=True))

    def _tooltip(self, widget, text):
        tip = {"win": None}

        def show(_e):
            if tip["win"] is not None:
                return
            x = widget.winfo_rootx() + 10
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            t = tk.Toplevel(widget)
            t.wm_overrideredirect(True)
            t.wm_geometry(f"+{x}+{y}")
            lbl = tk.Label(t, text=text, bg="#1f2937", fg=TEXT, font=(FONT, 9),
                           padx=6, pady=3, relief="flat", bd=0)
            lbl.pack()
            tip["win"] = t

        def hide(_e):
            t = tip["win"]
            if t is not None:
                try:
                    t.destroy()
                except tk.TclError:
                    pass
                tip["win"] = None

        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)

    def _icon(self, name, size=18):
        return load_icon(name, size)

    # ---------------- style (ttk widgets only) ----------------
    def _make_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground=FIELD, background=PANEL,
                        foreground=TEXT, arrowcolor=ACCENT, bordercolor=BORDER,
                        lightcolor=BORDER, darkcolor=BORDER, padding=6)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)],
                  foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", FIELD)],
                  selectforeground=[("readonly", TEXT)])
        style.configure("Vertical.TScrollbar", background=BORDER,
                        troughcolor=FIELD, bordercolor=FIELD,
                        arrowcolor=DIM, lightcolor=BORDER, darkcolor=BORDER)
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#1d4ed8")
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 10))

    # ---------------- buttons ----------------
    def _btn(self, parent, text, command, kind="ghost", **kw):
        if kind == "primary":
            bg, fg, hover = ACCENT, "#04121d", ACCENT_HOVER
        elif kind == "success":
            bg, fg, hover = "#16a34a", "#ffffff", GREEN_HOVER
        elif kind == "outline":
            bg, fg, hover = "#132030", ACCENT, "#1c3049"
        else:
            bg, fg, hover = "#182331", TEXT, "#22303f"
        opts = dict(text=text, command=command, bg=bg, fg=fg,
                    activebackground=hover, activeforeground=fg,
                    relief="flat", bd=0, highlightthickness=1,
                    highlightbackground=BORDER, highlightcolor=ACCENT,
                    cursor="hand2", font=(FONT_BOLD, 10), padx=16, pady=8)
        opts.update(kw)
        btn = tk.Button(parent, **opts)

        def enter(_e):
            if str(btn["state"]) != "disabled":
                btn.configure(bg=hover)

        def leave(_e):
            if str(btn["state"]) != "disabled":
                btn.configure(bg=bg)

        btn.bind("<Enter>", enter)
        btn.bind("<Leave>", leave)
        return btn

    def _card(self, parent, title, hint=None):
        outer = tk.Frame(parent, bg=BORDER)
        inner = tk.Frame(outer, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        accent = tk.Frame(inner, bg=ACCENT, height=2)
        accent.pack(fill="x")
        head = tk.Frame(inner, bg=PANEL)
        head.pack(fill="x", padx=18, pady=(12, 8))
        tk.Label(head, text=title, bg=PANEL, fg=TEXT,
                 font=(FONT_BOLD, 10)).pack(side="left")
        if hint:
            tk.Label(head, text=hint, bg=PANEL, fg=DIM,
                     font=(FONT, 9)).pack(side="right")
        body = tk.Frame(inner, bg=PANEL)
        body.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        return outer, body

    # ---------------- layout ----------------
    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        # ---- Header ----
        head = tk.Frame(self.root, bg=BG)
        head.grid(row=0, column=0, sticky="ew", padx=28, pady=(20, 16))

        logo = tk.Canvas(head, width=46, height=46, bg=BG, highlightthickness=0)
        logo.pack(side="left")
        round_rect(logo, 1, 1, 45, 45, 12, fill=ACCENT, outline="")
        logo.create_text(23, 23, text="M", fill="#04121d", font=(FONT_BOLD, 19))

        titles = tk.Frame(head, bg=BG)
        titles.pack(side="left", padx=(14, 0))
        tk.Label(titles, text="Model Mod Builder", bg=BG, fg=TEXT,
                 font=(FONT_BOLD, 20)).pack(anchor="w")
        tk.Label(titles, text="Turn a TXD and DFF into a ready MTA resource",
                 bg=BG, fg=DIM, font=(FONT, 11)).pack(anchor="w")

        tk.Label(head, text="v" + APP_VERSION, bg=BG, fg=DIM,
                 font=(FONT, 10)).pack(side="right", padx=(0, 12), pady=(6, 0))
        settings_btn = self._btn(head, "", self._open_settings, kind="ghost",
                  padx=10, pady=6, image=self._icon("settings"))
        settings_btn.pack(side="right")
        self._tooltip(settings_btn, "Settings")

        # ---- Body ----
        body = tk.Frame(self.root, bg=BG)
        body.grid(row=1, column=0, sticky="nsew", padx=28)
        body.columnconfigure(0, weight=11, minsize=560)
        body.columnconfigure(1, weight=8, minsize=380)
        body.rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 20))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        # --- Panel 1: files ---
        c1, b1 = self._card(left, "MODEL FILES", "TXD texture + DFF model")
        c1.grid(row=0, column=0, sticky="ew", pady=(0, 16))

        self.txd_var = tk.StringVar()
        self.dff_var = tk.StringVar()
        self.txd_name_var = tk.StringVar(value="No TXD file chosen")
        self.txd_size_var = tk.StringVar(value="Click Browse to pick the texture file")
        self.dff_name_var = tk.StringVar(value="No DFF file chosen")
        self.dff_size_var = tk.StringVar(value="Click Browse to pick the model file")
        self._file_row(b1, "TXD", self.txd_name_var, self.txd_size_var,
                       self._browse_txd)
        self._file_row(b1, "DFF", self.dff_name_var, self.dff_size_var,
                       self._browse_dff)

        # --- Panel 2: target model ---
        c2, b2 = self._card(left, "MODEL TO REPLACE", "the game model this mod will replace")
        c2.grid(row=1, column=0, sticky="nsew", pady=(0, 16))

        type_row = tk.Frame(b2, bg=PANEL)
        type_row.pack(fill="x", pady=(0, 8))
        tk.Label(type_row, text="Type", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left")
        self.type_var = tk.StringVar(value=md.CATEGORY_VEHICLES)
        self.type_box = ttk.Combobox(type_row, textvariable=self.type_var,
                                     state="readonly", values=md.CATEGORIES,
                                     width=26, font=(FONT, 10))
        self.type_box.pack(side="left", padx=(10, 20))
        self.type_box.bind("<<ComboboxSelected>>", lambda _e: self._on_type_change())

        tk.Label(type_row, text="Search", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left")
        self.search_var = tk.StringVar()
        self.search_entry = flat_entry(type_row, self.search_var, width=28)
        self.search_entry.pack(side="left", padx=(10, 8), fill="x", expand=True)
        self.search_var.trace_add("write", lambda *_: self._refresh_model_list())

        # Custom ID row (only for Custom ID type)
        self.custom_frame = tk.Frame(b2, bg=PANEL)
        tk.Label(self.custom_frame, text="Model ID", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left")
        self.custom_id_var = tk.StringVar()
        self.custom_id_entry = flat_entry(self.custom_frame, self.custom_id_var, width=10)
        self.custom_id_entry.pack(side="left", padx=(10, 10))
        self.custom_id_var.trace_add("write", lambda *_: self._on_custom_id())
        tk.Label(self.custom_frame, text="Any model ID (0 - %d)" % md.CUSTOM_ID_MAX,
                 bg=PANEL, fg="#5f7184", font=(FONT, 9)).pack(side="left")

        list_wrap = tk.Frame(b2, bg=BORDER)
        list_wrap.pack(fill="both", expand=True)
        self.model_list = tk.Listbox(
            list_wrap, bg=FIELD, fg=TEXT, selectbackground=ACCENT,
            selectforeground="#ffffff", activestyle="none",
            highlightthickness=0, bd=0, font=(FONT, 10),
            exportselection=False, height=7,
        )
        self.model_list.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.model_list.yview)
        sb.pack(side="right", fill="y")
        self.model_list.configure(yscrollcommand=sb.set)
        self.model_list.bind("<<ListboxSelect>>", self._on_model_pick)
        self.model_list.bind("<Double-Button-1>", self._on_model_pick)

        self.picked_label = tk.Label(b2, text="No model selected yet",
                                     bg=PANEL, fg=DIM, font=(FONT, 9), anchor="w")
        self.picked_label.pack(fill="x", pady=(8, 0))

        # --- Panel 3: details ---
        c3, b3 = self._card(left, "MOD DETAILS", "saved into meta.xml")
        c3.grid(row=2, column=0, sticky="ew")

        tk.Label(b3, text="Real model name (required)", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_var.trace_add("write", lambda *_: self._update_summary())
        self.name_entry = flat_entry(b3, self.name_var, font=(FONT, 11))
        self.name_entry.pack(fill="x", pady=(4, 6))
        self.author_label = tk.Label(b3, text="Author: not set", bg=PANEL,
                                     fg=DIM, font=(FONT, 9), anchor="w")
        self.author_label.pack(fill="x")
        self.summary_label = tk.Label(b3, text="No target model selected.",
                                      bg=PANEL, fg="#5f7184", font=(FONT, 9),
                                      anchor="w", justify="left")
        self.summary_label.pack(fill="x", pady=(6, 0))

        # --- Right: preview ---
        c4, b4 = self._card(body, "3D PREVIEW", "opens only when you click")
        c4.grid(row=0, column=1, sticky="nsew")

        pv_wrap = tk.Frame(b4, bg=BORDER)
        pv_wrap.pack(fill="both", expand=True)
        self.preview_canvas = tk.Canvas(pv_wrap, bg=FIELD, highlightthickness=0,
                                        bd=0, height=280)
        self.preview_canvas.pack(fill="both", expand=True, padx=1, pady=1)
        self.preview_canvas.bind("<Configure>", lambda _e: self._draw_placeholder())

        self.preview_btn = self._btn(b4, "VIEW 3D PREVIEW", self._open_preview,
                                     kind="primary", font=(FONT_BOLD, 11),
                                     pady=11, image=self._icon("preview"),
                                     compound="left")
        self.preview_btn.pack(fill="x", pady=(12, 8))

        self.preview_info_var = tk.StringVar(
            value="Pick a DFF file, then click View 3D Preview to check the model before you save.")
        tk.Label(b4, textvariable=self.preview_info_var, bg=PANEL, fg=DIM,
                 font=(FONT, 9), justify="left", anchor="w",
                 wraplength=330).pack(fill="x")

        # ---- Footer ----
        foot = tk.Frame(self.root, bg=BG)
        foot.grid(row=2, column=0, sticky="ew", padx=28, pady=(16, 20))
        foot.columnconfigure(0, weight=1)

        self.save_btn = self._btn(foot, "SAVE RESOURCE", self._on_save,
                                  kind="success", font=(FONT_BOLD, 11),
                                  padx=24, pady=11, image=self._icon("save"),
                                  compound="left")
        self.save_btn.grid(row=0, column=1, sticky="e", padx=(16, 0))

        self.status_var = tk.StringVar(
            value="Pick the files and the model to replace. Save asks for a resource name, then writes "
                  "meta.xml, client.lua, the .txd and the .dff.")
        self.status_label = tk.Label(foot, textvariable=self.status_var, bg=BG,
                                     fg=DIM, font=(FONT, 9), justify="left",
                                     anchor="w", wraplength=780)
        self.status_label.grid(row=0, column=0, sticky="w")

    def _file_row(self, panel, badge, name_var, size_var, command):
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x", pady=6)
        badge_lbl = tk.Label(row, text=badge, bg=ACCENT, fg="#04121d",
                             font=(FONT_BOLD, 9), width=5, pady=8)
        badge_lbl.pack(side="left")
        txt = tk.Frame(row, bg=PANEL)
        txt.pack(side="left", fill="x", expand=True, padx=(14, 10))
        tk.Label(txt, textvariable=name_var, bg=PANEL, fg=TEXT, font=(FONT, 11),
                 anchor="w").pack(fill="x")
        tk.Label(txt, textvariable=size_var, bg=PANEL, fg=DIM, font=(FONT, 9),
                 anchor="w").pack(fill="x")
        self._btn(row, "Browse", command, kind="outline", padx=12, pady=6,
                  font=(FONT, 9), image=self._icon("browse"),
                  compound="left").pack(side="right")

    def _draw_placeholder(self):
        c = self.preview_canvas
        c.delete("all")
        w = max(c.winfo_width(), 1)
        h = max(c.winfo_height(), 1)
        if self.dff_path:
            title = os.path.basename(self.dff_path)
            sub = "Click \"View 3D Preview\" to load the model."
        else:
            title = "No model to preview"
            sub = "Choose a DFF file, then open the preview."
        if w < 30 or h < 30:
            w, h = 340, 260
        c.create_text(w / 2, h / 2 - 12, text=title, fill=DIM,
                      font=(FONT_BOLD, 12), width=max(120, w - 60), justify="center")
        c.create_text(w / 2, h / 2 + 16, text=sub, fill="#5f7184",
                      font=(FONT, 10), width=max(120, w - 60), justify="center")

    # ---------------- model picker ----------------
    def _on_type_change(self):
        cat = self.type_var.get()
        self.selected_target = None
        if cat == md.CATEGORY_CUSTOM:
            self.custom_frame.pack(fill="x", pady=(0, 8), after=self.type_box.master)
            self.search_entry.configure(state="disabled")
            self.model_list.configure(state="disabled")
            self._on_custom_id()
        else:
            self.custom_frame.pack_forget()
            self.search_entry.configure(state="normal")
            self.model_list.configure(state="normal")
            self._refresh_model_list()
        self._update_summary()

    def _refresh_model_list(self):
        cat = self.type_var.get()
        items = md.CATEGORY_LISTS.get(cat, [])
        text = (self.search_var.get() or "").strip().lower()
        if text:
            self.filtered = [
                (vid, name) for vid, name in items
                if text in name.lower() or text in str(vid)
            ]
        else:
            self.filtered = list(items)
        self.model_list.delete(0, "end")
        for vid, name in self.filtered:
            self.model_list.insert("end", f"{name}  ({vid})")

    def _on_model_pick(self, _event=None):
        sel = self.model_list.curselection()
        if not sel:
            return
        vid, name = self.filtered[sel[0]]
        self.selected_target = (vid, name)
        self.picked_label.configure(text=f"Selected: {name}  ·  ID {vid}", fg=GREEN)
        self._update_summary()

    def _on_custom_id(self):
        txt = self.custom_id_var.get().strip()
        if txt.isdigit():
            vid = int(txt)
            if md.CUSTOM_ID_MIN <= vid <= md.CUSTOM_ID_MAX:
                self.selected_target = (vid, "Custom model")
                self.picked_label.configure(text=f"Selected: custom model  ·  ID {vid}",
                                            fg=GREEN)
                self._update_summary()
                return
        self.selected_target = None
        self.picked_label.configure(text="Enter a valid model ID (0 - %d)" % md.CUSTOM_ID_MAX,
                                    fg=RED)
        self._update_summary()

    def _update_summary(self):
        if not self.selected_target:
            self.summary_label.configure(text="No target model selected.", fg="#5f7184")
            return
        vid, name = self.selected_target
        mod_name = self.name_var.get().strip() or "(write the real model name)"
        self.summary_label.configure(
            text=f"Will replace: {name} (ID {vid})  →  {mod_name}", fg=ACCENT
        )

    def _update_author_label(self):
        author = self.settings.get("author")
        if author:
            self.author_label.configure(text=f"Author: {author}    (change it in Settings)",
                                        fg=DIM)
        else:
            self.author_label.configure(
                text="Author: not set — open Settings and write it once.", fg=RED)

    # ---------------- files / preview ----------------
    def _browse_txd(self):
        path = filedialog.askopenfilename(
            title="Choose the TXD file",
            initialdir=self._start_dir(),
            filetypes=[("TXD files", "*.txd"), ("All files", "*.*")],
        )
        if path:
            self._set_txd(path)

    def _browse_dff(self):
        path = filedialog.askopenfilename(
            title="Choose the DFF file",
            initialdir=self._start_dir(),
            filetypes=[("DFF files", "*.dff"), ("All files", "*.*")],
        )
        if path:
            self._set_dff(path)

    def _start_dir(self):
        if self.txd_path and os.path.isfile(self.txd_path):
            return os.path.dirname(self.txd_path)
        out = self.settings.get("output_dir")
        if out and os.path.isdir(out):
            return out
        return os.path.expanduser("~/Desktop")

    def _set_txd(self, path):
        self.txd_path = path
        self.txd_var.set(path)
        self.txd_name_var.set(os.path.basename(path))
        self.txd_size_var.set(f"{os.path.getsize(path):,} bytes")
        self._set_status(f"TXD file ready: {os.path.basename(path)}")

    def _set_dff(self, path):
        self.dff_path = path
        self.dff_var.set(path)
        self.dff_name_var.set(os.path.basename(path))
        self.dff_size_var.set(f"{os.path.getsize(path):,} bytes")
        self.mesh = None
        self.preview_error = False
        self._preview = None
        self.preview_info_var.set(
            "DFF file ready. Click View 3D Preview to check the model before you save.")
        self._draw_placeholder()
        self._set_status(f"DFF file ready: {os.path.basename(path)}. "
                         "Click View 3D Preview to check the model.")

    def _set_preview_info(self, text):
        self.preview_info_var.set(text)
        if not text.startswith("Preview not available"):
            self._set_status("Preview loaded. Check the model, then save the resource.")

    def _open_preview(self):
        if not self.dff_path or not os.path.isfile(self.dff_path):
            messagebox.showinfo(APP_TITLE, "Choose a DFF file first.", parent=self.root)
            return
        if self._preview is not None:
            try:
                if self._preview.win.winfo_exists():
                    self._preview.win.destroy()
            except tk.TclError:
                pass
        self._set_status("Reading the model for the preview...")
        self.root.update_idletasks()
        is_vehicle = (self.type_var.get() == md.CATEGORY_VEHICLES)
        self._preview = PreviewWindow(self, self.dff_path, vehicle_mode=is_vehicle)
        self._set_status(f"Preview open: {os.path.basename(self.dff_path)}")

    def _set_status(self, text, color=None):
        self.status_var.set(text)
        try:
            self.status_label.configure(fg=color or DIM)
        except tk.TclError:
            pass

    # ---------------- settings (in-app view) ----------------
    def _build_settings_view(self):
        if self._settings_overlay is not None:
            return
        ov = tk.Frame(self.root, bg=BG)
        self._settings_overlay = ov

        # Header
        head = tk.Frame(ov, bg=BG)
        head.pack(fill="x", padx=28, pady=(20, 10))
        back_btn = self._btn(head, "", self._close_settings, kind="ghost",
                             padx=10, pady=6, image=self._icon("back"))
        back_btn.pack(side="left")
        self._tooltip(back_btn, "Back")
        tk.Label(head, text="Settings", bg=BG, fg=TEXT,
                 font=(FONT_BOLD, 20)).pack(side="left", padx=(12, 0))
        tk.Label(head, text="Saved once. Used for every mod you build.",
                 bg=BG, fg=DIM, font=(FONT, 10)).pack(side="left", padx=(14, 0),
                                                       pady=(6, 0))

        # Scrollable body
        wrap = tk.Frame(ov, bg=BG)
        wrap.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, bd=0)
        canvas.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        sb.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=sb.set)
        body = tk.Frame(canvas, bg=BG)
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")

        def _on_canvas_configure(e):
            canvas.itemconfigure(win_id, width=e.width)

        canvas.bind("<Configure>", _on_canvas_configure)
        body.bind("<Configure>", lambda _e: canvas.configure(
            scrollregion=canvas.bbox("all")))

        # variables
        self.s_author = tk.StringVar(value=self.settings.get("author"))
        self.s_output = tk.StringVar(value=self.settings.get("output_dir"))
        self.s_open = tk.BooleanVar(value=bool(self.settings.get("open_after_save")))
        self.s_repo = tk.StringVar(value=self.settings.get("update_repo"))
        self.s_auto = tk.BooleanVar(value=bool(self.settings.get("check_updates_on_start")))

        # ---- General section ----
        self._settings_section(body, "GENERAL")
        card, b = self._card(body, "AUTHOR & OUTPUT", "saved once")
        card.pack(fill="x", pady=(0, 16))

        tk.Label(b, text="Author name", bg=PANEL, fg=TEXT,
                 font=(FONT, 10)).pack(anchor="w")
        e1 = flat_entry(b, self.s_author, width=40)
        e1.pack(fill="x", pady=(4, 10))

        tk.Label(b, text="Output folder", bg=PANEL, fg=TEXT,
                 font=(FONT, 10)).pack(anchor="w")
        row = tk.Frame(b, bg=PANEL)
        row.pack(fill="x", pady=(4, 8))
        e2 = flat_entry(row, self.s_output, width=34)
        e2.pack(side="left", fill="x", expand=True)
        self._btn(row, "Browse", lambda: self._pick_output_dir(self.s_output),
                  kind="outline", padx=10, pady=5, font=(FONT, 9),
                  image=self._icon("browse"), compound="left").pack(
            side="right", padx=(8, 0))

        tk.Checkbutton(b, text="Ask to open the folder after save",
                       variable=self.s_open, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD, activebackground=PANEL,
                       activeforeground=TEXT, highlightthickness=0, bd=0,
                       font=(FONT, 10), cursor="hand2").pack(anchor="w", pady=(4, 0))

        # ---- Updates section ----
        self._settings_section(body, "UPDATES")
        card2, b2 = self._card(body, "GITHUB UPDATES", "optional")
        card2.pack(fill="x", pady=(0, 16))
        tk.Label(b2, text="GitHub repo (owner/name)", bg=PANEL, fg=TEXT,
                 font=(FONT, 10)).pack(anchor="w")
        e3 = flat_entry(b2, self.s_repo, width=40)
        e3.pack(fill="x", pady=(4, 8))
        tk.Checkbutton(b2, text="Check for updates when the app starts",
                       variable=self.s_auto, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD, activebackground=PANEL,
                       activeforeground=TEXT, highlightthickness=0, bd=0,
                       font=(FONT, 10), cursor="hand2").pack(anchor="w", pady=(0, 10))
        upd = tk.Frame(b2, bg=PANEL)
        upd.pack(fill="x")
        self._btn(upd, "Check for updates", self._check_for_updates,
                  kind="outline", padx=12, pady=6, font=(FONT, 9),
                  image=self._icon("download"), compound="left").pack(side="left")
        self._btn(upd, "Update patches", self._open_update_patches,
                  kind="outline", padx=12, pady=6, font=(FONT, 9),
                  image=self._icon("patches"), compound="left").pack(
            side="left", padx=(8, 0))

        # ---- Appearance section ----
        self._settings_section(body, "APPEARANCE")
        card3, b3 = self._card(body, "APP COLOR", "choose a preset")
        card3.pack(fill="x", pady=(0, 16))
        tk.Label(b3, text="Pick the accent color for the whole UI.",
                 bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w", pady=(0, 8))
        grid = tk.Frame(b3, bg=PANEL)
        grid.pack(fill="x")
        current = self.settings.get("accent") or ACCENT
        for idx, (name, hexc) in enumerate(ACCENT_PRESETS):
            r, c = divmod(idx, 5)
            btn = tk.Button(grid, text="", bg=hexc, width=4, height=2,
                            relief="flat", bd=0, cursor="hand2",
                            highlightthickness=2,
                            highlightbackground=("#ffffff" if hexc.lower() == str(current).lower() else BORDER),
                            highlightcolor=hexc,
                            command=lambda h=hexc: self._apply_accent_preset(h))
            btn.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")
            grid.columnconfigure(c, weight=1)
            self._tooltip(btn, name)

        # ---- Update patches viewer ----
        self._settings_section(body, "UPDATE PATCHES")
        card4, b4 = self._card(body, "CHANGELOG", "current and past")
        card4.pack(fill="x", pady=(0, 16))
        txt_wrap = tk.Frame(b4, bg=BORDER)
        txt_wrap.pack(fill="both", expand=True)
        txt = tk.Text(txt_wrap, bg=FIELD, fg=TEXT, font=(FONT, 10),
                      relief="flat", bd=0, highlightthickness=0,
                      wrap="word", padx=10, pady=10, height=10)
        txt.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        sb2 = ttk.Scrollbar(txt_wrap, orient="vertical", command=txt.yview)
        sb2.pack(side="right", fill="y")
        txt.configure(yscrollcommand=sb2.set)
        for ver, label, notes in CHANGELOG:
            tag = "current" if ver == APP_VERSION else "past"
            txt.insert("end", f"v{ver}  —  {label}\n", ("h",))
            txt.insert("end", notes + "\n\n")
        txt.configure(state="disabled")
        try:
            txt.tag_configure("h", foreground=ACCENT, font=(FONT_BOLD, 11))
        except tk.TclError:
            pass

        # Footer buttons
        foot = tk.Frame(ov, bg=BG)
        foot.pack(fill="x", padx=28, pady=(0, 20))
        self._btn(foot, "Save", self._save_settings, kind="success",
                  padx=20, pady=8, image=self._icon("save"),
                  compound="left").pack(side="right")
        self._btn(foot, "Cancel", self._close_settings, kind="ghost",
                  padx=14, pady=8, image=self._icon("close"),
                  compound="left").pack(side="right", padx=(0, 8))

    def _settings_section(self, parent, title):
        tk.Label(parent, text=title, bg=BG, fg=ACCENT,
                 font=(FONT_BOLD, 9)).pack(anchor="w", pady=(12, 6))

    def _pick_output_dir(self, var):
        d = filedialog.askdirectory(parent=self.root,
                                    title="Choose the output folder",
                                    initialdir=var.get() or os.path.expanduser("~/Desktop"))
        if d:
            var.set(d)

    def _apply_accent_preset(self, color):
        self.settings.set("accent", color)
        self.settings.save()
        apply_accent(color)
        # rebuild UI to apply new accent everywhere
        self._rebuild_ui()

    def _save_settings(self):
        self.settings.set("author", self.s_author.get().strip())
        self.settings.set("output_dir", self.s_output.get().strip())
        self.settings.set("open_after_save", bool(self.s_open.get()))
        self.settings.set("update_repo", self.s_repo.get().strip())
        self.settings.set("check_updates_on_start", bool(self.s_auto.get()))
        self.settings.save()
        self._update_author_label()
        self._close_settings()

    def _open_settings(self, required=False):
        if self._settings_overlay is None:
            self._build_settings_view()
        # populate fields
        try:
            self.s_author.set(self.settings.get("author"))
            self.s_output.set(self.settings.get("output_dir"))
            self.s_open.set(bool(self.settings.get("open_after_save")))
            self.s_repo.set(self.settings.get("update_repo"))
            self.s_auto.set(bool(self.settings.get("check_updates_on_start")))
        except Exception:
            pass
        if required:
            self._settings_done_var = tk.BooleanVar(value=False)
        self._settings_open = True
        w = max(self.root.winfo_width(), 1080)
        self._settings_overlay.place(x=w, y=0, relwidth=1, relheight=1)
        self._settings_overlay.lift()
        self._slide_settings_to(0)
        if required:
            self.root.wait_variable(self._settings_done_var)

    def _close_settings(self):
        if not self._settings_open:
            return
        w = max(self.root.winfo_width(), 1080)
        self._slide_settings_to(w, on_done=self._finish_close_settings)

    def _finish_close_settings(self):
        try:
            self._settings_overlay.place_forget()
        except tk.TclError:
            pass
        self._settings_open = False
        if self._settings_done_var is not None:
            try:
                self._settings_done_var.set(True)
            except tk.TclError:
                pass
            self._settings_done_var = None

    def _slide_settings_to(self, target, on_done=None):
        self._settings_anim_target = target
        self._settings_on_done = on_done
        self._do_slide_settings()

    def _do_slide_settings(self):
        if self._settings_overlay is None or not self._settings_overlay.winfo_exists():
            return
        x = self._settings_overlay.winfo_x()
        target = self._settings_anim_target
        if x == target:
            if self._settings_on_done:
                cb = self._settings_on_done
                self._settings_on_done = None
                cb()
            return
        if x < target:
            step = min(80, target - x)
        else:
            step = max(-80, target - x)
        nx = x + step
        self._settings_overlay.place(x=nx, y=0, relwidth=1, relheight=1)
        self.root.after(16, self._do_slide_settings)

    def _rebuild_ui(self):
        # preserve state
        state = {
            "txd_path": self.txd_path,
            "dff_path": self.dff_path,
            "type": self.type_var.get() if hasattr(self, "type_var") else md.CATEGORY_VEHICLES,
            "search": self.search_var.get() if hasattr(self, "search_var") else "",
            "custom_id": self.custom_id_var.get() if hasattr(self, "custom_id_var") else "",
            "name": self.name_var.get() if hasattr(self, "name_var") else "",
            "selected_target": self.selected_target,
        }
        if self._preview is not None:
            try:
                if self._preview.win.winfo_exists():
                    self._preview.win.destroy()
            except tk.TclError:
                pass
            self._preview = None
        for w in self.root.winfo_children():
            w.destroy()
        self.__init__(self.root, self.settings)
        if state["txd_path"] and os.path.isfile(state["txd_path"]):
            self._set_txd(state["txd_path"])
        if state["dff_path"] and os.path.isfile(state["dff_path"]):
            self._set_dff(state["dff_path"])
        try:
            self.type_var.set(state["type"])
            self._on_type_change()
        except Exception:
            pass
        try:
            self.search_var.set(state["search"])
            self.custom_id_var.set(state["custom_id"])
            self.name_var.set(state["name"])
        except Exception:
            pass
        self.selected_target = state["selected_target"]
        if self.selected_target:
            try:
                vid, name = self.selected_target
                self.picked_label.configure(
                    text=f"Selected: {name}  ·  ID {vid}", fg=GREEN)
            except Exception:
                pass
        self._update_summary()
        self._update_author_label()

    # ---------------- update patches / changelog ----------------
    def _open_update_patches(self):
        win = tk.Toplevel(self.root)
        win.title("📋 Update patches")
        win.configure(bg=BG)
        win.geometry("560x520")
        win.minsize(420, 360)
        win.transient(self.root)
        win.grab_set()

        outer = tk.Frame(win, bg=BORDER)
        outer.pack(padx=16, pady=16, fill="both", expand=True)
        panel = tk.Frame(outer, bg=PANEL)
        panel.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Frame(panel, bg=ACCENT, height=2).pack(fill="x")

        tk.Label(panel, text="📋  Update patches", bg=PANEL, fg=TEXT,
                 font=(FONT_BOLD, 14)).pack(anchor="w", padx=18, pady=(14, 2))
        tk.Label(panel, text="Current version: v" + APP_VERSION, bg=PANEL, fg=ACCENT,
                 font=(FONT, 10)).pack(anchor="w", padx=18, pady=(0, 10))

        wrap = tk.Frame(panel, bg=BORDER)
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        txt = tk.Text(wrap, bg=FIELD, fg=TEXT, font=(FONT, 10),
                      relief="flat", bd=0, highlightthickness=0,
                      wrap="word", padx=10, pady=10)
        txt.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=txt.yview)
        sb.pack(side="right", fill="y")
        txt.configure(yscrollcommand=sb.set)
        txt.configure(state="normal")
        for ver, label, notes in CHANGELOG:
            tag = "current" if ver == APP_VERSION else "past"
            txt.insert("end", f"v{ver}  —  {label}\n", ("h",))
            txt.insert("end", notes + "\n\n")
        txt.insert("end", "", ())
        txt.configure(state="disabled")
        try:
            txt.tag_configure("h", foreground=ACCENT, font=(FONT_BOLD, 11))
        except tk.TclError:
            pass

        self._btn(panel, "✕ Close", win.destroy, kind="ghost", padx=14, pady=6,
                  font=(FONT, 9)).pack(pady=(0, 12))

        win.update_idletasks()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(0, px)}+{max(0, py)}")

    # ---------------- updates ----------------
    def _check_for_updates(self, silent=False):
        repo = (self.settings.get("update_repo") or "").strip()
        if not repo:
            if not silent:
                messagebox.showinfo(
                    APP_TITLE,
                    "No update source is set.\n\n"
                    "Open Settings and enter your GitHub repo (owner/name).\n"
                    "Then create a GitHub Release with a tag like v1.0.1 and attach the new installer .exe.\n\n"
                    "You can also share the installer file by hand; GitHub is not required.",
                    parent=self.root,
                )
            return
        self._set_status("Checking for updates...")
        self.root.update_idletasks()

        def worker():
            result = {"data": None, "error": None}
            try:
                url = "https://api.github.com/repos/%s/releases/latest" % repo
                req = urllib.request.Request(url, headers={"User-Agent": "ModelModBuilder"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    result["data"] = json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                result["error"] = str(exc)
            self.root.after(0, lambda: self._handle_update_result(result, silent))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_update_result(self, result, silent):
        if result.get("error"):
            self._set_status("Update check failed.", RED)
            if not silent:
                messagebox.showerror(APP_TITLE, "Could not check for updates:\n" + result["error"],
                                     parent=self.root)
            return
        data = result.get("data") or {}
        tag = data.get("tag_name") or data.get("name") or ""
        latest = parse_version(tag)
        current = parse_version(APP_VERSION)
        if latest <= current:
            self._set_status("You are up to date.")
            if not silent:
                messagebox.showinfo(APP_TITLE,
                                    "You are up to date.\nCurrent version: " + APP_VERSION,
                                    parent=self.root)
            return
        # Find an installer asset.
        asset_url = None
        asset_name = None
        for asset in data.get("assets", []) or []:
            name = asset.get("name", "")
            if name.lower().endswith(".exe"):
                if "setup" in name.lower() or asset_url is None:
                    asset_url = asset.get("browser_download_url")
                    asset_name = name
                    if "setup" in name.lower():
                        break
        release_url = data.get("html_url") or "https://github.com/%s/releases" % self.settings.get("update_repo")
        notes = (data.get("body") or "").strip()
        if len(notes) > 600:
            notes = notes[:600] + "..."

        win = tk.Toplevel(self.root)
        win.title("Update available")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        outer = tk.Frame(win, bg=BORDER)
        outer.pack(padx=16, pady=16, fill="both", expand=True)
        panel = tk.Frame(outer, bg=PANEL)
        panel.pack(fill="both", expand=True, padx=1, pady=1)

        tk.Label(panel, text="A new version is available", bg=PANEL, fg=TEXT,
                 font=(FONT_BOLD, 14)).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(panel, text="Version %s  →  %s" % (APP_VERSION, tag.lstrip("vV")),
                 bg=PANEL, fg=ACCENT, font=(FONT, 10)).pack(anchor="w", padx=18, pady=(0, 10))
        if notes:
            tk.Label(panel, text=notes, bg=PANEL, fg=DIM, font=(FONT, 9),
                     justify="left", wraplength=420).pack(anchor="w", padx=18, pady=(0, 12))

        def download():
            win.destroy()
            if asset_url:
                self._download_and_install(asset_url, asset_name or "ModelModBuilder-Setup.exe")
            else:
                try:
                    os.startfile(release_url)
                except Exception:
                    pass

        def open_page():
            win.destroy()
            try:
                os.startfile(release_url)
            except Exception:
                pass

        btns = tk.Frame(panel, bg=PANEL)
        btns.pack(fill="x", padx=18, pady=(4, 16))
        self._btn(btns, "Later", win.destroy, kind="ghost", padx=14, pady=6).pack(side="left")
        self._btn(btns, "Open release page", open_page, kind="outline", padx=14, pady=6).pack(side="right", padx=(8, 0))
        if asset_url:
            self._btn(btns, "Download and install", download, kind="success", padx=14, pady=6).pack(side="right")

        win.update_idletasks()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry("+%d+%d" % (max(0, px), max(0, py)))

    def _download_and_install(self, url, filename):
        import tempfile
        target = os.path.join(tempfile.gettempdir(), filename)
        progress = tk.Toplevel(self.root)
        progress.title("Downloading update")
        progress.configure(bg=BG)
        progress.resizable(False, False)
        progress.transient(self.root)
        progress.grab_set()
        tk.Label(progress, text="Downloading " + filename, bg=BG, fg=TEXT,
                 font=(FONT_BOLD, 11)).pack(padx=20, pady=(18, 6))
        pb = ttk.Progressbar(progress, mode="determinate", length=360)
        pb.pack(padx=20, pady=(0, 6))
        status = tk.Label(progress, text="Starting...", bg=BG, fg=DIM, font=(FONT, 9))
        status.pack(padx=20, pady=(0, 18))
        progress.update_idletasks()

        state = {"done": False, "error": None, "path": target}

        def worker():
            try:
                def reporthook(block, block_size, total):
                    if total and total > 0:
                        done = min(block * block_size, total)
                        pct = done * 100.0 / total
                        self.root.after(0, lambda p=pct, d=done, t=total: (
                            pb.configure(value=p),
                            status.configure(text="%d / %d KB" % (d // 1024, t // 1024)),
                        ))
                urllib.request.urlretrieve(url, target, reporthook)
            except Exception as exc:
                state["error"] = str(exc)
            state["done"] = True
            self.root.after(0, finish)

        def finish():
            if state["error"]:
                try:
                    progress.destroy()
                except tk.TclError:
                    pass
                messagebox.showerror(APP_TITLE, "Download failed:\n" + state["error"], parent=self.root)
                return
            try:
                progress.destroy()
            except tk.TclError:
                pass
            try:
                os.startfile(target)
            except Exception as exc:
                messagebox.showerror(APP_TITLE, "Could not start the installer:\n" + str(exc),
                                     parent=self.root)
                return
            # Close this app so the installer can replace files.
            try:
                self.root.destroy()
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    # ---------------- resource name dialog ----------------
    def _ask_resource_name(self, initial):
        result = {"value": None}
        win = tk.Toplevel(self.root)
        win.title("Resource name")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        outer = tk.Frame(win, bg=BORDER)
        outer.pack(padx=16, pady=16, fill="both", expand=True)
        panel = tk.Frame(outer, bg=PANEL)
        panel.pack(fill="both", expand=True, padx=1, pady=1)

        tk.Label(panel, text="Resource name", bg=PANEL, fg=TEXT,
                 font=(FONT_BOLD, 13)).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(panel,
                 text="This is the folder name and the resource name on the server.\n"
                      "Use only letters, numbers, underscore (_) and hyphen (-).",
                 bg=PANEL, fg=DIM, font=(FONT, 9), justify="left").pack(
            anchor="w", padx=18, pady=(0, 10))

        var = tk.StringVar(value=initial)
        e = flat_entry(panel, var, width=38, font=(FONT, 11))
        e.pack(fill="x", padx=18)

        def ok(_e=None):
            result["value"] = var.get()
            win.destroy()

        btns = tk.Frame(panel, bg=PANEL)
        btns.pack(fill="x", padx=18, pady=(14, 16))
        self._btn(btns, "Save", ok, kind="success", padx=20, pady=6).pack(side="right")
        self._btn(btns, "Cancel", win.destroy, kind="ghost", padx=14, pady=6).pack(
            side="right", padx=(0, 8))

        win.bind("<Return>", ok)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(0, px)}+{max(0, py)}")
        e.focus_set()
        e.select_range(0, "end")
        self.root.wait_window(win)
        return result["value"]

    # ---------------- save ----------------
    def _on_save(self):
        author = (self.settings.get("author") or "").strip()
        mod_name = self.name_var.get().strip()

        if not self.txd_path or not os.path.isfile(self.txd_path):
            messagebox.showwarning(APP_TITLE, "Choose a TXD file first.", parent=self.root)
            return
        if not self.dff_path or not os.path.isfile(self.dff_path):
            messagebox.showwarning(APP_TITLE, "Choose a DFF file first.", parent=self.root)
            return
        if not self.selected_target:
            messagebox.showwarning(APP_TITLE, "Pick the model to replace from the list.",
                                   parent=self.root)
            return
        if not mod_name:
            messagebox.showwarning(APP_TITLE, "Write the real model name. It is required.",
                                   parent=self.root)
            self.name_entry.focus_set()
            return

        if not author:
            messagebox.showinfo(APP_TITLE,
                                "Set your author name once in Settings. It is saved for next time.",
                                parent=self.root)
            self._open_settings(required=True)
            author = (self.settings.get("author") or "").strip()
            if not author:
                return

        # Resource name
        default_res = re.sub(r"[^A-Za-z0-9_\-]+", "_", mod_name).strip("_") or "MyModelMod"
        res_name = self._ask_resource_name(default_res)
        if res_name is None:
            return
        res_name = res_name.strip()
        while not is_valid_resource_name(res_name):
            messagebox.showwarning(
                APP_TITLE,
                "Resource name can use only letters, numbers, underscore (_) and hyphen (-). No spaces.",
                parent=self.root,
            )
            res_name = self._ask_resource_name(default_res)
            if res_name is None:
                return
            res_name = res_name.strip()

        # Output folder (saved in Settings, so it is asked only once)
        parent_dir = (self.settings.get("output_dir") or "").strip()
        if not parent_dir or not os.path.isdir(parent_dir):
            parent_dir = filedialog.askdirectory(
                title="Choose the folder where the resource folder will be saved",
                initialdir=os.path.expanduser("~/Desktop"),
                mustexist=True,
            )
            if not parent_dir:
                return
            self.settings.set("output_dir", parent_dir)
            self.settings.save()

        folder = os.path.join(parent_dir, res_name)
        if os.path.isdir(folder):
            if not messagebox.askyesno(
                APP_TITLE,
                f"The folder '{res_name}' already exists in that place.\nOverwrite the files inside it?",
                parent=self.root,
            ):
                return

        model_id, target_name = self.selected_target
        try:
            create_resource(parent_dir, res_name, self.txd_path, self.dff_path,
                            model_id, author, mod_name)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Could not save the resource:\n{exc}",
                                 parent=self.root)
            return

        self._set_status(f"Saved: {folder}", GREEN)
        if self.settings.get("open_after_save"):
            open_now = messagebox.askyesno(
                APP_TITLE,
                "Resource saved.\n\n"
                f"Folder: {folder}\n"
                f"Files: meta.xml, client.lua, {os.path.basename(self.txd_path)}, {os.path.basename(self.dff_path)}\n\n"
                f"Replaces: {target_name} (ID {model_id})\n"
                f"Mod name: {mod_name}\n"
                f"Author: {author}\n\n"
                "Open the folder now?",
                parent=self.root,
            )
            if open_now:
                try:
                    os.startfile(folder)
                except Exception:
                    pass
        else:
            messagebox.showinfo(APP_TITLE, f"Resource saved to:\n{folder}", parent=self.root)


def main():
    root = tk.Tk()
    BuilderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

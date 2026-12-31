"""MTA Model Forge - desktop app.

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
import time
import urllib.request
import zipfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import dff_view
import handling_conv
import models_data as md
import model_thumbs
import pack_builder
import resource_editor
import txd_view

APP_TITLE = "MTA Model Forge"
APP_VERSION = "2.0.0"
SETTINGS_FILE = "settings.json"
SETTINGS_APP_DIR = "MTAModelForge"

# Update patches (changelog) shown in Settings -> Update patches
CHANGELOG = [
    ("2.0.0", "Current version",
     "- New left sidebar with five views: Builder, Pack Builder, Resources, TXD Viewer and Handling.\n"
     "- Builder is now two columns: drop zone with removable file chips, searchable model picker, "
     "auto-match from the file name, warnings and an inline 3D preview with a Textures tab.\n"
     "- Options: Export as .zip, cache=\"false\" (anti-rip), optional .col collision and Newmodels output.\n"
     "- Post-save toast bar with Open Folder and copy buttons for the server start lines.\n"
     "- Pack Builder: batch TXD / DFF pairs into one resource with one Lua table loop.\n"
     "- Resources view: open, edit, swap files and re-save an existing resource folder.\n"
     "- TXD Viewer: texture list with thumbnails, format, size and large-texture warnings.\n"
     "- Handling converter: handling.cfg line to stats and handling.lua.\n"
     "- Generated client.lua checks load results and logs failures to debugscript.\n"
     "- The GitHub update check option is now visible in Settings.\n"
     "- Added requirements.txt."),
    ("1.0.3", "Previous update",
     "- Renamed the app to MTA Model Forge.\n"
     "- New dark custom title bar with minimize, maximize and close buttons.\n"
     "- Settings pop-up slides in smoothly at about 60 fps; the main page stays visible and blurred.\n"
     "- Settings scrolls with the mouse wheel and the changelog scrolls with it.\n"
     "- Back button works; Esc and a click outside the card also close Settings.\n"
     "- The 'made by an AI' note is now at the very bottom of the Settings content.\n"
     "- Rewritten README for search and for other developers and AI."),
    ("1.0.2", "Previous update",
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
    """Settings file: %APPDATA%\\MTAModelForge for the installed .exe,
    next to the script when run from source."""
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        base = os.path.join(appdata, SETTINGS_APP_DIR)
        try:
            os.makedirs(base, exist_ok=True)
        except OSError:
            base = os.path.dirname(os.path.abspath(sys.executable))
        new_path = os.path.join(base, SETTINGS_FILE)
        # Keep settings from the old app name (Model Mod Builder).
        old_path = os.path.join(appdata, "ModelModBuilder", SETTINGS_FILE)
        if not os.path.isfile(new_path) and os.path.isfile(old_path):
            try:
                shutil.copy2(old_path, new_path)
            except OSError:
                pass
        return new_path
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


def render_meta_xml(author, mod_name, txd_name, dff_name, col_name=None, cache=True):
    meta_attr = "" if cache else ' cache="false"'
    lines = [
        f"<meta{meta_attr}>",
        f'    <info author="{xml_escape(author)}" type="misc" name="{xml_escape(mod_name)}" version="1.0.0" />',
        "",
        '    <script src="client.lua" type="client" />',
        "",
        f'    <file src="{xml_escape(txd_name)}" />',
        f'    <file src="{xml_escape(dff_name)}" />',
    ]
    if col_name:
        lines.append(f'    <file src="{xml_escape(col_name)}" />')
    lines.append("</meta>")
    return "\n".join(lines) + "\n"


def render_client_lua(model_id, txd_name, dff_name, col_name=None,
                      newmodels=False, model_type="vehicle"):
    txd = lua_escape(txd_name)
    dff = lua_escape(dff_name)
    lines = [
        "addEventHandler('onClientResourceStart', resourceRoot,",
        "function()",
    ]
    if newmodels:
        lines += [
            f"    local modelID = engineRequestModel('{lua_escape(model_type)}')",
            "    if not modelID then",
            "        outputDebugString('MTA Model Forge: could not request a new model ID', 1)",
            "        return",
            "    end",
        ]
    else:
        lines.append(f"    local modelID = {int(model_id)}")
    lines += [
        "",
        f"    local txd = engineLoadTXD('{txd}')",
        "    if txd then",
        "        engineImportTXD(txd, modelID)",
        "    else",
        f"        outputDebugString('MTA Model Forge: failed to load TXD: {txd}', 1)",
        "    end",
        "",
        f"    local dff = engineLoadDFF('{dff}', modelID)",
        "    if dff then",
        "        engineReplaceModel(dff, modelID)",
        "    else",
        f"        outputDebugString('MTA Model Forge: failed to load DFF: {dff}', 1)",
        "    end",
    ]
    if col_name:
        col = lua_escape(col_name)
        lines += [
            "",
            f"    local col = engineLoadCOL('{col}')",
            "    if col then",
            "        engineReplaceCOL(col, modelID)",
            "    else",
            f"        outputDebugString('MTA Model Forge: failed to load COL: {col}', 1)",
            "    end",
        ]
    lines += ["end", ")"]
    return "\n".join(lines) + "\n"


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


def zip_resource(folder):
    """Zip a resource folder next to it. Returns the zip file path."""
    folder = os.path.normpath(folder)
    zip_path = folder + ".zip"
    base = os.path.basename(folder)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(os.listdir(folder)):
            full = os.path.join(folder, name)
            if os.path.isfile(full):
                zf.write(full, os.path.join(base, name))
    return zip_path


def create_resource(output_parent, resource_name, txd_path, dff_path,
                    model_id, author, mod_name, col_path=None, cache=True,
                    newmodels=False, model_type="vehicle"):
    """Create the resource folder with all files. Returns the folder path."""
    folder = os.path.join(output_parent, resource_name)
    os.makedirs(folder, exist_ok=True)

    txd_name = os.path.basename(txd_path)
    dff_name = os.path.basename(dff_path)
    col_name = os.path.basename(col_path) if col_path else None
    for src, name in ((txd_path, txd_name), (dff_path, dff_name),
                      (col_path, col_name)):
        if not src:
            continue
        dst = os.path.join(folder, name)
        copied = os.path.abspath(src) != os.path.abspath(dst)
        if copied:
            shutil.copy2(src, dst)
        # Repair only the output copy, never the user's source file.
        if copied and dst and dst.lower().endswith(".dff"):
            dff_view.repair_dff(dst)

    with open(os.path.join(folder, "meta.xml"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(render_meta_xml(author, mod_name, txd_name, dff_name,
                                col_name=col_name, cache=cache))

    with open(os.path.join(folder, "client.lua"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(render_client_lua(model_id, txd_name, dff_name,
                                  col_name=col_name, newmodels=newmodels,
                                  model_type=model_type))

    return folder


# ---------------------------------------------------------------------------
# Settings (saved in settings.json next to the app)
# ---------------------------------------------------------------------------
class Settings:
    DEFAULTS = {
        "author": "",
        "output_dir": "",
        "open_after_save": True,
        "update_repo": "homeless-sasquatch69/MTAModelForge",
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
                # Move the old official repo name to the new one.
                if str(self.data.get("update_repo", "")).strip().lower() == \
                        "homeless-sasquatch69/vehiclemodbuilder":
                    self.data["update_repo"] = "homeless-sasquatch69/MTAModelForge"
                    self.save()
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


class InlinePreview:
    """Embedded 3D preview of a DFF model (drag to rotate, wheel to zoom)."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.mesh = None
        self.yaw = -0.75
        self.pitch = 0.32
        self.zoom = 1.0
        self.photo = None
        self._drag = None
        self._pending = None
        self._csize = (380, 260)
        self.img_id = canvas.create_image(0, 0, anchor="center", state="hidden")
        self.placeholder = canvas.create_text(
            0, 0, text="Load a DFF model to preview it here.",
            fill=DIM, font=(FONT, 10), justify="center", width=300)
        canvas.bind("<Configure>", self._on_resize)
        canvas.bind("<ButtonPress-1>", self._on_drag_start)
        canvas.bind("<B1-Motion>", self._on_drag_move)
        canvas.bind("<ButtonRelease-1>", self._on_drag_end)
        canvas.bind("<MouseWheel>", self._on_wheel)

    def set_message(self, text):
        self.mesh = None
        self._cancel_pending()
        try:
            self.canvas.itemconfigure(self.img_id, state="hidden")
            self.canvas.itemconfigure(self.placeholder, text=text, state="normal")
            w = max(self.canvas.winfo_width(), 1)
            h = max(self.canvas.winfo_height(), 1)
            self.canvas.coords(self.placeholder, w / 2.0, h / 2.0)
        except tk.TclError:
            pass

    def load(self, dff_path):
        if not dff_path or not os.path.isfile(dff_path):
            self.set_message("Load a DFF model to preview it here.")
            return None
        try:
            self.canvas.itemconfigure(self.placeholder, text="Reading the model...",
                                      state="normal")
            self.canvas.update_idletasks()
        except tk.TclError:
            pass
        try:
            mesh = dff_view.parse_dff(dff_path)
        except Exception:
            mesh = None
        if not mesh:
            self.set_message("This DFF cannot be previewed.\n"
                             "Its format is not supported (native or compressed).\n"
                             "You can still save the mod.")
            return None
        self.mesh = mesh
        self.yaw = -0.75
        self.pitch = 0.32
        self.zoom = 1.0
        self._schedule("full", 30)
        return mesh

    def _cancel_pending(self):
        if self._pending is not None:
            try:
                self.canvas.after_cancel(self._pending)
            except tk.TclError:
                pass
            self._pending = None

    def _schedule(self, kind, delay):
        self._cancel_pending()
        try:
            self._pending = self.canvas.after(delay, lambda: self._do_render(kind))
        except tk.TclError:
            pass

    def _do_render(self, kind):
        self._pending = None
        if not self.mesh:
            return
        try:
            if not self.canvas.winfo_exists():
                return
            cw, ch = self._csize
            if cw < 20 or ch < 20:
                cw, ch = 360, 240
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
        except tk.TclError:
            pass

    def _on_resize(self, event):
        self._csize = (max(20, event.width), max(20, event.height))
        try:
            self.canvas.coords(self.placeholder, event.width / 2.0, event.height / 2.0)
            self.canvas.coords(self.img_id, event.width / 2.0, event.height / 2.0)
        except tk.TclError:
            pass
        if self.mesh:
            self._schedule("full", 160)

    def _on_drag_start(self, event):
        if not self.mesh:
            return
        self._drag = (event.x, event.y)
        try:
            self.canvas.configure(cursor="fleur")
        except tk.TclError:
            pass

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
        try:
            self.canvas.configure(cursor="hand2")
        except tk.TclError:
            pass
        if self.mesh:
            self._schedule("full", 20)

    def _on_wheel(self, event):
        if not self.mesh:
            return
        step = 1.12 if event.delta > 0 else (1 / 1.12)
        self.zoom = max(0.4, min(3.0, self.zoom * step))
        self._schedule("drag", 10)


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
        self.col_path = ""
        self.selected_target = None  # (model_id, name)
        self.filtered = []
        self.mesh = None
        self.preview_error = False
        self._drag = None
        self._preview = None
        self._settings_open = False
        self._settings_closing = False
        self._settings_on_done = None
        self._settings_overlay = None
        self._settings_card = None
        self._settings_canvas = None
        self._settings_body = None
        self._settings_backdrop = None
        self._settings_backdrop_id = None
        self._settings_back_btn = None
        self._backdrop_frames = []
        self._backdrop_shown_idx = -1
        self._backdrop_cache = None
        self._backdrop_warm_id = None
        self._settings_done_var = None
        # Custom window chrome (title bar, resize grips)
        self._custom_chrome = sys.platform.startswith("win")
        self._maximized = False
        self._restore_geom = None
        self._drag_offset = None
        self._resize_state = None
        self._max_btn = None
        self._hwnd = None

        root.title(APP_TITLE)
        root.configure(bg=BG)
        try:
            root.iconbitmap(resource_path("icon.ico"))
        except tk.TclError:
            pass
        root.minsize(1080, 760)
        if self._custom_chrome:
            try:
                root.overrideredirect(True)
            except tk.TclError:
                self._custom_chrome = False
        self._center_initial_window()

        self._make_style()
        self._build_ui()
        if self._custom_chrome and not getattr(root, "_mta_chrome_ready", False):
            self._apply_taskbar_style()
            root.after(120, self._focus_window)
        self._on_type_change()
        self._update_author_label()
        if self.settings.get("check_updates_on_start"):
            self.root.after(3000, lambda: self._check_for_updates(silent=True))
        if not getattr(root, "_mta_cfg_bound", False):
            try:
                root.bind("<Configure>", self._on_root_configure, add="+")
                root._mta_cfg_bound = True
            except tk.TclError:
                pass
        self._schedule_backdrop_warm(600)

    # ---------------- window chrome (custom title bar) ----------------
    def _work_area(self):
        """Usable screen area (without the taskbar) as (x, y, w, h)."""
        if sys.platform.startswith("win"):
            try:
                import ctypes
                from ctypes import wintypes
                rect = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(
                        0x0030, 0, ctypes.byref(rect), 0):
                    return (rect.left, rect.top,
                            rect.right - rect.left, rect.bottom - rect.top)
            except Exception:
                pass
        return (0, 0, self.root.winfo_screenwidth(),
                self.root.winfo_screenheight())

    def _center_initial_window(self):
        wx, wy, ww, wh = self._work_area()
        w = max(min(1200, ww), min(1080, ww))
        h = max(min(820, wh), min(760, wh))
        x = wx + (ww - w) // 2
        y = wy + (wh - h) // 2
        self.root.geometry(f"{w}x{h}+{max(wx, x)}+{max(wy, y)}")

    def _focus_window(self):
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def _apply_taskbar_style(self):
        """Keep the borderless window in the Windows taskbar and Alt-Tab list."""
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            user32 = ctypes.windll.user32
            self.root.update_idletasks()
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            GWL_EXSTYLE, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = -20, 0x00040000, 0x00000080
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                  (ex & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
            self._hwnd = hwnd
            # Hide and show again so Windows adds the taskbar button.
            user32.ShowWindow(hwnd, 0)
            user32.ShowWindow(hwnd, 5)
            self.root._mta_chrome_ready = True
        except Exception:
            self._hwnd = None

    def _build_title_bar(self):
        bar = tk.Frame(self.root, bg=PANEL, height=40)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        tk.Frame(bar, bg=BORDER, height=1).pack(side="bottom", fill="x")
        inner = tk.Frame(bar, bg=PANEL)
        inner.pack(fill="both", expand=True)

        logo = tk.Canvas(inner, width=22, height=22, bg=PANEL,
                         highlightthickness=0, bd=0)
        logo.pack(side="left", padx=(12, 8), pady=8)
        round_rect(logo, 1, 1, 21, 21, 5, fill=ACCENT, outline="")
        logo.create_text(11, 11, text="M", fill="#04121d",
                         font=(FONT_BOLD, 10))
        title_lbl = tk.Label(inner, text=APP_TITLE, bg=PANEL, fg=TEXT,
                             font=(FONT_BOLD, 9))
        title_lbl.pack(side="left")

        self._title_bar_close = self._title_button(inner, "close", self._on_close)
        self._max_btn = self._title_button(inner, "max", self._toggle_maximize)
        self._title_bar_min = self._title_button(inner, "min", self._minimize)
        self._title_bar_close.pack(side="right", fill="y")
        self._max_btn.pack(side="right", fill="y")
        self._title_bar_min.pack(side="right", fill="y")

        for w in (inner, logo, title_lbl):
            w.bind("<ButtonPress-1>", self._start_move)
            w.bind("<B1-Motion>", self._on_move)
            w.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())

    def _title_button(self, parent, kind, command):
        cv = tk.Canvas(parent, width=46, height=38, bg=PANEL,
                       highlightthickness=0, bd=0, cursor="hand2")

        def paint(hover=False):
            glyph = "restore" if (kind == "max" and self._maximized) else kind
            bg = PANEL
            col = TEXT
            if hover:
                if kind == "close":
                    bg, col = "#e81123", "#ffffff"
                else:
                    bg = "#1b2838"
            try:
                cv.configure(bg=bg)
                cv.delete("all")
                if glyph == "min":
                    cv.create_line(16, 21, 30, 21, fill=col, width=1)
                elif glyph == "max":
                    cv.create_rectangle(16, 14, 30, 27, outline=col, width=1)
                elif glyph == "restore":
                    cv.create_rectangle(16, 16, 28, 27, outline=col, width=1)
                    cv.create_line(19, 13, 31, 13, fill=col, width=1)
                    cv.create_line(31, 13, 31, 24, fill=col, width=1)
                else:
                    cv.create_line(17, 14, 29, 26, fill=col, width=2)
                    cv.create_line(29, 14, 17, 26, fill=col, width=2)
            except tk.TclError:
                pass

        cv._paint = paint
        paint(False)
        cv.bind("<Enter>", lambda _e: paint(True))
        cv.bind("<Leave>", lambda _e: paint(False))
        cv.bind("<Button-1>", lambda _e: command())
        return cv

    def _start_move(self, event):
        if self._maximized:
            self._drag_offset = None
            return
        self._drag_offset = (event.x_root - self.root.winfo_x(),
                             event.y_root - self.root.winfo_y())

    def _on_move(self, event):
        if self._maximized or not self._drag_offset:
            return
        x = event.x_root - self._drag_offset[0]
        y = event.y_root - self._drag_offset[1]
        try:
            self.root.geometry(f"+{int(x)}+{int(y)}")
        except tk.TclError:
            pass

    def _toggle_maximize(self):
        try:
            if self._maximized:
                self._maximized = False
                if self._restore_geom:
                    self.root.geometry(self._restore_geom)
            else:
                self._restore_geom = "{}x{}+{}+{}".format(
                    self.root.winfo_width(), self.root.winfo_height(),
                    self.root.winfo_x(), self.root.winfo_y())
                wx, wy, ww, wh = self._work_area()
                self._maximized = True
                self.root.geometry(f"{ww}x{wh}+{wx}+{wy}")
            if self._max_btn is not None:
                self._max_btn._paint(False)
        except tk.TclError:
            pass

    def _minimize(self):
        if sys.platform.startswith("win"):
            try:
                import ctypes
                hwnd = self._hwnd or ctypes.windll.user32.GetParent(
                    self.root.winfo_id())
                ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
                return
            except Exception:
                pass
        try:
            self.root.iconify()
        except tk.TclError:
            pass

    def _on_close(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _build_resize_grips(self):
        thick = 5
        corner = 10
        specs = [
            ("n", 0.0, 0.0, "nw", None, thick, "size_ns"),
            ("s", 0.0, 1.0, "sw", None, thick, "size_ns"),
            ("w", 0.0, 0.0, "nw", thick, None, "size_we"),
            ("e", 1.0, 0.0, "ne", thick, None, "size_we"),
            ("nw", 0.0, 0.0, "nw", corner, corner, "size_nw_se"),
            ("ne", 1.0, 0.0, "ne", corner, corner, "size_ne_sw"),
            ("sw", 0.0, 1.0, "sw", corner, corner, "size_ne_sw"),
            ("se", 1.0, 1.0, "se", corner, corner, "size_nw_se"),
        ]
        for edge, rx, ry, anchor, width, height, cursor in specs:
            g = tk.Frame(self.root, bg=BG, cursor=cursor)
            kw = {"relx": rx, "rely": ry, "anchor": anchor}
            if width is not None:
                kw["width"] = width
            else:
                kw["relwidth"] = 1.0
            if height is not None:
                kw["height"] = height
            else:
                kw["relheight"] = 1.0
            g.place(**kw)
            g.lift()
            g.bind("<ButtonPress-1>", lambda e, ed=edge: self._resize_start(e, ed))
            g.bind("<B1-Motion>", self._resize_move)
            g.bind("<ButtonRelease-1>", self._resize_end)

    def _resize_start(self, event, edge):
        if self._maximized:
            return
        self._resize_state = {
            "edge": edge, "x": event.x_root, "y": event.y_root,
            "w": self.root.winfo_width(), "h": self.root.winfo_height(),
            "px": self.root.winfo_x(), "py": self.root.winfo_y(),
        }

    def _resize_move(self, event):
        rs = self._resize_state
        if not rs or self._maximized:
            return
        edge = rs["edge"]
        dx = event.x_root - rs["x"]
        dy = event.y_root - rs["y"]
        minw, minh = 1080, 760
        x, y, w, h = rs["px"], rs["py"], rs["w"], rs["h"]
        if "e" in edge:
            w = max(minw, rs["w"] + dx)
        if "s" in edge:
            h = max(minh, rs["h"] + dy)
        if "w" in edge:
            w = max(minw, rs["w"] - dx)
            x = rs["px"] + (rs["w"] - w)
        if "n" in edge:
            h = max(minh, rs["h"] - dy)
            y = rs["py"] + (rs["h"] - h)
        try:
            self.root.geometry(f"{int(w)}x{int(h)}+{int(x)}+{int(y)}")
        except tk.TclError:
            pass

    def _resize_end(self, _event):
        self._resize_state = None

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
        style.configure("Settings.Vertical.TScrollbar", background="#2a3a50",
                        troughcolor=PANEL, bordercolor=PANEL,
                        arrowcolor=DIM, lightcolor="#2a3a50", darkcolor="#2a3a50",
                        arrowsize=14, width=14)
        style.map("Settings.Vertical.TScrollbar",
                  background=[("active", ACCENT), ("pressed", ACCENT)],
                  lightcolor=[("active", ACCENT), ("pressed", ACCENT)],
                  darkcolor=[("active", ACCENT), ("pressed", ACCENT)])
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
    def _dnd_available(self):
        return hasattr(self.root, "drop_target_register")

    def _register_drop(self, widget):
        self._register_drop_handler(widget, self._on_drop)

    def _register_drop_handler(self, widget, handler):
        if not self._dnd_available():
            return
        try:
            from tkinterdnd2 import DND_FILES
            if hasattr(widget, "drop_target_register"):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", handler)
        except Exception:
            return
        for child in widget.winfo_children():
            self._register_drop_handler(child, handler)

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        base = 0
        if self._custom_chrome:
            self._build_title_bar()
            base = 1
        self.root.rowconfigure(base, weight=1)

        self.opt_zip = tk.BooleanVar(value=False)
        self.opt_nocache = tk.BooleanVar(value=False)
        self.opt_col = tk.BooleanVar(value=False)
        self.opt_mode = tk.StringVar(value="replace")
        self.theme = {
            "BG": BG, "PANEL": PANEL, "FIELD": FIELD, "BORDER": BORDER,
            "ACCENT": ACCENT, "ACCENT_HOVER": ACCENT_HOVER, "GREEN": GREEN,
            "GREEN_HOVER": GREEN_HOVER, "TEXT": TEXT, "DIM": DIM,
            "FONT": FONT, "FONT_BOLD": FONT_BOLD, "RED": RED,
        }
        self._view = "builder"
        self._nav_buttons = {}
        self._view_frames = {}
        self._inline_preview = None
        self._toast_bar = None

        main = tk.Frame(self.root, bg=BG)
        main.grid(row=base, column=0, sticky="nsew")
        main.rowconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)

        self._build_sidebar(main)

        container = tk.Frame(main, bg=BG)
        container.grid(row=0, column=1, sticky="nsew")
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        builder = tk.Frame(container, bg=BG)
        builder.grid(row=0, column=0, sticky="nsew")
        self._view_frames["builder"] = builder
        self._build_builder_view(builder)

        for key in ("pack", "resources", "txd", "handling"):
            frame = tk.Frame(container, bg=BG)
            frame.grid(row=0, column=0, sticky="nsew")
            self._view_frames[key] = frame
        self.pack_view = pack_builder.PackBuilderView(self, self._view_frames["pack"])
        self.resource_view = resource_editor.ResourceEditorView(
            self, self._view_frames["resources"])
        self.txd_view = txd_view.TxdViewer(self, self._view_frames["txd"])
        self.handling_view = handling_conv.HandlingView(
            self, self._view_frames["handling"])

        self._show_view("builder")
        if self._custom_chrome:
            self._build_resize_grips()

    def _build_sidebar(self, parent):
        rail = tk.Frame(parent, bg=PANEL, width=80)
        rail.grid(row=0, column=0, sticky="ns")
        rail.grid_propagate(False)
        tk.Frame(rail, bg=BORDER, width=1).place(relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
        top = tk.Frame(rail, bg=PANEL)
        top.pack(side="top", fill="x", pady=(12, 0))
        for key, label, icon in (
            ("builder", "Builder", "browse"),
            ("pack", "Pack Builder", "save"),
            ("resources", "Resources", "patches"),
            ("txd", "TXD Viewer", "preview"),
            ("handling", "Handling", "refresh"),
        ):
            self._nav_button(top, key, label, icon)
        bottom = tk.Frame(rail, bg=PANEL)
        bottom.pack(side="bottom", fill="x", pady=(0, 14))
        self._nav_button(bottom, "settings", "Settings", "settings",
                         command=self._open_settings)

    def _nav_button(self, parent, key, label, icon, command=None):
        wrap = tk.Frame(parent, bg=PANEL)
        wrap.pack(fill="x", padx=10, pady=9)
        bar = tk.Frame(wrap, bg=PANEL, width=3)
        bar.pack(side="left", fill="y")
        btn = tk.Button(wrap, image=self._icon(icon, 22), bg=PANEL,
                        activebackground="#182331", relief="flat", bd=0,
                        highlightthickness=0, cursor="hand2",
                        command=command or (lambda k=key: self._show_view(k)),
                        padx=10, pady=10)
        btn.pack(side="left", fill="x", expand=True)
        self._tooltip(btn, label)
        self._nav_buttons[key] = (btn, bar)

    def _show_view(self, key):
        if key not in self._view_frames:
            return
        self._view = key
        try:
            self._view_frames[key].tkraise()
        except tk.TclError:
            pass
        for k, (btn, bar) in self._nav_buttons.items():
            if k == "settings":
                continue
            active = (k == key)
            try:
                btn.configure(bg="#152233" if active else PANEL,
                              activebackground="#1c3049" if active else "#182331")
                bar.configure(bg=ACCENT if active else PANEL)
            except tk.TclError:
                pass

    def _build_placeholder_view(self, parent, title, text):
        box = tk.Frame(parent, bg=BG)
        box.place(relx=0.5, rely=0.42, anchor="center")
        tk.Label(box, text=title, bg=BG, fg=TEXT,
                 font=(FONT_BOLD, 18)).pack(pady=(0, 8))
        tk.Label(box, text=text, bg=BG, fg=DIM, font=(FONT, 10),
                 justify="center").pack()

    def _build_builder_view(self, parent):
        parent.rowconfigure(1, weight=1)
        parent.columnconfigure(0, weight=1)
        head = tk.Frame(parent, bg=BG)
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 8))
        tk.Label(head, text="Builder", bg=BG, fg=TEXT,
                 font=(FONT_BOLD, 16)).pack(side="left")
        tk.Label(head, text="Turn a TXD and DFF into a ready MTA resource",
                 bg=BG, fg=DIM, font=(FONT, 10)).pack(side="left", padx=(12, 0), pady=(4, 0))
        tk.Label(head, text="v" + APP_VERSION, bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(side="right", pady=(4, 0))

        cols = tk.Frame(parent, bg=BG)
        cols.grid(row=1, column=0, sticky="nsew", padx=22)
        cols.rowconfigure(0, weight=1)
        cols.columnconfigure(0, weight=11, minsize=420)
        cols.columnconfigure(1, weight=9, minsize=340)

        left = self._make_scroll_column(cols, 0)
        self._build_builder_left(left)

        right = tk.Frame(cols, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self._build_builder_right(right)

        self.status_var = tk.StringVar(
            value="Pick the files and the model to replace. Save writes meta.xml, client.lua and the model files.")
        self.status_label = tk.Label(parent, textvariable=self.status_var, bg=BG,
                                     fg=DIM, font=(FONT, 9), justify="left", anchor="w")
        self.status_label.grid(row=2, column=0, sticky="ew", padx=24, pady=(6, 8))

    def _make_scroll_column(self, parent, column):
        wrap = tk.Frame(parent, bg=BG)
        wrap.grid(row=0, column=column, sticky="nsew", padx=(0, 14))
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, bd=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        canvas.configure(yscrollcommand=sb.set)
        body = tk.Frame(canvas, bg=BG)
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>",
                  lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(win_id, width=e.width))

        def wheel(event):
            delta = getattr(event, "delta", 0)
            if delta:
                canvas.yview_scroll(-1 if delta > 0 else 1, "units")
                return "break"
            return None

        self._left_canvas = canvas
        self._left_wheel = wheel
        return body

    def _bind_mousewheel_recursive(self, widget, canvas=None):
        wheel = getattr(self, "_left_wheel", None)
        if wheel is None:
            return
        try:
            widget.bind("<MouseWheel>", wheel, add="+")
        except tk.TclError:
            return
        for child in widget.winfo_children():
            self._bind_mousewheel_recursive(child)

    def _build_builder_left(self, left):
        # --- files card: drop zone + chips ---
        c1, b1 = self._card(left, "MODEL FILES", "TXD + DFF (+ optional COL)")
        c1.pack(fill="x", pady=(0, 10))
        self.txd_var = tk.StringVar()
        self.dff_var = tk.StringVar()
        self.txd_name_var = tk.StringVar(value="No TXD file chosen")
        self.txd_size_var = tk.StringVar(value="")
        self.dff_name_var = tk.StringVar(value="No DFF file chosen")
        self.dff_size_var = tk.StringVar(value="")

        dnd = self._dnd_available()
        self.drop_zone = tk.Frame(b1, bg=FIELD, highlightthickness=1,
                                  highlightbackground=ACCENT if dnd else BORDER)
        self.drop_zone.pack(fill="x", pady=(0, 8))
        tk.Label(self.drop_zone,
                 text="Drag & drop TXD, DFF and COL files here" if dnd
                 else "Pick your TXD, DFF and optional COL files",
                 bg=FIELD, fg=TEXT, font=(FONT_BOLD, 10)).pack(
            anchor="w", padx=12, pady=(10, 0))
        self.drop_hint = tk.Label(
            self.drop_zone,
            text="Drop them from Explorer." if dnd
            else "Drag and drop needs the optional tkinterdnd2 package. Use Browse files.",
            bg=FIELD, fg=DIM, font=(FONT, 9), justify="left", anchor="w")
        self.drop_hint.pack(anchor="w", padx=12, pady=(2, 8))
        file_actions = tk.Frame(self.drop_zone, bg=FIELD)
        file_actions.pack(anchor="w", padx=12, pady=(0, 12))
        self._btn(file_actions, "Browse files", self._browse_files, kind="outline",
                  padx=12, pady=6, font=(FONT, 9), image=self._icon("browse"),
                  compound="left").pack(side="left")
        self._btn(file_actions, "Clear", self._clear_builder, kind="ghost",
                  padx=10, pady=6, font=(FONT, 9)).pack(side="left", padx=(8, 0))
        self._register_drop(self.drop_zone)

        self.chips_frame = tk.Frame(b1, bg=PANEL)
        self.chips_frame.pack(fill="x")
        self.warn_label = tk.Label(b1, text="", bg=PANEL, fg="#f59e0b",
                                   font=(FONT, 9), justify="left", anchor="w",
                                   wraplength=420)
        self.warn_label.pack(fill="x")
        self._render_chips()

        # --- target model card ---
        c2, b2 = self._card(left, "MODEL TO REPLACE", "the game model this mod will replace")
        c2.pack(fill="x", pady=(0, 10))
        type_row = tk.Frame(b2, bg=PANEL)
        type_row.pack(fill="x", pady=(0, 8))
        tk.Label(type_row, text="Type", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left")
        self.type_var = tk.StringVar(value=md.CATEGORY_VEHICLES)
        self.type_box = ttk.Combobox(type_row, textvariable=self.type_var,
                                     state="readonly", values=md.CATEGORIES,
                                     width=22, font=(FONT, 9))
        self.type_box.pack(side="left", padx=(8, 12))
        self.type_box.bind("<<ComboboxSelected>>", lambda _e: self._on_type_change())
        tk.Label(type_row, text="Search", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left")
        self.search_var = tk.StringVar()
        self.search_entry = flat_entry(type_row, self.search_var, width=18)
        self.search_entry.pack(side="left", padx=(8, 0), fill="x", expand=True)
        self.search_var.trace_add("write", lambda *_: self._refresh_model_list())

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
        self.model_thumb_label = tk.Label(b2, bg=PANEL)
        self.model_thumb_label.pack(anchor="w", pady=(4, 0))
        tk.Label(b2, text="Images: MTA Wiki (wiki.multitheftauto.com)",
                 bg=PANEL, fg="#5f7184", font=(FONT, 7), anchor="w").pack(fill="x")
        self.model_thumb_image = None

        # --- details card ---
        c3, b3 = self._card(left, "MOD DETAILS", "saved into meta.xml")
        c3.pack(fill="x", pady=(0, 10))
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

        # --- options card ---
        c4, b4 = self._card(left, "OPTIONS", "quick toggles")
        c4.pack(fill="x")
        row1 = tk.Frame(b4, bg=PANEL)
        row1.pack(fill="x")
        self._check(row1, "Export as .zip", self.opt_zip).pack(side="left", padx=(0, 12))
        self._check(row1, 'cache="false" (anti-rip)', self.opt_nocache).pack(
            side="left", padx=(0, 12))
        self._check(row1, "Use .col collision", self.opt_col,
                    command=self._update_warnings).pack(side="left")
        row2 = tk.Frame(b4, bg=PANEL)
        row2.pack(fill="x", pady=(8, 0))
        tk.Label(row2, text="Output mode", bg=PANEL, fg=DIM,
                 font=(FONT, 9)).pack(side="left", padx=(0, 8))
        tk.Radiobutton(row2, text="Standard replace", variable=self.opt_mode,
                       value="replace", bg=PANEL, fg=TEXT, selectcolor=FIELD,
                       activebackground=PANEL, activeforeground=TEXT,
                       highlightthickness=0, bd=0, font=(FONT, 9),
                       cursor="hand2").pack(side="left")
        tk.Radiobutton(row2, text="Newmodels (engineRequestModel)", variable=self.opt_mode,
                       value="newmodels", bg=PANEL, fg=TEXT, selectcolor=FIELD,
                       activebackground=PANEL, activeforeground=TEXT,
                       highlightthickness=0, bd=0, font=(FONT, 9),
                       cursor="hand2").pack(side="left", padx=(10, 0))
        tk.Label(b4, text="Newmodels needs the 'newmodels' resource on the MTA server.",
                 bg=PANEL, fg="#5f7184", font=(FONT, 8), anchor="w").pack(
            anchor="w", pady=(4, 0))
        self._bind_mousewheel_recursive(left)

    def _check(self, parent, text, var, command=None):
        return tk.Checkbutton(parent, text=text, variable=var, command=command,
                              bg=PANEL, fg=TEXT, selectcolor=FIELD,
                              activebackground=PANEL, activeforeground=TEXT,
                              highlightthickness=0, bd=0, font=(FONT, 9),
                              cursor="hand2")

    def _build_builder_right(self, right):
        cP, bP = self._card(right, "PREVIEW", "3D model + textures")
        cP.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        tabs = tk.Frame(bP, bg=PANEL)
        tabs.pack(fill="x", pady=(0, 8))
        self._tab_btns = {}
        for key, label in (("3d", "3D Model"), ("tex", "Textures")):
            b = tk.Button(tabs, text=label,
                          command=lambda k=key: self._show_preview_tab(k),
                          bd=0, relief="flat", highlightthickness=0, cursor="hand2",
                          font=(FONT_BOLD, 9), padx=14, pady=6)
            b.pack(side="left", padx=(0, 6))
            self._tab_btns[key] = b

        stack = tk.Frame(bP, bg=PANEL)
        stack.pack(fill="both", expand=True)
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        pv_wrap = tk.Frame(stack, bg=BORDER)
        pv_wrap.grid(row=0, column=0, sticky="nsew")
        self.preview_canvas = tk.Canvas(pv_wrap, bg=FIELD, highlightthickness=0,
                                        bd=0, height=250, cursor="hand2")
        self.preview_canvas.pack(fill="both", expand=True, padx=1, pady=1)
        tex_wrap = tk.Frame(stack, bg=FIELD, highlightthickness=1,
                            highlightbackground=BORDER)
        tex_wrap.grid(row=0, column=0, sticky="nsew")
        self.texture_info_var = tk.StringVar(value="Pick a TXD file to see its textures.")
        tk.Label(tex_wrap, textvariable=self.texture_info_var, bg=FIELD, fg=DIM,
                 font=(FONT, 9), justify="left", anchor="nw", wraplength=280).pack(
            fill="both", expand=True, padx=14, pady=14)
        self._preview_frames = {"3d": pv_wrap, "tex": tex_wrap}
        self._preview_tab = "3d"
        self._inline_preview = InlinePreview(self.preview_canvas)
        self._show_preview_tab("3d")

        self.stats_var = tk.StringVar(
            value="Triangles —   Vertices —   Parts —   File size —")
        tk.Label(bP, textvariable=self.stats_var, bg=PANEL, fg=DIM, font=(FONT, 9),
                 anchor="w", justify="left").pack(fill="x", pady=(8, 0))
        self.preview_info_var = tk.StringVar(
            value="Load a DFF file to see the model here. Drag to rotate, wheel to zoom.")
        tk.Label(bP, textvariable=self.preview_info_var, bg=PANEL, fg="#5f7184",
                 font=(FONT, 9), anchor="w", justify="left", wraplength=320).pack(
            fill="x", pady=(2, 0))

        actions = tk.Frame(right, bg=BG)
        actions.grid(row=1, column=0, sticky="ew")
        actions.columnconfigure(1, weight=1)
        self._btn(actions, "Open Resources Folder", self._open_output_folder,
                  kind="outline", padx=12, pady=10, font=(FONT, 9),
                  image=self._icon("browse"), compound="left").grid(
            row=0, column=0, sticky="w", padx=(0, 10))
        self.save_btn = self._btn(actions, "SAVE RESOURCE", self._on_save,
                                  kind="primary", font=(FONT_BOLD, 11),
                                  padx=24, pady=10, image=self._icon("save"),
                                  compound="left")
        self.save_btn.grid(row=0, column=1, sticky="ew")

    def _show_preview_tab(self, key):
        if key not in self._preview_frames:
            return
        self._preview_tab = key
        try:
            self._preview_frames[key].tkraise()
        except tk.TclError:
            pass
        for k, btn in self._tab_btns.items():
            active = (k == key)
            try:
                btn.configure(bg="#152233" if active else PANEL,
                              fg=ACCENT if active else DIM,
                              activebackground="#1c3049" if active else PANEL)
            except tk.TclError:
                pass

    # ---------------- model picker ----------------
    def _on_type_change(self):
        cat = self.type_var.get()
        self.selected_target = None
        try:
            self.model_thumb_label.configure(image="", text="")
            self.model_thumb_image = None
        except Exception:
            pass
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
        try:
            photo = model_thumbs.get_thumb(vid)
            if photo is not None:
                self.model_thumb_label.configure(image=photo, text="")
                self.model_thumb_image = photo
            else:
                self.model_thumb_label.configure(image="", text="")
                self.model_thumb_image = None
        except Exception:
            self.model_thumb_label.configure(image="", text="")
            self.model_thumb_image = None
        self._update_summary()

    def _on_custom_id(self):
        try:
            self.model_thumb_label.configure(image="", text="")
            self.model_thumb_image = None
        except Exception:
            pass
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
    def _browse_files(self):
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="Choose TXD, DFF and COL files",
            initialdir=self._start_dir(),
            filetypes=[("MTA model files", "*.txd *.dff *.col"),
                       ("TXD files", "*.txd"),
                       ("DFF files", "*.dff"),
                       ("COL files", "*.col"),
                       ("All files", "*.*")],
        )
        self._handle_file_paths(paths)

    def _on_drop(self, event):
        data = getattr(event, "data", "") or ""
        try:
            paths = list(self.root.tk.splitlist(data))
        except Exception:
            paths = data.split()
        self._handle_file_paths(paths)

    def _handle_file_paths(self, paths):
        unknown = []
        for p in paths or ():
            if not os.path.isfile(p):
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext == ".txd":
                self._set_txd(p)
            elif ext == ".dff":
                self._set_dff(p)
            elif ext == ".col":
                self._set_col(p)
            else:
                unknown.append(os.path.basename(p))
        self._after_files_changed()
        if unknown:
            self._set_status("Unsupported file type: " + ", ".join(unknown) +
                             " (use .txd, .dff or .col)", RED)

    def _browse_txd(self):
        path = filedialog.askopenfilename(
            title="Choose the TXD file",
            initialdir=self._start_dir(),
            filetypes=[("TXD files", "*.txd"), ("All files", "*.*")],
        )
        if path:
            self._handle_file_paths([path])

    def _browse_dff(self):
        path = filedialog.askopenfilename(
            title="Choose the DFF file",
            initialdir=self._start_dir(),
            filetypes=[("DFF files", "*.dff"), ("All files", "*.*")],
        )
        if path:
            self._handle_file_paths([path])

    def _start_dir(self):
        for p in (self.dff_path, self.txd_path, self.col_path):
            if p and os.path.isfile(p):
                return os.path.dirname(p)
        out = self.settings.get("output_dir")
        if out and os.path.isdir(out):
            return out
        return os.path.expanduser("~/Desktop")

    def _set_txd(self, path):
        self.txd_path = path
        self.txd_var.set(path)
        self.txd_name_var.set(os.path.basename(path))
        self.txd_size_var.set(f"{os.path.getsize(path):,} bytes")
        self._update_texture_tab()
        self._set_status(f"TXD file ready: {os.path.basename(path)}")

    def _set_dff(self, path):
        self.dff_path = path
        self.dff_var.set(path)
        self.dff_name_var.set(os.path.basename(path))
        self.dff_size_var.set(f"{os.path.getsize(path):,} bytes")
        self.mesh = None
        self.preview_error = False
        self._preview = None
        size_mb = os.path.getsize(path) / (1024 * 1024)
        mesh = None
        if self._inline_preview is not None:
            mesh = self._inline_preview.load(path)
        self.mesh = mesh
        if mesh:
            sx, sy, sz = mesh["size"]
            self.stats_var.set(
                f"Triangles {mesh['tri_count']:,}  ·  Vertices {mesh['vert_count']:,}  ·  "
                f"Parts {mesh['geometry_count']}  ·  File size {size_mb:.2f} MB")
            self.preview_info_var.set(
                f"Size: {sx:.2f} × {sy:.2f} × {sz:.2f} m (X × Y × Z). "
                "Drag to rotate, wheel to zoom.")
            self._set_status(f"DFF file ready: {os.path.basename(path)}. "
                             "Drag the preview to rotate.")
        else:
            self.stats_var.set(
                f"Triangles —  ·  Vertices —  ·  Parts —  ·  File size {size_mb:.2f} MB")
            self.preview_info_var.set(
                "Preview not available for this file. You can still save the mod.")
            self._set_status(f"DFF file ready: {os.path.basename(path)}. "
                             "Preview not available for this file.")

    def _set_col(self, path):
        self.col_path = path
        self.opt_col.set(True)
        self._update_warnings()

    def _clear_builder(self):
        self._clear_file("TXD")
        self._clear_file("DFF")
        self._clear_file("COL")
        try:
            self.selected_target = None
            self.custom_id_var.set("")
            self.search_var.set("")
            self.name_var.set("")
            self.opt_zip.set(False)
            self.opt_nocache.set(False)
            self.opt_mode.set("replace")
            self.model_list.selection_clear(0, "end")
            self.picked_label.configure(text="No model selected yet", fg=DIM)
            self.model_thumb_label.configure(image="", text="")
            self.model_thumb_image = None
            self._update_summary()
            self._set_status("Builder cleared.")
        except Exception:
            pass

    def _clear_file(self, kind):
        if kind == "TXD":
            self.txd_path = ""
            self.txd_var.set("")
            self.txd_name_var.set("No TXD file chosen")
            self.txd_size_var.set("")
            self._update_texture_tab()
        elif kind == "DFF":
            self.dff_path = ""
            self.dff_var.set("")
            self.dff_name_var.set("No DFF file chosen")
            self.dff_size_var.set("")
            self.mesh = None
            self.stats_var.set("Triangles —  ·  Vertices —  ·  Parts —  ·  Size —")
            if self._inline_preview is not None:
                self._inline_preview.set_message("Load a DFF model to preview it here.")
            self.preview_info_var.set(
                "Load a DFF file to see the model here. Drag to rotate, wheel to zoom.")
        else:
            self.col_path = ""
            self.opt_col.set(False)
        self._after_files_changed()

    def _render_chips(self):
        if not hasattr(self, "chips_frame"):
            return
        try:
            for w in self.chips_frame.winfo_children():
                w.destroy()
        except tk.TclError:
            return
        any_chip = False
        for kind, path in (("TXD", self.txd_path), ("DFF", self.dff_path),
                           ("COL", self.col_path)):
            if not path or not os.path.isfile(path):
                continue
            any_chip = True
            row = tk.Frame(self.chips_frame, bg=FIELD, highlightthickness=1,
                           highlightbackground=BORDER)
            row.pack(fill="x", pady=3)
            size_mb = os.path.getsize(path) / (1024 * 1024)
            tk.Label(row, text=kind, bg=FIELD, fg=ACCENT, font=(FONT_BOLD, 9),
                     width=4, anchor="w").pack(side="left", padx=(8, 4), pady=5)
            tk.Label(row, text=os.path.basename(path), bg=FIELD, fg=TEXT,
                     font=(FONT, 9)).pack(side="left")
            tk.Label(row, text="  %.2f MB" % size_mb, bg=FIELD, fg=DIM,
                     font=(FONT, 9)).pack(side="left")
            if kind == "TXD" and size_mb > 10:
                tk.Label(row, text=" >10 MB ", bg="#b45309", fg="#ffffff",
                         font=(FONT_BOLD, 8)).pack(side="left", padx=(6, 0))
            tk.Button(row, text="✕", command=lambda k=kind: self._clear_file(k),
                      bg=FIELD, fg=DIM, activebackground="#1b2838",
                      activeforeground=TEXT, relief="flat", bd=0,
                      highlightthickness=0, cursor="hand2", font=(FONT, 9),
                      padx=6).pack(side="right", padx=4)
        if not any_chip:
            tk.Label(self.chips_frame, text="No files loaded yet.", bg=PANEL,
                     fg="#5f7184", font=(FONT, 9), anchor="w").pack(fill="x")

    def _update_warnings(self):
        msgs = []
        if self.txd_path and self.dff_path:
            t = os.path.splitext(os.path.basename(self.txd_path))[0].lower()
            d = os.path.splitext(os.path.basename(self.dff_path))[0].lower()
            if t != d:
                msgs.append("TXD and DFF file names do not match (%s vs %s)." % (
                    os.path.basename(self.txd_path), os.path.basename(self.dff_path)))
        if (self.txd_path and os.path.isfile(self.txd_path) and
                os.path.getsize(self.txd_path) > 10 * 1024 * 1024):
            msgs.append("TXD is larger than 10 MB. Large textures can slow down or break loading in MTA.")
        if self.opt_col.get() and not (self.col_path and os.path.isfile(self.col_path)):
            msgs.append("The .col collision option is on, but no COL file is loaded.")
        try:
            self.warn_label.configure(text="\n".join(msgs))
        except (AttributeError, tk.TclError):
            pass

    def _auto_match_from_files(self):
        stem = ""
        for p in (self.dff_path, self.txd_path, self.col_path):
            if p:
                stem = os.path.splitext(os.path.basename(p))[0]
                break
        key = re.sub(r"[^a-z0-9]", "", stem.lower())
        if not key:
            return
        for cat, items in md.CATEGORY_LISTS.items():
            for vid, name in items:
                if re.sub(r"[^a-z0-9]", "", name.lower()) == key:
                    self.type_var.set(cat)
                    self._on_type_change()
                    self.search_var.set(name)
                    self.selected_target = (vid, name)
                    idx = None
                    for i, item in enumerate(self.filtered):
                        if item[0] == vid and item[1] == name:
                            idx = i
                            break
                    if idx is not None:
                        self.model_list.selection_clear(0, "end")
                        self.model_list.selection_set(idx)
                        self.model_list.see(idx)
                        self.model_list.activate(idx)
                    self.picked_label.configure(
                        text=f"Selected: {name}  ·  ID {vid}", fg=GREEN)
                    self.name_var.set(name)
                    self._update_summary()
                    self._set_status(
                        f"Auto-matched model: {name} (ID {vid}) from the file name.")
                    return

    def _after_files_changed(self):
        self._render_chips()
        self._auto_match_from_files()
        self._update_warnings()
        try:
            self._bind_mousewheel_recursive(self.chips_frame)
        except Exception:
            pass

    def _update_texture_tab(self):
        try:
            if not hasattr(self, "texture_info_var"):
                return
            if self.txd_path and os.path.isfile(self.txd_path):
                size_mb = os.path.getsize(self.txd_path) / (1024 * 1024)
                self.texture_info_var.set(
                    "%s\n%.2f MB\n\nUse the TXD Viewer in the sidebar for the full "
                    "texture list." % (os.path.basename(self.txd_path), size_mb))
            else:
                self.texture_info_var.set("Pick a TXD file to see its textures.")
        except tk.TclError:
            pass

    def _open_output_folder(self):
        out = (self.settings.get("output_dir") or "").strip()
        if not out or not os.path.isdir(out):
            d = filedialog.askdirectory(parent=self.root,
                                        title="Choose the resources folder",
                                        initialdir=os.path.expanduser("~/Desktop"))
            if not d:
                return
            out = d
            self.settings.set("output_dir", out)
            self.settings.save()
        self._open_folder(out)

    def _open_folder(self, folder):
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", folder])
        except Exception as exc:
            self._set_status("Could not open the folder: %s" % exc, RED)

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

    # ---------------- post-save toast ----------------
    def _show_toast(self, res_name, folder):
        if self._toast_bar is not None:
            try:
                self._toast_bar.destroy()
            except tk.TclError:
                pass
            self._toast_bar = None
        bar = tk.Frame(self.root, bg=PANEL, highlightthickness=1,
                       highlightbackground=ACCENT)
        self._toast_bar = bar
        inner = tk.Frame(bar, bg=PANEL)
        inner.pack(fill="x", padx=14, pady=10)
        tk.Label(inner, text=f"Saved {res_name}", bg=PANEL, fg=GREEN,
                 font=(FONT_BOLD, 10)).pack(side="left", padx=(0, 12))

        def copy(text):
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                self._set_status("Copied: " + text, GREEN)
            except tk.TclError:
                pass

        tk.Button(inner, text="✕", command=self._hide_toast, bg=PANEL, fg=DIM,
                  activebackground="#1b2838", activeforeground=TEXT, relief="flat",
                  bd=0, highlightthickness=0, cursor="hand2", font=(FONT, 9),
                  padx=6).pack(side="right")
        self._btn(inner, "Copy mtaserver.conf line",
                  lambda: copy('<resource src="%s" startup="1" protected="0" />' % res_name),
                  kind="ghost", padx=10, pady=5, font=(FONT, 9)).pack(
            side="right", padx=(6, 0))
        self._btn(inner, 'Copy "start %s"' % res_name,
                  lambda: copy("start %s" % res_name),
                  kind="ghost", padx=10, pady=5, font=(FONT, 9)).pack(
            side="right", padx=(6, 0))
        self._btn(inner, "Open Folder", lambda: self._open_folder(folder),
                  kind="outline", padx=10, pady=5, font=(FONT, 9)).pack(
            side="right", padx=(6, 0))
        try:
            bar.place(relx=0.5, rely=1.0, anchor="s", y=90)
            bar.lift()
        except tk.TclError:
            return

        def slide(step=0):
            try:
                if not bar.winfo_exists():
                    return
                t = min(1.0, step / 8.0)
                e = 1 - (1 - t) ** 3
                bar.place(relx=0.5, rely=1.0, anchor="s",
                          y=int(round(90 - (90 + 18) * e)))
                if step < 8:
                    self.root.after(16, lambda: slide(step + 1))
            except tk.TclError:
                pass

        slide()
        try:
            self.root.after(9000, lambda b=bar: self._hide_toast(b))
        except tk.TclError:
            pass

    def _hide_toast(self, bar=None):
        target = bar if bar is not None else self._toast_bar
        if target is None:
            return
        try:
            target.destroy()
        except tk.TclError:
            pass
        if target is self._toast_bar:
            self._toast_bar = None

    # ---------------- settings (in-app pop-up) ----------------
    def _build_settings_view(self):
        if self._settings_overlay is not None:
            return
        ov = tk.Frame(self.root, bg=BG)
        self._settings_overlay = ov

        # Blurred backdrop (shows the main page, blurred and dimmed)
        backdrop = tk.Canvas(ov, bg=BG, highlightthickness=0, bd=0)
        backdrop.pack(fill="both", expand=True)
        self._settings_backdrop = backdrop
        self._settings_backdrop_id = backdrop.create_image(0, 0, anchor="nw")
        backdrop.bind("<Button-1>", lambda _e: self._close_settings())

        # Centered pop-up card. Its body scrolls; header and footer stay fixed.
        card = tk.Frame(ov, bg=PANEL, highlightthickness=1,
                        highlightbackground=BORDER)
        self._settings_card = card
        card.bind("<Button-1>", lambda e: "break")

        # Header
        head = tk.Frame(card, bg=PANEL)
        head.pack(fill="x", padx=18, pady=(12, 8))
        back_btn = self._btn(head, "", self._close_settings, kind="ghost",
                             padx=10, pady=6, image=self._icon("back"))
        back_btn.pack(side="left")
        self._settings_back_btn = back_btn
        self._tooltip(back_btn, "Back  (Esc)")
        tk.Label(head, text="Settings", bg=PANEL, fg=TEXT,
                 font=(FONT_BOLD, 16)).pack(side="left", padx=(12, 0))
        tk.Label(head, text="Saved once. Used for every mod you build.",
                 bg=PANEL, fg=DIM, font=(FONT, 9)).pack(side="left", padx=(14, 0),
                                                       pady=(3, 0))
        tk.Frame(card, bg=BORDER, height=1).pack(fill="x")

        # Scrollable body. The mouse wheel works anywhere over the card.
        wrap = tk.Frame(card, bg=PANEL)
        wrap.pack(fill="both", expand=True, padx=(14, 4), pady=(8, 6))
        canvas = tk.Canvas(wrap, bg=PANEL, highlightthickness=0, bd=0,
                           yscrollincrement=28)
        canvas.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview,
                           style="Settings.Vertical.TScrollbar")
        sb.pack(side="right", fill="y", padx=(4, 6))
        canvas.configure(yscrollcommand=sb.set)
        self._settings_canvas = canvas
        body = tk.Frame(canvas, bg=BG)
        self._settings_body = body
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")

        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(win_id, width=e.width))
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
        card1, b = self._card(body, "AUTHOR & OUTPUT", "saved once")
        card1.pack(fill="x", pady=(0, 14))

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

        tk.Checkbutton(b, text="Open the folder after save",
                       variable=self.s_open, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD, activebackground=PANEL,
                       activeforeground=TEXT, highlightthickness=0, bd=0,
                       font=(FONT, 10), cursor="hand2").pack(anchor="w", pady=(4, 0))

        # ---- Update check card ----
        card2, b2 = self._card(body, "UPDATE CHECK", "optional")
        card2.pack(fill="x", pady=(0, 14))
        tk.Checkbutton(b2, text="Check GitHub for a new release on start",
                       variable=self.s_auto, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD, activebackground=PANEL,
                       activeforeground=TEXT, highlightthickness=0, bd=0,
                       font=(FONT, 10), cursor="hand2").pack(anchor="w", pady=(4, 8))
        tk.Label(b2, text="Update repo (owner/name)", bg=PANEL, fg=TEXT,
                 font=(FONT, 10)).pack(anchor="w")
        e3 = flat_entry(b2, self.s_repo, width=40)
        e3.pack(fill="x", pady=(4, 6))
        tk.Label(b2, text="Reads GitHub Releases (latest release). Keep the default unless you fork the app.",
                 bg=PANEL, fg=DIM, font=(FONT, 9), justify="left", anchor="w",
                 wraplength=430).pack(fill="x")

        # ---- Appearance section ----
        self._settings_section(body, "APPEARANCE")
        card3, b3 = self._card(body, "APP COLOR", "choose a preset")
        card3.pack(fill="x", pady=(0, 14))
        tk.Label(b3, text="Pick the accent color for the whole UI.",
                 bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w", pady=(0, 8))
        grid = tk.Frame(b3, bg=PANEL)
        grid.pack(fill="x")
        current = self.settings.get("accent") or ACCENT
        size = 40
        for idx, (name, hexc) in enumerate(ACCENT_PRESETS):
            r, c = divmod(idx, 5)
            cell = tk.Frame(grid, bg=PANEL, width=size + 8, height=size + 8)
            cell.grid(row=r, column=c, padx=4, pady=4)
            cell.pack_propagate(False)
            cv = tk.Canvas(cell, width=size, height=size, bg=PANEL,
                           highlightthickness=0, bd=0, cursor="hand2")
            cv.pack()
            selected = hexc.lower() == str(current).lower()
            outer_color = "#ffffff" if selected else BORDER
            cv.create_oval(1, 1, size - 1, size - 1, fill=outer_color, outline="")
            cv.create_oval(5, 5, size - 5, size - 5, fill=hexc, outline="")
            cv.bind("<Button-1>", lambda _e, h=hexc: self._apply_accent_preset(h))
            grid.columnconfigure(c, weight=1)
            self._tooltip(cv, name)

        # ---- Update patches viewer (scrolls with the page) ----
        self._settings_section(body, "UPDATE PATCHES")
        card4, b4 = self._card(body, "CHANGELOG", "current and past")
        card4.pack(fill="x", pady=(0, 14))
        for ver, label, notes in CHANGELOG:
            color = ACCENT if ver == APP_VERSION else DIM
            tk.Label(b4, text=f"v{ver}  —  {label}", bg=PANEL, fg=color,
                     font=(FONT_BOLD, 10)).pack(anchor="w", pady=(6, 2))
            tk.Label(b4, text=notes, bg=PANEL, fg=TEXT, font=(FONT, 9),
                     justify="left", anchor="w",
                     wraplength=430).pack(fill="x")

        # ---- Note at the very bottom of the Settings content ----
        bottom = tk.Frame(body, bg=BG)
        bottom.pack(fill="x", pady=(2, 14))
        tk.Frame(bottom, bg=BORDER, height=1).pack(fill="x", pady=(0, 12))
        tk.Label(bottom, text="This whole app was made by an AI.",
                 bg=BG, fg="#5f7184", font=(FONT, 9)).pack()

        # Footer buttons (always visible)
        tk.Frame(card, bg=BORDER, height=1).pack(fill="x")
        foot = tk.Frame(card, bg=PANEL)
        foot.pack(fill="x", padx=18, pady=(10, 12))
        self._btn(foot, "Save", self._save_settings, kind="success",
                  padx=20, pady=8, image=self._icon("save"),
                  compound="left").pack(side="right")
        self._btn(foot, "Cancel", self._close_settings, kind="ghost",
                  padx=14, pady=8, image=self._icon("close"),
                  compound="left").pack(side="right", padx=(0, 8))

        # Mouse wheel scrolls the body from every widget in the pop-up.
        self._bind_wheel(ov)

    def _bind_wheel(self, widget):
        widget.bind("<MouseWheel>", self._settings_wheel, add="+")
        widget.bind("<Button-4>",
                    lambda _e: self._settings_wheel_units(1), add="+")
        widget.bind("<Button-5>",
                    lambda _e: self._settings_wheel_units(-1), add="+")
        for child in widget.winfo_children():
            self._bind_wheel(child)

    def _settings_wheel(self, event):
        if not self._settings_open:
            return "break"
        if event.delta == 0:
            return "break"
        direction = -1 if event.delta > 0 else 1
        self._settings_scroll(2 * direction)
        return "break"

    def _settings_wheel_units(self, direction):
        if not self._settings_open:
            return "break"
        self._settings_scroll(2 * direction)
        return "break"

    def _settings_scroll(self, units):
        canvas = self._settings_canvas
        if canvas is None:
            return
        try:
            first, last = canvas.yview()
            if float(first) <= 0.0 and float(last) >= 1.0:
                return
            canvas.yview_scroll(units, "units")
        except tk.TclError:
            pass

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
        if str(color).lower() == str(self.settings.get("accent") or "").lower():
            return
        # Keep unsaved edits in the open Settings form across the UI rebuild.
        pending = None
        try:
            if self._settings_open:
                pending = {
                    "author": self.s_author.get(),
                    "output": self.s_output.get(),
                    "open": bool(self.s_open.get()),
                    "repo": self.s_repo.get(),
                    "auto": bool(self.s_auto.get()),
                }
        except Exception:
            pending = None
        self.settings.set("accent", color)
        self.settings.save()
        apply_accent(color)
        # rebuild UI to apply new accent everywhere, then open Settings again
        self._rebuild_ui()
        self._open_settings()
        if pending is not None:
            try:
                self.s_author.set(pending["author"])
                self.s_output.set(pending["output"])
                self.s_open.set(pending["open"])
                self.s_repo.set(pending["repo"])
                self.s_auto.set(pending["auto"])
            except Exception:
                pass

    def _save_settings(self):
        self.settings.set("author", self.s_author.get().strip())
        self.settings.set("output_dir", self.s_output.get().strip())
        self.settings.set("open_after_save", bool(self.s_open.get()))
        self.settings.set("update_repo", self.s_repo.get().strip())
        self.settings.set("check_updates_on_start", bool(self.s_auto.get()))
        self.settings.save()
        self._update_author_label()
        self._close_settings()

    def _settings_card_geometry(self):
        rw = max(self.root.winfo_width(), 600)
        rh = max(self.root.winfo_height(), 480)
        w = min(580, rw - 80)
        h = max(min(660, rh - 110), min(420, rh - 40))
        return w, h

    def _place_settings_card(self, offset_y=0):
        card = self._settings_card
        if card is None:
            return
        w, h = self._settings_card_geometry()
        try:
            card.place(relx=0.5, rely=0.5, anchor="center", width=w, height=h,
                       y=offset_y)
        except tk.TclError:
            pass

    # (blur radius in full pixels, brightness) for the backdrop
    BACKDROP_LEVELS = [(11.5, 0.50)]

    def _on_root_configure(self, event):
        if event.widget is not self.root:
            return
        self._schedule_backdrop_warm(500)

    def _backdrop_geom_key(self):
        return (max(self.root.winfo_width(), 100),
                max(self.root.winfo_height(), 100),
                self.root.winfo_rootx(), self.root.winfo_rooty())

    def _schedule_backdrop_warm(self, delay=800):
        """Make the blurred backdrop in the background while the app is idle."""
        if self._settings_open or self._settings_closing:
            return
        if self._backdrop_warm_id is not None:
            try:
                self.root.after_cancel(self._backdrop_warm_id)
            except tk.TclError:
                pass
        self._backdrop_warm_id = None
        try:
            self._backdrop_warm_id = self.root.after(
                delay, self._start_backdrop_warm)
        except tk.TclError:
            pass

    def _start_backdrop_warm(self):
        self._backdrop_warm_id = None
        try:
            if self._settings_open or self._settings_closing:
                return
            if not self.root.winfo_viewable():
                return
            geom = self._backdrop_geom_key()
            if self._backdrop_cache and self._backdrop_cache.get("geom") == geom:
                return
            crop = self._grab_window_image(geom[0], geom[1])
            if crop is None:
                return
            result = {}
            w, h = geom[0], geom[1]

            def work():
                try:
                    result["data"] = self._encode_backdrop_frames(crop, w, h)
                except Exception:
                    result["data"] = []
                result["done"] = True

            threading.Thread(target=work, daemon=True).start()
            self._collect_backdrop_frames(result, geom, [])
        except tk.TclError:
            pass

    def _collect_backdrop_frames(self, result, geom, frames):
        """Turn ready PNG data into PhotoImages on the main thread, one by one."""
        if not result.get("done"):
            try:
                self.root.after(16, lambda: self._collect_backdrop_frames(
                    result, geom, frames))
            except tk.TclError:
                pass
            return
        data = result.get("data") or []
        if not data or len(frames) >= len(data):
            try:
                if data and self._backdrop_geom_key() == geom:
                    self._backdrop_cache = {"geom": geom, "frames": frames}
                    self._warm_settings_view()
            except tk.TclError:
                pass
            return
        try:
            frames.append(tk.PhotoImage(data=data[len(frames)]))
        except Exception:
            return
        try:
            self.root.after(10, lambda: self._collect_backdrop_frames(
                result, geom, frames))
        except tk.TclError:
            pass

    def _grab_window_image(self, w, h):
        try:
            from PIL import ImageGrab
            full = ImageGrab.grab()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            sw = max(self.root.winfo_screenwidth(), 1)
            sh = max(self.root.winfo_screenheight(), 1)
            sx = full.width / sw
            sy = full.height / sh
            box = (int(rx * sx), int(ry * sy),
                   int((rx + w) * sx), int((ry + h) * sy))
            return full.crop(box)
        except Exception:
            return None

    def _encode_backdrop_frames(self, crop, w, h):
        import io
        from PIL import Image, ImageEnhance, ImageFilter
        small = crop.resize((max(40, w // 4), max(40, h // 4)),
                            Image.BILINEAR)
        out = []
        for radius, dim in self.BACKDROP_LEVELS:
            img = small
            if radius > 0:
                img = img.filter(ImageFilter.GaussianBlur(radius / 4.0))
            img = ImageEnhance.Brightness(img).enhance(dim)
            img = img.resize((w, h), Image.BILINEAR)
            buf = io.BytesIO()
            img.save(buf, format="PNG", compress_level=1)
            out.append(base64.b64encode(buf.getvalue()).decode("ascii"))
        return out

    def _warm_settings_view(self):
        """Build and draw the Settings view off-screen so the first open is smooth."""
        if self._settings_open or self._settings_closing:
            return
        try:
            if self._settings_overlay is None:
                self._build_settings_view()
            self.s_author.set(self.settings.get("author"))
            self.s_output.set(self.settings.get("output_dir"))
            self.s_open.set(bool(self.settings.get("open_after_save")))
            self.s_repo.set(self.settings.get("update_repo"))
            self.s_auto.set(bool(self.settings.get("check_updates_on_start")))
            self._backdrop_frames = self._backdrop_cache["frames"]
            self._backdrop_shown_idx = -1
            ov = self._settings_overlay
            ov.place(x=-20000, y=0, relwidth=1, relheight=1)
            self.root.update_idletasks()
            self._set_backdrop_frame(0.0)
            self._place_settings_card(self.SLIDE_PX)
            self.root.update_idletasks()
            ov.place_forget()
            self._backdrop_shown_idx = -1
        except (tk.TclError, KeyError, AttributeError):
            pass

    def _prepare_backdrop(self):
        """Use the ready blurred frames, or make them now as a fallback."""
        geom = self._backdrop_geom_key()
        cache = self._backdrop_cache
        if cache and cache.get("geom") == geom and cache.get("frames"):
            self._backdrop_frames = cache["frames"]
            self._backdrop_shown_idx = -1
            return
        frames = []
        w, h = geom[0], geom[1]
        try:
            crop = self._grab_window_image(w, h)
            if crop is not None:
                for data in self._encode_backdrop_frames(crop, w, h):
                    frames.append(tk.PhotoImage(data=data))
        except Exception:
            frames = []
        self._backdrop_frames = frames
        self._backdrop_shown_idx = -1
        if frames:
            self._backdrop_cache = {"geom": geom, "frames": frames}

    def _set_backdrop_frame(self, progress):
        frames = self._backdrop_frames
        if not frames:
            return
        progress = max(0.0, min(1.0, progress))
        idx = int(round(progress * (len(frames) - 1)))
        if idx == self._backdrop_shown_idx:
            return
        self._backdrop_shown_idx = idx
        try:
            self._settings_backdrop.itemconfigure(
                self._settings_backdrop_id, image=frames[idx])
        except tk.TclError:
            pass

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
        self._settings_closing = False
        try:
            self._settings_canvas.yview_moveto(0)
        except Exception:
            pass
        # Capture the clear window before the overlay covers it.
        if self._backdrop_warm_id is not None:
            try:
                self.root.after_cancel(self._backdrop_warm_id)
            except tk.TclError:
                pass
            self._backdrop_warm_id = None
        self.root.update_idletasks()
        self._prepare_backdrop()
        ov = self._settings_overlay
        ov.place(x=0, y=0, relwidth=1, relheight=1)
        ov.lift()
        self._set_backdrop_frame(0.0)
        self._place_settings_card(self.SLIDE_PX)
        # draw the first frame before the animation starts
        try:
            self.root.update()
        except tk.TclError:
            self.root.update_idletasks()
        try:
            self.root.bind("<Escape>", lambda _e: self._close_settings())
        except tk.TclError:
            pass
        self._animate_settings(True, done=None)
        if required:
            self.root.wait_variable(self._settings_done_var)

    OPEN_MS = 340
    CLOSE_MS = 250
    SLIDE_PX = 34
    FRAME_MS = 16

    def _animate_settings(self, opening, done=None, start=None):
        """Time-based animation so the speed stays smooth on slow frames."""
        card = self._settings_card
        if card is None:
            if done:
                done()
            return
        try:
            if not card.winfo_exists():
                if done:
                    done()
                return
        except tk.TclError:
            if done:
                done()
            return
        if opening and (not self._settings_open or self._settings_closing):
            return
        if not opening and not self._settings_closing:
            return
        if start is None:
            start = time.perf_counter()
        duration = (self.OPEN_MS if opening else self.CLOSE_MS) / 1000.0
        elapsed = time.perf_counter() - start
        t = max(0.0, min(1.0, elapsed / duration))
        if opening:
            e = 1 - (1 - t) ** 3           # ease-out cubic
            self._place_settings_card(int(round(self.SLIDE_PX * (1 - e))))
            self._set_backdrop_frame(e)
        else:
            e = t * t * (3 - 2 * t)        # ease-in-out smoothstep
            self._place_settings_card(int(round(self.SLIDE_PX * 0.6 * e)))
            self._set_backdrop_frame(1.0 - e)
        if t < 1.0:
            # aim at the next 16 ms slot so frames stay even
            frame_s = self.FRAME_MS / 1000.0
            next_at = start + (int(elapsed / frame_s) + 1) * frame_s
            delay = max(1, int(round((next_at - time.perf_counter()) * 1000)))
            try:
                self.root.after(delay, lambda: self._animate_settings(
                    opening, done, start))
            except tk.TclError:
                pass
        elif not opening and done:
            done()

    def _close_settings(self):
        if not self._settings_open or self._settings_closing:
            return
        self._settings_closing = True
        self._animate_settings(False, done=self._finish_close_settings)

    def _finish_close_settings(self):
        try:
            self._settings_overlay.place_forget()
        except tk.TclError:
            pass
        self._settings_open = False
        self._settings_closing = False
        try:
            self.root.unbind("<Escape>")
        except tk.TclError:
            pass
        if self._settings_done_var is not None:
            try:
                self._settings_done_var.set(True)
            except tk.TclError:
                pass
            self._settings_done_var = None
        self._schedule_backdrop_warm(500)

    def _rebuild_ui(self):
        geom_state = {
            "geom": "{}x{}+{}+{}".format(
                self.root.winfo_width(), self.root.winfo_height(),
                self.root.winfo_x(), self.root.winfo_y()),
            "maximized": self._maximized,
            "restore": self._restore_geom,
        }
        # preserve state
        state = {
            "txd_path": self.txd_path,
            "dff_path": self.dff_path,
            "col_path": self.col_path,
            "view": getattr(self, "_view", "builder"),
            "opt_zip": bool(self.opt_zip.get()) if hasattr(self, "opt_zip") else False,
            "opt_nocache": bool(self.opt_nocache.get()) if hasattr(self, "opt_nocache") else False,
            "opt_col": bool(self.opt_col.get()) if hasattr(self, "opt_col") else False,
            "opt_mode": self.opt_mode.get() if hasattr(self, "opt_mode") else "replace",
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
        # Snapshot the state of the secondary views so accent changes do not wipe them.
        pack_snap = None
        try:
            if hasattr(self, "pack_view"):
                pack_snap = {
                    "name": self.pack_view.name_var.get(),
                    "rows": [{
                        "stem": r.get("stem", ""),
                        "txd_path": r.get("txd_path", ""),
                        "dff_path": r.get("dff_path", ""),
                        "col_path": r.get("col_path", ""),
                        "model_name": r.get("model_name", ""),
                        "enabled": bool(r["enabled_var"].get()) if "enabled_var" in r else True,
                        "id": r["id_var"].get() if "id_var" in r else "",
                    } for r in self.pack_view.rows],
                }
        except Exception:
            pack_snap = None
        resource_snap = None
        resource_folder = None
        resource_data = None
        try:
            if hasattr(self, "resource_view"):
                rv = self.resource_view
                resource_folder = rv.folder_var.get() if hasattr(rv, "folder_var") else None
                resource_data = rv.data
                resource_snap = [{
                    "id": e["id_var"].get() if "id_var" in e else "",
                    "txd_path": e.get("txd_path", ""),
                    "dff_path": e.get("dff_path", ""),
                    "col_path": e.get("col_path", ""),
                } for e in rv.entries]
        except Exception:
            resource_snap = None
            resource_data = None
        handling_text = None
        handling_model = None
        try:
            if hasattr(self, "handling_view"):
                handling_text = self.handling_view.text.get("1.0", "end")
                handling_model = self.handling_view.model_var.get()
        except Exception:
            handling_text = None
        txd_path_saved = ""
        try:
            if hasattr(self, "txd_view"):
                txd_path_saved = self.txd_view.path
        except Exception:
            txd_path_saved = ""
        for w in self.root.winfo_children():
            w.destroy()
        self.__init__(self.root, self.settings)
        # keep the window size and place after the rebuild
        if geom_state["maximized"]:
            self._restore_geom = geom_state["restore"]
            self._maximized = True
            wx, wy, ww, wh = self._work_area()
            self.root.geometry(f"{ww}x{wh}+{wx}+{wy}")
            if self._max_btn is not None:
                self._max_btn._paint(False)
        else:
            self.root.geometry(geom_state["geom"])
        try:
            self.opt_zip.set(state["opt_zip"])
            self.opt_nocache.set(state["opt_nocache"])
            self.opt_mode.set(state["opt_mode"])
            self._show_view(state["view"])
        except Exception:
            pass
        # Restore secondary view state after the rebuild.
        try:
            if pack_snap is not None:
                pv = self.pack_view
                pv.name_var.set(pack_snap["name"])
                pv.rows = []
                for r in pack_snap["rows"]:
                    pv.rows.append({
                        "stem": r["stem"],
                        "txd_path": r["txd_path"],
                        "dff_path": r["dff_path"],
                        "col_path": r["col_path"],
                        "model_name": r["model_name"],
                        "enabled_var": tk.BooleanVar(value=r["enabled"]),
                        "id_var": tk.StringVar(value=r["id"]),
                    })
                pv._render_rows()
        except Exception:
            pass
        try:
            if resource_data is not None:
                rv = self.resource_view
                rv.data = resource_data
                if resource_folder:
                    rv.folder_var.set(resource_folder)
                rv.entries = []
                for e in (resource_snap or []):
                    txd = e["txd_path"]
                    dff = e["dff_path"]
                    col = e["col_path"]
                    rv.entries.append({
                        "id_var": tk.StringVar(value=e["id"]),
                        "txd_path": txd, "dff_path": dff, "col_path": col,
                        "txd_var": tk.StringVar(value=os.path.basename(txd) if txd else "No TXD"),
                        "dff_var": tk.StringVar(value=os.path.basename(dff) if dff else "No DFF"),
                        "col_var": tk.StringVar(value=os.path.basename(col) if col else "No COL"),
                    })
                rv._render_rows()
        except Exception:
            pass
        try:
            if handling_text is not None:
                hv = self.handling_view
                hv.text.delete("1.0", "end")
                hv.text.insert("1.0", handling_text)
                hv.model_var.set(handling_model)
                hv._update()
        except Exception:
            pass
        try:
            if txd_path_saved:
                self.txd_view.load(txd_path_saved)
        except Exception:
            pass
        if state["txd_path"] and os.path.isfile(state["txd_path"]):
            self._set_txd(state["txd_path"])
        if state["dff_path"] and os.path.isfile(state["dff_path"]):
            self._set_dff(state["dff_path"])
        if state["col_path"] and os.path.isfile(state["col_path"]):
            self._set_col(state["col_path"])
        try:
            self.opt_col.set(state["opt_col"])
        except Exception:
            pass
        self._render_chips()
        self._update_warnings()
        self._update_texture_tab()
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
                req = urllib.request.Request(url, headers={"User-Agent": "MTAModelForge"})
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
                self._download_and_install(asset_url, asset_name or "MTAModelForge-Setup.exe")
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
        use_col = bool(self.opt_col.get())
        if use_col and (not self.col_path or not os.path.isfile(self.col_path)):
            messagebox.showwarning(APP_TITLE,
                                   "The .col collision option is on. Add a COL file or turn the option off.",
                                   parent=self.root)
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
        cache = not bool(self.opt_nocache.get())
        newmodels = (self.opt_mode.get() == "newmodels")
        if self.type_var.get() == md.CATEGORY_VEHICLES:
            model_type = "vehicle"
        elif self.type_var.get() == md.CATEGORY_PEDS:
            model_type = "ped"
        else:
            model_type = "object"
        try:
            create_resource(parent_dir, res_name, self.txd_path, self.dff_path,
                            model_id, author, mod_name,
                            col_path=self.col_path if use_col else None,
                            cache=cache, newmodels=newmodels, model_type=model_type)
            if self.opt_zip.get():
                zip_resource(folder)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Could not save the resource:\n{exc}",
                                 parent=self.root)
            return

        self._set_status(f"Saved: {folder}", GREEN)
        if self.settings.get("open_after_save"):
            self._open_folder(folder)
        self._show_toast(res_name, folder)


def _make_root():
    """Use TkinterDnD for native drag-and-drop when it is installed."""
    try:
        from tkinterdnd2 import TkinterDnD
        return TkinterDnD.Tk()
    except Exception:
        return tk.Tk()


def main():
    root = _make_root()
    BuilderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

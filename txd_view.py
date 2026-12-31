"""TXD Viewer: parse RenderWare TXD texture entries and show a thumbnail grid."""

import base64
import io
import os
import struct
import tkinter as tk
from tkinter import filedialog, ttk

LARGE_LIMIT = 1024
THUMB_LIMIT = 1024      # decode thumbnails for textures up to 1024 px
MAX_THUMBS = 80

D3D_FORMATS = {
    21: "A8R8G8B8", 22: "X8R8G8B8", 23: "R5G6B5", 24: "X1R5G5B5",
    25: "A1R5G5B5", 26: "A4R4G4B4", 32: "A8B8G8R8",
}


def _format_name(raw, val):
    if len(raw) == 4 and all(32 <= b < 127 for b in raw):
        text = raw.decode("ascii").strip()
        if text:
            return text
    return D3D_FORMATS.get(val, "0x%X" % val)


def parse_txd(path):
    """Return a list of texture dicts from a RenderWare TXD file."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 28 or struct.unpack_from("<I", data, 0)[0] != 0x16:
        raise ValueError("Not a RenderWare TXD file.")
    count = struct.unpack_from("<H", data, 24)[0]
    o = 28
    textures = []
    for _ in range(count):
        if o + 12 > len(data):
            break
        ctype, size = struct.unpack_from("<II", data, o)
        if ctype != 0x15:
            break
        p = o + 12
        if p + 104 > len(data):
            break
        name = data[p + 20:p + 52].split(b"\x00")[0].decode("latin-1", "replace")
        raw_fmt = data[p + 88:p + 92]
        fmt_val = struct.unpack_from("<I", data, p + 88)[0]
        w, h = struct.unpack_from("<HH", data, p + 92)
        depth = data[p + 96]
        levels = data[p + 97]
        data_size = struct.unpack_from("<I", data, p + 100)[0]
        pixels = data[p + 104:p + 104 + data_size]
        textures.append({
            "name": name or "(unnamed)",
            "width": w, "height": h,
            "format": _format_name(raw_fmt, fmt_val),
            "d3d": fmt_val, "depth": depth, "levels": levels,
            "size": data_size, "data": pixels,
        })
        o = o + 12 + size
    return textures


# ---------------------------------------------------------------------------
# Texture decoding (DXT1, DXT3, DXT5 and 32-bit uncompressed)
# ---------------------------------------------------------------------------
def _rgb565(c):
    r = (c >> 11) & 0x1F
    g = (c >> 5) & 0x3F
    b = c & 0x1F
    return (r * 255 // 31, g * 255 // 63, b * 255 // 31)


def _color_palette(c0, c1, four):
    r0, r1 = _rgb565(c0), _rgb565(c1)
    if four or c0 > c1:
        c2 = tuple((2 * a + b) // 3 for a, b in zip(r0, r1))
        c3 = tuple((a + 2 * b) // 3 for a, b in zip(r0, r1))
        return [(*r0, 255), (*r1, 255), (*c2, 255), (*c3, 255)]
    c2 = tuple((a + b) // 2 for a, b in zip(r0, r1))
    return [(*r0, 255), (*r1, 255), (*c2, 255), (0, 0, 0, 0)]


def _dxt5_alpha_values(a0, a1):
    if a0 > a1:
        return [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    return ([a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)]
            + [0, 255])


def _put_block(out, width, height, bx, by, colors, bits, alphas=None):
    for i in range(16):
        x = bx * 4 + (i % 4)
        y = by * 4 + (i // 4)
        if x >= width or y >= height:
            continue
        r, g, b, a = colors[(bits >> (2 * i)) & 3]
        if alphas is not None:
            a = alphas[i]
        pos = (y * width + x) * 4
        out[pos] = r
        out[pos + 1] = g
        out[pos + 2] = b
        out[pos + 3] = a


def decode_texture(tex):
    """Decode a texture dict into a PIL RGBA image, or None when unsupported."""
    from PIL import Image
    w, h = tex["width"], tex["height"]
    if w <= 0 or h <= 0:
        return None
    data = tex["data"]
    fmt = tex["format"]
    if fmt in ("DXT1", "DXT3", "DXT5"):
        block = 8 if fmt == "DXT1" else 16
        bw = max(1, (w + 3) // 4)
        bh = max(1, (h + 3) // 4)
        if len(data) < bw * bh * block:
            return None
        out = bytearray(w * h * 4)
        pos = 0
        for by in range(bh):
            for bx in range(bw):
                alphas = None
                if fmt == "DXT3":
                    abits = int.from_bytes(data[pos:pos + 8], "little")
                    alphas = [((abits >> (4 * i)) & 0xF) * 17 for i in range(16)]
                    pos += 8
                    c0, c1, bits = struct.unpack_from("<HHI", data, pos)
                    pos += 8
                    colors = _color_palette(c0, c1, True)
                elif fmt == "DXT5":
                    a0, a1 = data[pos], data[pos + 1]
                    abits = int.from_bytes(data[pos + 2:pos + 8], "little")
                    pos += 8
                    apal = _dxt5_alpha_values(a0, a1)
                    alphas = [apal[(abits >> (3 * i)) & 7] for i in range(16)]
                    c0, c1, bits = struct.unpack_from("<HHI", data, pos)
                    pos += 8
                    colors = _color_palette(c0, c1, True)
                else:
                    c0, c1, bits = struct.unpack_from("<HHI", data, pos)
                    pos += 8
                    colors = _color_palette(c0, c1, False)
                _put_block(out, w, h, bx, by, colors, bits, alphas)
        return Image.frombuffer("RGBA", (w, h), bytes(out), "raw", "RGBA", 0, 1)
    # Uncompressed 32-bit textures (A8R8G8B8 / X8R8G8B8, stored as BGRA)
    if tex["d3d"] in (21, 22) or tex["depth"] == 32:
        if len(data) < w * h * 4:
            return None
        return Image.frombuffer("RGBA", (w, h), data[:w * h * 4], "raw", "BGRA", 0, 1)
    # Uncompressed 16-bit textures
    if tex["depth"] == 16 or tex["d3d"] in (23, 24, 25, 26):
        if len(data) < w * h * 2:
            return None
        out = bytearray(w * h * 4)
        for i in range(w * h):
            c = struct.unpack_from("<H", data, i * 2)[0]
            d3d = tex["d3d"]
            if d3d == 23:  # R5G6B5
                r = ((c >> 11) & 0x1F) * 255 // 31
                g = ((c >> 5) & 0x3F) * 255 // 63
                b = (c & 0x1F) * 255 // 31
                a = 255
            elif d3d in (24, 25):  # X1R5G5B5 / A1R5G5B5
                r = ((c >> 10) & 0x1F) * 255 // 31
                g = ((c >> 5) & 0x1F) * 255 // 31
                b = (c & 0x1F) * 255 // 31
                a = 255 if d3d == 24 else (((c >> 15) & 1) * 255)
            elif d3d == 26:  # A4R4G4B4
                r = ((c >> 8) & 0xF) * 17
                g = ((c >> 4) & 0xF) * 17
                b = (c & 0xF) * 17
                a = ((c >> 12) & 0xF) * 17
            else:  # fall back to R5G6B5
                r = ((c >> 11) & 0x1F) * 255 // 31
                g = ((c >> 5) & 0x3F) * 255 // 63
                b = (c & 0x1F) * 255 // 31
                a = 255
            out[i * 4] = r
            out[i * 4 + 1] = g
            out[i * 4 + 2] = b
            out[i * 4 + 3] = a
        return Image.frombuffer("RGBA", (w, h), bytes(out), "raw", "RGBA", 0, 1)
    return None


def thumbnail_b64(tex, size=96):
    """Return a base64 PNG thumbnail for a texture, or None."""
    if tex["width"] > THUMB_LIMIT or tex["height"] > THUMB_LIMIT:
        return None
    try:
        img = decode_texture(tex)
    except Exception:
        img = None
    if img is None:
        return None
    try:
        from PIL import Image
        img.thumbnail((size, size))
        bg = Image.new("RGBA", (size, size), (11, 16, 23, 255))
        bg.alpha_composite(img.convert("RGBA"),
                           ((size - img.width) // 2, (size - img.height) // 2))
        buf = io.BytesIO()
        bg.convert("RGB").save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
class TxdViewer:
    def __init__(self, ui, parent):
        self.ui = ui
        self.parent = parent
        self.path = ""
        self.textures = []
        self._images = []
        c = ui.theme
        self.c = c
        parent.rowconfigure(2, weight=1)
        parent.columnconfigure(0, weight=1)

        head = tk.Frame(parent, bg=c["BG"])
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 8))
        tk.Label(head, text="TXD Viewer", bg=c["BG"], fg=c["TEXT"],
                 font=(c["FONT_BOLD"], 16)).pack(side="left")
        tk.Label(head, text="Inspect the textures in a TXD file",
                 bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
            side="left", padx=(12, 0), pady=(4, 0))

        bar = tk.Frame(parent, bg=c["BG"])
        bar.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 8))
        self.path_var = tk.StringVar(value="No TXD file selected")
        tk.Label(bar, textvariable=self.path_var, bg=c["BG"], fg=c["DIM"],
                 font=(c["FONT"], 9), anchor="w").pack(side="left", fill="x", expand=True)
        self.info_var = tk.StringVar(value="Pick a .txd file to list its textures.")
        tk.Label(bar, textvariable=self.info_var, bg=c["BG"], fg=c["ACCENT"],
                 font=(c["FONT_BOLD"], 9)).pack(side="left", padx=(10, 10))
        ui._btn(bar, "Browse TXD", self._browse, kind="outline", padx=12, pady=6,
                font=(c["FONT"], 9), image=ui._icon("browse"),
                compound="left").pack(side="right")

        wrap = tk.Frame(parent, bg=c["BG"])
        wrap.grid(row=2, column=0, sticky="nsew", padx=22, pady=(0, 10))
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(wrap, bg=c["BG"], highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.canvas.configure(yscrollcommand=sb.set)
        self.grid_frame = tk.Frame(self.canvas, bg=c["BG"])
        self._win = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self._win, width=e.width))
        self.canvas.bind("<MouseWheel>", self._wheel)
        self._render()

    def _wheel(self, event):
        if getattr(event, "delta", 0):
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
            return "break"
        return None

    def _browse(self):
        p = filedialog.askopenfilename(
            parent=self.ui.root, title="Choose the TXD file",
            filetypes=[("TXD files", "*.txd"), ("All files", "*.*")])
        if p:
            self.load(p)

    def load(self, path):
        self.path = path
        self.path_var.set(path)
        try:
            self.textures = parse_txd(path)
        except Exception as exc:
            self.textures = []
            self.info_var.set("Could not read TXD: %s" % exc)
            self._render()
            return
        total_mb = os.path.getsize(path) / (1024 * 1024)
        self.info_var.set("%d textures  ·  %.2f MB" % (len(self.textures), total_mb))
        self._render()

    def _render(self):
        c = self.c
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self._images = []
        if not self.textures:
            tk.Label(self.grid_frame, text="No textures to show.", bg=c["BG"],
                     fg=c["DIM"], font=(c["FONT"], 10)).grid(
                row=0, column=0, padx=8, pady=20, sticky="w")
            return
        cols = 4
        for col in range(cols):
            self.grid_frame.columnconfigure(col, weight=1)
        count = min(len(self.textures), MAX_THUMBS)
        for i in range(count):
            tex = self.textures[i]
            cell = tk.Frame(self.grid_frame, bg=c["PANEL"], highlightthickness=1,
                            highlightbackground=c["BORDER"])
            cell.grid(row=i // cols, column=i % cols, sticky="nsew", padx=5, pady=5)
            b64 = thumbnail_b64(tex)
            if b64:
                try:
                    photo = tk.PhotoImage(data=b64)
                    self._images.append(photo)
                    tk.Label(cell, image=photo, bg=c["FIELD"]).pack(
                        padx=8, pady=(8, 4))
                except tk.TclError:
                    b64 = None
            if not b64:
                tk.Label(cell, text="No thumbnail", bg=c["FIELD"], fg=c["DIM"],
                         font=(c["FONT"], 9), width=14, height=6).pack(
                    padx=8, pady=(8, 4))
            tk.Label(cell, text=tex["name"], bg=c["PANEL"], fg=c["TEXT"],
                     font=(c["FONT_BOLD"], 9), wraplength=150, justify="left",
                     anchor="w").pack(fill="x", padx=10)
            kb = tex["size"] / 1024.0
            size_txt = ("%.1f KB" % kb) if kb < 1024 else ("%.2f MB" % (kb / 1024.0))
            tk.Label(cell, text="%d × %d  ·  %s\n%s" % (
                tex["width"], tex["height"], tex["format"], size_txt),
                bg=c["PANEL"], fg=c["DIM"], font=(c["FONT"], 9),
                justify="left", anchor="w").pack(fill="x", padx=10, pady=(1, 0))
            if tex["width"] > LARGE_LIMIT or tex["height"] > LARGE_LIMIT:
                tk.Label(cell, text=" Large texture (>1024 px) ", bg="#b45309",
                         fg="#ffffff", font=(c["FONT_BOLD"], 8)).pack(
                    anchor="w", padx=10, pady=(4, 8))
            else:
                tk.Frame(cell, bg=c["PANEL"], height=8).pack()
            self._bind_wheel(cell)

        if len(self.textures) > MAX_THUMBS:
            tk.Label(self.grid_frame,
                     text="Showing the first %d of %d textures." % (MAX_THUMBS, len(self.textures)),
                     bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 9)).grid(
                row=count // cols + 1, column=0, columnspan=cols, sticky="w", pady=6)

    def _bind_wheel(self, widget):
        widget.bind("<MouseWheel>", self._wheel, add="+")
        for child in widget.winfo_children():
            self._bind_wheel(child)

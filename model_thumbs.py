"""Lazy model thumbnail loader for the MTA Model Forge model picker.

Vehicle, weapon and skin images are taken from the Multi Theft Auto Wiki:
  https://wiki.multitheftauto.com/wiki/Vehicle_IDs
  https://wiki.multitheftauto.com/wiki/Weapons
  https://wiki.multitheftauto.com/wiki/All_Skins_Page
All credit for these images goes to the MTA Wiki and its contributors.

Images live in the bundled ``thumbs`` folder and are loaded only when a model
is selected. Loaded PhotoImages are cached in memory for the current session.
"""

import base64
import io
import os
import sys
import tkinter as tk

_CACHE = {}


def _thumbs_dir():
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "thumbs")


def _find(kind, vid):
    folder = _thumbs_dir()
    for ext in (".png", ".jpg"):
        path = os.path.join(folder, "%s%d%s" % (kind, vid, ext))
        if os.path.isfile(path):
            return path
    return None


def _photo(path):
    try:
        raw = open(path, "rb").read()
        if raw[:2] == b"\xff\xd8":
            from PIL import Image
            img = Image.open(io.BytesIO(raw)).convert("RGBA")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode("ascii"))
        return tk.PhotoImage(file=path)
    except Exception:
        return None


def get_thumb(vid):
    """Return a cached PhotoImage for a vehicle, skin or weapon ID."""
    try:
        vid = int(vid)
    except (TypeError, ValueError):
        return None
    if vid in _CACHE:
        return _CACHE[vid]

    if 400 <= vid <= 611:
        kind = "v"
    elif 0 <= vid <= 312:
        kind = "s"
    elif 321 <= vid <= 372:
        kind = "w"
    else:
        _CACHE[vid] = None
        return None

    path = _find(kind, vid)
    photo = _photo(path) if path else None
    _CACHE[vid] = photo
    return photo

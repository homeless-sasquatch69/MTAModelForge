"""Pure backend logic for the PySide6 UI (v2.0.0).

These helpers are shared by the full and Lite apps and do not import Qt or
tkinter. Output files, parsing, settings and report text stay the same for
both builds.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import sys
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET

import dff_view
import models_data as md

APP_TITLE = "MTA Model Forge"
APP_VERSION = "2.0.0"
DEFAULT_REPO = "homeless-sasquatch69/MTAModelForge"
SETTINGS_FILE = "settings.json"
SETTINGS_APP_DIR = "MTAModelForge"

RESOURCE_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, name)


def settings_path() -> str:
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        base = os.path.join(appdata, SETTINGS_APP_DIR)
        try:
            os.makedirs(base, exist_ok=True)
        except OSError:
            base = os.path.dirname(os.path.abspath(sys.executable))
        new_path = os.path.join(base, SETTINGS_FILE)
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
def xml_escape(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def lua_escape(text) -> str:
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


def is_valid_resource_name(name: str) -> bool:
    return bool(RESOURCE_NAME_RE.match(name or ""))


def parse_version(text):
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
# Settings
# ---------------------------------------------------------------------------
class Settings:
    DEFAULTS = {
        "author": "",
        "output_dir": "",
        "open_after_save": True,
        "update_repo": DEFAULT_REPO,
        "report_repo": DEFAULT_REPO,
        "check_updates_on_start": False,
        "theme": "Midnight",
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
                if str(self.data.get("update_repo", "")).strip().lower() == \
                        "homeless-sasquatch69/vehiclemodbuilder":
                    self.data["update_repo"] = DEFAULT_REPO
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
# Themes / accents
# ---------------------------------------------------------------------------
THEME_PRESETS = {
    "Midnight": {
        "BG": "#070b14", "PANEL": "#0e1624", "PANEL_ALT": "#111c2d",
        "FIELD": "#0a111c", "BORDER": "#1d2b3f", "TEXT": "#eef4ff",
        "DIM": "#8fa3bf", "SIDEBAR_BG": "#0a1220",
        "SIDEBAR_ACTIVE": "#15263b", "SIDEBAR_HOVER": "#101d2f",
        "SIDEBAR_TEXT": "#eef4ff", "SIDEBAR_DIM": "#7f93ad",
        "BUTTON_BG": "#142033", "BUTTON_HOVER": "#1b2d45",
        "OUTLINE_BG": "#102033", "OUTLINE_HOVER": "#1a304a",
        "TOOLTIP_BG": "#1c2a3c", "SCROLL_BG": "#20324a",
    },
    "Slate": {
        "BG": "#0d1117", "PANEL": "#161b24", "PANEL_ALT": "#1b222d",
        "FIELD": "#10151d", "BORDER": "#2a3341", "TEXT": "#f0f4f8",
        "DIM": "#9aa8ba", "SIDEBAR_BG": "#11161e",
        "SIDEBAR_ACTIVE": "#222d3d", "SIDEBAR_HOVER": "#1a222e",
        "SIDEBAR_TEXT": "#f0f4f8", "SIDEBAR_DIM": "#8f9eb0",
        "BUTTON_BG": "#1d2633", "BUTTON_HOVER": "#283445",
        "OUTLINE_BG": "#182230", "OUTLINE_HOVER": "#263448",
        "TOOLTIP_BG": "#283445", "SCROLL_BG": "#344154",
    },
    "Obsidian": {
        "BG": "#050608", "PANEL": "#0c0d11", "PANEL_ALT": "#111319",
        "FIELD": "#08090c", "BORDER": "#22252d", "TEXT": "#f4f5f7",
        "DIM": "#9a9faa", "SIDEBAR_BG": "#08090c",
        "SIDEBAR_ACTIVE": "#1c2028", "SIDEBAR_HOVER": "#14171d",
        "SIDEBAR_TEXT": "#f4f5f7", "SIDEBAR_DIM": "#828793",
        "BUTTON_BG": "#171a20", "BUTTON_HOVER": "#23272f",
        "OUTLINE_BG": "#12151a", "OUTLINE_HOVER": "#22262e",
        "TOOLTIP_BG": "#23272f", "SCROLL_BG": "#2e323b",
    },
}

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

CHANGELOG = [
    ("2.0.0", "Current version",
     "- New wide sidebar with app logo, section labels and icon + text items for Builder, Pack Builder, "
     "Resources, TXD Viewer and Handling, plus Report a Problem and Settings at the bottom.\n"
     "- Full app rebuilt on PySide6 (Qt) with three window themes, 10 accent colors, smooth motion, "
     "custom title bar and MTA Wiki model thumbnails. A separate Lite app ships the same tools in a "
     "plain black window with tabs loaded only when opened.\n"
     "- Report a Problem: button in Settings, pre-filled GitHub issues, ZIP reports, clipboard copy, "
     "an Edition line (Full or Lite) in every report, and a configurable report repo.\n"
     "- Update check works in both builds from the same settings. The Lite Builder shows a TXD "
     "texture count and size summary.\n"
     "- Builder is two columns: drop zone, removable file chips, searchable model picker, auto-match, "
     "warnings and inline 3D preview with a Textures tab. Options: .zip, cache=\"false\", .col "
     "collision and Newmodels output.\n"
     "- Pack Builder, Resources editor, TXD Viewer and Handling converter; batch output uses one Lua "
     "table loop. Post-save toast bar with Open Folder and copy buttons for the server start lines.\n"
     "- Generated client.lua checks load results and logs failures to debugscript. Native Windows "
     "drag and drop works without extra packages.\n"
     "- Full exe is named MTAModelForge.exe; Lite exe is MTAModelForgeLite.exe. Shared UI helpers, "
     "automated tests, Windows CI and v2.0.0 release notes with SHA256 checksums."),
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


# ---------------------------------------------------------------------------
# Model thumbnails (MTA Wiki images; credit to the MTA Wiki contributors)
# ---------------------------------------------------------------------------
def thumb_path(vid):
    try:
        vid = int(vid)
    except (TypeError, ValueError):
        return None
    if 400 <= vid <= 611:
        kind = "v"
    elif 0 <= vid <= 312:
        kind = "s"
    elif 321 <= vid <= 372:
        kind = "w"
    else:
        return None
    folder = resource_path("thumbs")
    for ext in (".png", ".jpg"):
        path = os.path.join(folder, "%s%d%s" % (kind, vid, ext))
        if os.path.isfile(path):
            return path
    return None


# ---------------------------------------------------------------------------
# Pack Builder logic
# ---------------------------------------------------------------------------
def _norm(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def match_model(stem):
    key = _norm(stem)
    if not key:
        return None
    for cat, items in md.CATEGORY_LISTS.items():
        for vid, name in items:
            if _norm(name) == key:
                return vid, name, cat
    return None


def group_files(paths):
    groups = {}
    for p in paths or ():
        if not p or not os.path.isfile(p):
            continue
        ext = os.path.splitext(p)[1].lower()
        if ext not in (".txd", ".dff", ".col"):
            continue
        stem = os.path.splitext(os.path.basename(p))[0]
        g = groups.setdefault(stem, {"stem": stem, "txd_path": "",
                                     "dff_path": "", "col_path": ""})
        if ext == ".txd":
            g["txd_path"] = p
        elif ext == ".dff":
            g["dff_path"] = p
        else:
            g["col_path"] = p
    return list(groups.values())


def render_pack_meta(author, mod_name, file_names, cache=True):
    meta_attr = "" if cache else ' cache="false"'
    lines = [
        f"<meta{meta_attr}>",
        f'    <info author="{xml_escape(author)}" type="misc" name="{xml_escape(mod_name)}" version="1.0.0" />',
        "",
        '    <script src="client.lua" type="client" />',
        "",
    ]
    for name in file_names:
        lines.append(f'    <file src="{xml_escape(name)}" />')
    lines.append("</meta>")
    return "\n".join(lines) + "\n"


def render_pack_lua(entries):
    rows = []
    for e in entries:
        parts = [f"id = {int(e['id'])}",
                 f"txd = '{lua_escape(e['txd'])}'",
                 f"dff = '{lua_escape(e['dff'])}'"]
        if e.get("col"):
            parts.append(f"col = '{lua_escape(e['col'])}'")
        rows.append("        { " + ", ".join(parts) + " },")
    body = "\n".join(rows)
    return (
        "addEventHandler('onClientResourceStart', resourceRoot,\n"
        "function()\n"
        "    local models = {\n"
        f"{body}\n"
        "    }\n"
        "\n"
        "    for _, model in ipairs(models) do\n"
        "        local txd = engineLoadTXD(model.txd)\n"
        "        if txd then\n"
        "            engineImportTXD(txd, model.id)\n"
        "        else\n"
        "            outputDebugString('MTA Model Forge: failed to load TXD: ' .. tostring(model.txd), 1)\n"
        "        end\n"
        "\n"
        "        local dff = engineLoadDFF(model.dff, model.id)\n"
        "        if dff then\n"
        "            engineReplaceModel(dff, model.id)\n"
        "        else\n"
        "            outputDebugString('MTA Model Forge: failed to load DFF: ' .. tostring(model.dff), 1)\n"
        "        end\n"
        "\n"
        "        if model.col then\n"
        "            local col = engineLoadCOL(model.col)\n"
        "            if col then\n"
        "                engineReplaceCOL(col, model.id)\n"
        "            else\n"
        "                outputDebugString('MTA Model Forge: failed to load COL: ' .. tostring(model.col), 1)\n"
        "            end\n"
        "        end\n"
        "    end\n"
        "end\n"
        ")\n"
    )


def save_pack(folder, author, mod_name, entries, cache=True):
    os.makedirs(folder, exist_ok=True)
    file_names = []
    for e in entries:
        for key in ("txd", "dff", "col"):
            src = e.get(key + "_path")
            name = e.get(key)
            if not src or not name:
                continue
            dst = os.path.join(folder, name)
            copied = os.path.abspath(src) != os.path.abspath(dst)
            if copied:
                if os.path.isfile(src):
                    shutil.copy2(src, dst)
            # Repair only the output copy, never the user's source file.
            if copied and os.path.isfile(dst) and dst.lower().endswith(".dff"):
                dff_view.repair_dff(dst)
            if name not in file_names:
                file_names.append(name)
    with open(os.path.join(folder, "meta.xml"), "w", encoding="utf-8",
              newline="\r\n") as f:
        f.write(render_pack_meta(author, mod_name, file_names, cache=cache))
    with open(os.path.join(folder, "client.lua"), "w", encoding="utf-8",
              newline="\r\n") as f:
        f.write(render_pack_lua(entries))
    return folder


# ---------------------------------------------------------------------------
# Resources view logic
# ---------------------------------------------------------------------------
PACK_ENTRY_RE = re.compile(
    r"id\s*=\s*(\d+)\s*,\s*txd\s*=\s*'((?:[^'\\]|\\.)*)'\s*,\s*dff\s*=\s*'((?:[^'\\]|\\.)*)'"
    r"(?:\s*,\s*col\s*=\s*'((?:[^'\\]|\\.)*)')?")


def _unescape_lua(text):
    return re.sub(r"\\(.)", r"\1", text or "")


def parse_resource(folder):
    meta_path = os.path.join(folder, "meta.xml")
    lua_path = os.path.join(folder, "client.lua")
    if not os.path.isfile(meta_path) or not os.path.isfile(lua_path):
        raise ValueError("The folder has no meta.xml or client.lua.")
    try:
        root = ET.parse(meta_path).getroot()
    except Exception as exc:
        raise ValueError("meta.xml is not valid XML: %s" % exc)
    info = root.find("info")
    author = info.get("author", "") if info is not None else ""
    mod_name = info.get("name", "") if info is not None else os.path.basename(folder)
    cache = root.get("cache", "true").strip().lower() != "false"
    try:
        with open(lua_path, "r", encoding="utf-8", errors="replace") as f:
            lua = f.read()
    except OSError as exc:
        raise ValueError("Could not read client.lua: %s" % exc)
    if "engineRequestModel" in lua:
        raise ValueError("Newmodels resources cannot be edited here yet.")

    entries = []
    for m in PACK_ENTRY_RE.finditer(lua):
        txd = _unescape_lua(m.group(2))
        dff = _unescape_lua(m.group(3))
        col = _unescape_lua(m.group(4)) if m.group(4) else ""
        entries.append({
            "id": m.group(1), "txd": txd, "dff": dff, "col": col,
            "txd_path": os.path.join(folder, txd),
            "dff_path": os.path.join(folder, dff),
            "col_path": os.path.join(folder, col) if col else "",
        })
    if not entries:
        m = re.search(r"local\s+modelID\s*=\s*(\d+)", lua)
        txd = re.search(r"engineLoadTXD\(\s*['\"]([^'\"]+)['\"]", lua)
        dff = re.search(r"engineLoadDFF\(\s*['\"]([^'\"]+)['\"]", lua)
        col = re.search(r"engineLoadCOL\(\s*['\"]([^'\"]+)['\"]", lua)
        if m and txd and dff:
            txd_name = _unescape_lua(txd.group(1))
            dff_name = _unescape_lua(dff.group(1))
            col_name = _unescape_lua(col.group(1)) if col else ""
            entries.append({
                "id": m.group(1), "txd": txd_name, "dff": dff_name, "col": col_name,
                "txd_path": os.path.join(folder, txd_name),
                "dff_path": os.path.join(folder, dff_name),
                "col_path": os.path.join(folder, col_name) if col_name else "",
            })
        else:
            raise ValueError("No model entries found in client.lua.")
    return {"author": author, "name": mod_name, "cache": cache,
            "folder": folder, "entries": entries}


# ---------------------------------------------------------------------------
# Handling converter logic
# ---------------------------------------------------------------------------
DRIVE_TYPES = {0: "fwd", 1: "rwd", 2: "4wd"}
ENGINE_TYPES = {0: "petrol", 1: "diesel", 2: "electric"}

NUMERIC_FIELDS = (
    ("mass", 1, "mass"),
    ("turnMass", 2, "turnMass"),
    ("dragCoeff", 3, "dragCoeff"),
    ("percentSubmerged", 7, "percentSubmerged"),
    ("tractionMultiplier", 8, "tractionMultiplier"),
    ("tractionLoss", 9, "tractionLoss"),
    ("tractionBias", 10, "tractionBias"),
    ("numberOfGears", 11, "numberOfGears"),
    ("maxVelocity", 12, "maxVelocity"),
    ("engineAcceleration", 13, "engineAcceleration"),
    ("brakeDeceleration", 16, "brakeDeceleration"),
    ("brakeBias", 17, "brakeBias"),
    ("steeringLock", 19, "steeringLock"),
    ("suspensionForceLevel", 20, "suspensionForceLevel"),
    ("suspensionDamping", 21, "suspensionDamping"),
    ("suspensionHighSpeedDamping", 22, "suspensionHighSpeedDamping"),
    ("suspensionUpperLimit", 23, "suspensionUpperLimit"),
    ("suspensionLowerLimit", 24, "suspensionLowerLimit"),
    ("suspensionFrontRearBias", 25, "suspensionFrontRearBias"),
    ("suspensionAntiRollForce", 26, "suspensionAntiRollForce"),
)

HANDLING_SAMPLE = (
    "INFERNUS 1400.0 3000.0 0.8 0.0 0.0 -0.2 70 0.85 1.0 0.5 5 200.0 "
    "0.8 1 0 2 0.2 0 30.0 0.85 0.05 0.2 0.15 -0.25 0.05 0.01 0.0 0.0 0.0")


def parse_handling_line(line):
    text = (line or "").strip()
    if not text or text.startswith(";"):
        raise ValueError("Paste a handling.cfg line.")
    tokens = [t for t in re.split(r"[,\s]+", text) if t]
    if len(tokens) < 27:
        raise ValueError("Not enough values. Paste one full handling.cfg line "
                         "(%d values found)." % max(0, len(tokens) - 1))
    try:
        nums = [float(x) for x in tokens[1:]]
    except ValueError:
        raise ValueError("All values after the model name must be numbers.")
    data = {"name": tokens[0]}
    for key, idx, _prop in NUMERIC_FIELDS:
        if idx - 1 < len(nums):
            data[key] = nums[idx - 1]
    data["centerOfMassX"] = nums[3]
    data["centerOfMassY"] = nums[4]
    data["centerOfMassZ"] = nums[5]
    data["abs"] = nums[17] >= 1.0
    data["driveTypeRaw"] = int(nums[13])
    data["engineTypeRaw"] = int(nums[14])
    return data


def _num(value):
    value = float(value)
    if value == int(value):
        return str(int(value))
    return ("%.4f" % value).rstrip("0").rstrip(".")


def render_handling_lua(data, model_id=411):
    model_id = int(model_id) if str(model_id).strip().isdigit() else 411
    lines = [
        "local modelID = %d" % model_id,
        "",
        "local handling = {",
    ]
    for _key, _idx, prop in NUMERIC_FIELDS:
        key = {"suspensionAntiRollForce": "suspensionAntiRollForce"}.get(prop, prop)
        if key in data:
            lines.append('    ["%s"] = %s,' % (prop, _num(data[key])))
    lines.append('    ["centerOfMass"] = { %s, %s, %s },' % (
        _num(data["centerOfMassX"]), _num(data["centerOfMassY"]),
        _num(data["centerOfMassZ"])))
    drive = DRIVE_TYPES.get(data["driveTypeRaw"], "rwd")
    engine = ENGINE_TYPES.get(data["engineTypeRaw"], "petrol")
    lines.append('    ["driveType"] = "%s",' % drive)
    lines.append('    ["engineType"] = "%s",' % engine)
    lines.append('    ["abs"] = %s,' % ("true" if data["abs"] else "false"))
    lines += [
        "}",
        "",
        "for property, value in pairs(handling) do",
        "    setVehicleHandling(modelID, property, value)",
        "end",
        "",
    ]
    return "\n".join(lines)


def stats_rows(data):
    drive = DRIVE_TYPES.get(data["driveTypeRaw"], "?")
    engine = ENGINE_TYPES.get(data["engineTypeRaw"], "?")
    return [
        ("Model", data["name"]),
        ("Mass", "%s kg" % _num(data["mass"])),
        ("Drag", _num(data["dragCoeff"])),
        ("Max Speed", "%s km/h" % _num(data["maxVelocity"])),
        ("Drive Type", drive.upper()),
        ("Gears", _num(data["numberOfGears"])),
        ("Turn Mass", _num(data["turnMass"])),
        ("Acceleration", _num(data["engineAcceleration"])),
        ("Brake Decel", _num(data["brakeDeceleration"])),
        ("Steering Lock", _num(data["steeringLock"])),
        ("ABS", "Yes" if data["abs"] else "No"),
        ("Engine Type", engine),
        ("Suspension Force", _num(data["suspensionForceLevel"])),
        ("Anti-Roll", _num(data["suspensionAntiRollForce"])),
    ]


# ---------------------------------------------------------------------------
# TXD parsing / decoding (returns raw RGBA bytes; no Pillow needed)
# ---------------------------------------------------------------------------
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


def decode_texture_rgba(tex):
    """Decode a texture dict to (width, height, RGBA bytes) or None."""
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
        return (w, h, bytes(out))
    if tex["d3d"] in (21, 22) or tex["depth"] == 32:
        if len(data) < w * h * 4:
            return None
        src = data[:w * h * 4]
        out = bytearray(w * h * 4)
        out[0::4] = src[2::4]
        out[1::4] = src[1::4]
        out[2::4] = src[0::4]
        out[3::4] = src[3::4]
        return (w, h, bytes(out))
    if tex["depth"] == 16 or tex["d3d"] in (23, 24, 25, 26):
        if len(data) < w * h * 2:
            return None
        out = bytearray(w * h * 4)
        d3d = tex["d3d"]
        for i in range(w * h):
            c = struct.unpack_from("<H", data, i * 2)[0]
            if d3d == 23:
                r = ((c >> 11) & 0x1F) * 255 // 31
                g = ((c >> 5) & 0x3F) * 255 // 63
                b = (c & 0x1F) * 255 // 31
                a = 255
            elif d3d in (24, 25):
                r = ((c >> 10) & 0x1F) * 255 // 31
                g = ((c >> 5) & 0x1F) * 255 // 31
                b = (c & 0x1F) * 255 // 31
                a = 255 if d3d == 24 else (((c >> 15) & 1) * 255)
            elif d3d == 26:
                r = ((c >> 8) & 0xF) * 17
                g = ((c >> 4) & 0xF) * 17
                b = (c & 0xF) * 17
                a = ((c >> 12) & 0xF) * 17
            else:
                r = ((c >> 11) & 0x1F) * 255 // 31
                g = ((c >> 5) & 0x3F) * 255 // 63
                b = (c & 0x1F) * 255 // 31
                a = 255
            out[i * 4] = r
            out[i * 4 + 1] = g
            out[i * 4 + 2] = b
            out[i * 4 + 3] = a
        return (w, h, bytes(out))
    return None


# ---------------------------------------------------------------------------
# GitHub Issues report helper
# ---------------------------------------------------------------------------
GITHUB_ISSUES_URL = "https://github.com/%s/issues/new" % DEFAULT_REPO
REPORT_MAX_BODY_CHARS = 6000
REPORT_MAX_FILE_BYTES = 25 * 1024 * 1024


def issues_url(repo=None):
    """Return the GitHub new-issue page for repo (owner/name)."""
    name = (repo or "").strip().strip("/") or DEFAULT_REPO
    if name.lower() == "homeless-sasquatch69/vehiclemodbuilder":
        name = DEFAULT_REPO
    return "https://github.com/%s/issues/new" % name


def build_github_issue_url(subject, description="", contact="", files=None,
                           app_version=APP_VERSION, build_mode="", os_version="",
                           edition="Full", repo=None):
    files = list(files or [])
    lines = ["## What happened", description.strip() or "(none)", ""]
    lines += ["## Contact", contact.strip() or "(none)", ""]
    lines.append("_Note: GitHub issues are public. Do not share private info "
                 "like emails or passwords._")
    lines.append("")
    lines += ["## App Info",
              "- App version: %s" % app_version,
              "- Edition: %s" % (edition or "Full"),
              "- Build mode: %s" % (build_mode or "unknown"),
              "- OS: %s" % (os_version or "unknown"),
              ""]
    if files:
        lines.append("## Attached files")
        for path in files:
            lines.append("- %s" % os.path.basename(path))
        lines.append("")
        lines.append("_Please drag and drop these files into this issue box "
                     "before submitting._")
        lines.append("")
    body = "\n".join(lines).rstrip() + "\n"
    full_body = body
    truncated = False
    if len(body) > REPORT_MAX_BODY_CHARS:
        truncated = True
        suffix = ("\n\n_[Report text truncated to fit the browser URL. "
                  "Full text copied to clipboard.]_\n")
        limit = REPORT_MAX_BODY_CHARS - len(suffix)
        cut = body[:limit]
        idx = cut.rfind("\n")
        if idx >= limit // 2:
            cut = cut[:idx]
        body = cut.rstrip() + suffix
    title = (subject or "").strip() or "Bug report"
    query = "title=%s&body=%s" % (
        urllib.parse.quote(title, safe=""),
        urllib.parse.quote(body, safe=""))
    url = issues_url(repo) + "?" + query
    return url, full_body, truncated

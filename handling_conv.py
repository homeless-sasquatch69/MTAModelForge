"""Handling converter: handling.cfg line -> readable stats + handling.lua."""

import re
import tkinter as tk

DRIVE_TYPES = {0: "fwd", 1: "rwd", 2: "4wd"}
ENGINE_TYPES = {0: "petrol", 1: "diesel", 2: "electric"}

# key -> (token index after the model name, output property name in MTA)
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

SAMPLE = ("INFERNUS 1400.0 3000.0 0.8 0.0 0.0 -0.2 70 0.85 1.0 0.5 5 200.0 "
          "0.8 1 0 2 0.2 0 30.0 0.85 0.05 0.2 0.15 -0.25 0.05 0.01 0.0 0.0 0.0")


def parse_handling_line(line):
    """Parse one handling.cfg line into a dict of values."""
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
    """Build handling.lua text using setVehicleHandling."""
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
    """Human readable (label, value) rows for the right pane."""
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


class HandlingView:
    def __init__(self, ui, parent):
        self.ui = ui
        self.parent = parent
        self.lua_text = ""
        c = ui.theme
        self.c = c
        parent.rowconfigure(1, weight=1)
        parent.columnconfigure(0, weight=1)

        head = tk.Frame(parent, bg=c["BG"])
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 8))
        tk.Label(head, text="Handling", bg=c["BG"], fg=c["TEXT"],
                 font=(c["FONT_BOLD"], 16)).pack(side="left")
        tk.Label(head, text="handling.cfg line → readable stats + handling.lua",
                 bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
            side="left", padx=(12, 0), pady=(4, 0))

        cols = tk.Frame(parent, bg=c["BG"])
        cols.grid(row=1, column=0, sticky="nsew", padx=22, pady=(0, 10))
        cols.rowconfigure(0, weight=1)
        cols.columnconfigure(0, weight=1)
        cols.columnconfigure(1, weight=1)

        # Left: paste box
        c1, b1 = ui._card(cols, "HANDLING.CFG LINE", "paste one line")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        tk.Label(b1, text="Paste a raw GTA:SA handling.cfg line (or type it).",
                 bg=c["PANEL"], fg=c["DIM"], font=(c["FONT"], 9),
                 anchor="w").pack(fill="x", pady=(0, 6))
        self.text = tk.Text(b1, bg=c["FIELD"], fg=c["TEXT"],
                            insertbackground=c["ACCENT"], relief="flat",
                            highlightthickness=1, highlightbackground=c["BORDER"],
                            font=("Consolas", 9), wrap="word", height=12,
                            undo=True)
        self.text.pack(fill="both", expand=True)
        self.text.bind("<KeyRelease>", lambda _e: self._update())
        self.text.bind("<<Paste>>", lambda _e: self.parent.after(30, self._update))
        self.text.bind("<<Cut>>", lambda _e: self.parent.after(30, self._update))
        row = tk.Frame(b1, bg=c["PANEL"])
        row.pack(fill="x", pady=(8, 0))
        ui._btn(row, "Paste sample", self._sample, kind="ghost", padx=10, pady=5,
                font=(c["FONT"], 8)).pack(side="left")
        ui._btn(row, "Clear", self._clear, kind="ghost", padx=10, pady=5,
                font=(c["FONT"], 8)).pack(side="left", padx=(6, 0))

        # Right: stats + lua
        right = tk.Frame(cols, bg=c["BG"])
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=0)
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        c2, b2 = ui._card(right, "PARSED STATS", "main values")
        c2.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.stats_holder = tk.Frame(b2, bg=c["PANEL"])
        self.stats_holder.pack(fill="x")
        self.stats_hint = tk.Label(b2, text="Paste a handling.cfg line to see its stats.",
                                   bg=c["PANEL"], fg=c["DIM"], font=(c["FONT"], 9),
                                   anchor="w")
        self.stats_hint.pack(fill="x")

        c3, b3 = ui._card(right, "HANDLING.LUA", "setVehicleHandling")
        c3.grid(row=1, column=0, sticky="nsew")
        top = tk.Frame(b3, bg=c["PANEL"])
        top.pack(fill="x", pady=(0, 6))
        tk.Label(top, text="Model ID", bg=c["PANEL"], fg=c["DIM"],
                 font=(c["FONT"], 9)).pack(side="left")
        self.model_var = tk.StringVar(value="411")
        tk.Entry(top, textvariable=self.model_var, width=8, bg=c["FIELD"],
                 fg=c["TEXT"], insertbackground=c["ACCENT"], relief="flat",
                 highlightthickness=1, highlightbackground=c["BORDER"],
                 font=(c["FONT"], 9)).pack(side="left", padx=(8, 10))
        self.copy_btn = ui._btn(top, "Copy Lua", self._copy, kind="outline",
                                padx=10, pady=5, font=(c["FONT"], 8))
        self.copy_btn.pack(side="right")
        self.model_var.trace_add("write", lambda *_a: self._update())
        lua_wrap = tk.Frame(b3, bg=c["BORDER"])
        lua_wrap.pack(fill="both", expand=True)
        self.lua_text_widget = tk.Text(lua_wrap, bg=c["FIELD"], fg=c["TEXT"],
                                       relief="flat", highlightthickness=0,
                                       font=("Consolas", 9), wrap="none",
                                       height=10)
        self.lua_text_widget.pack(fill="both", expand=True, padx=1, pady=1)
        self.lua_text_widget.configure(state="disabled")
        self.copy_info = tk.Label(b3, text="", bg=c["PANEL"], fg=c["GREEN"],
                                  font=(c["FONT"], 8), anchor="w")
        self.copy_info.pack(fill="x", pady=(4, 0))

    def _sample(self):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", SAMPLE)
        self._update()

    def _clear(self):
        self.text.delete("1.0", "end")
        self._update()

    def _copy(self):
        if not self.lua_text:
            return
        try:
            self.ui.root.clipboard_clear()
            self.ui.root.clipboard_append(self.lua_text)
            self.copy_info.configure(text="Copied handling.lua to the clipboard.")
        except tk.TclError:
            pass

    def _update(self):
        c = self.c
        raw = self.text.get("1.0", "end")
        for w in self.stats_holder.winfo_children():
            w.destroy()
        try:
            data = parse_handling_line(raw)
        except ValueError as exc:
            self.stats_hint.configure(text=str(exc))
            self.lua_text = ""
            self._set_lua("")
            return
        except Exception:
            self.stats_hint.configure(
                text="Could not read the handling line. Paste one full handling.cfg line.")
            self.lua_text = ""
            self._set_lua("")
            return
        self.stats_hint.configure(text="")
        rows = stats_rows(data)
        for r, (label, value) in enumerate(rows):
            tk.Label(self.stats_holder, text=label, bg=c["PANEL"], fg=c["DIM"],
                     font=(c["FONT"], 9), anchor="w").grid(
                row=r // 2, column=(r % 2) * 2, sticky="w", padx=(0, 6), pady=1)
            tk.Label(self.stats_holder, text=value, bg=c["PANEL"], fg=c["TEXT"],
                     font=(c["FONT_BOLD"], 9), anchor="w").grid(
                row=r // 2, column=(r % 2) * 2 + 1, sticky="w", padx=(0, 18), pady=1)
        mid = self.model_var.get().strip()
        self.lua_text = render_handling_lua(data, mid)
        self._set_lua(self.lua_text)

    def _set_lua(self, text):
        self.lua_text_widget.configure(state="normal")
        self.lua_text_widget.delete("1.0", "end")
        self.lua_text_widget.insert("1.0", text)
        self.lua_text_widget.configure(state="disabled")
        try:
            self.copy_info.configure(text="")
        except tk.TclError:
            pass

"""Resources view: open and edit an existing MTA resource folder."""

import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import xml.etree.ElementTree as ET

import models_data as md
from pack_builder import save_pack

APP_TITLE_SAFE = "MTA Model Forge"
RESOURCE_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")

PACK_ENTRY_RE = re.compile(
    r"id\s*=\s*(\d+)\s*,\s*txd\s*=\s*'((?:[^'\\]|\\.)*)'\s*,\s*dff\s*=\s*'((?:[^'\\]|\\.)*)'"
    r"(?:\s*,\s*col\s*=\s*'((?:[^'\\]|\\.)*)')?")


def _unescape_lua(text):
    return re.sub(r"\\(.)", r"\1", text or "")


def parse_resource(folder):
    """Read meta.xml and client.lua of an MTA resource folder."""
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


class ResourceEditorView:
    def __init__(self, ui, parent):
        self.ui = ui
        self.parent = parent
        self.data = None
        self.entries = []
        c = ui.theme
        self.c = c
        parent.rowconfigure(2, weight=1)
        parent.columnconfigure(0, weight=1)

        head = tk.Frame(parent, bg=c["BG"])
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 8))
        tk.Label(head, text="Resources", bg=c["BG"], fg=c["TEXT"],
                 font=(c["FONT_BOLD"], 16)).pack(side="left")
        tk.Label(head, text="Open and edit an existing MTA resource folder",
                 bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
            side="left", padx=(12, 0), pady=(4, 0))

        bar = tk.Frame(parent, bg=c["BG"])
        bar.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 8))
        self.folder_var = tk.StringVar(value="No resource folder open")
        tk.Label(bar, textvariable=self.folder_var, bg=c["BG"], fg=c["DIM"],
                 font=(c["FONT"], 9), anchor="w").pack(side="left", fill="x", expand=True)
        self.info_var = tk.StringVar(value="")
        tk.Label(bar, textvariable=self.info_var, bg=c["BG"], fg=c["ACCENT"],
                 font=(c["FONT_BOLD"], 9)).pack(side="left", padx=(10, 10))
        ui._btn(bar, "Open Resource Folder", self._browse, kind="outline",
                padx=12, pady=6, font=(c["FONT"], 9), image=ui._icon("browse"),
                compound="left").pack(side="right")

        wrap = tk.Frame(parent, bg=c["BG"])
        wrap.grid(row=2, column=0, sticky="nsew", padx=22)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(wrap, bg=c["BG"], highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.canvas.configure(yscrollcommand=sb.set)
        self.rows_frame = tk.Frame(self.canvas, bg=c["BG"])
        self._win = self.canvas.create_window((0, 0), window=self.rows_frame,
                                              anchor="nw")
        self.rows_frame.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self._win, width=e.width))

        foot = tk.Frame(parent, bg=c["BG"])
        foot.grid(row=3, column=0, sticky="ew", padx=22, pady=(8, 10))
        self.status_var = tk.StringVar(
            value="Open a resource folder to edit its models.")
        tk.Label(foot, textvariable=self.status_var, bg=c["BG"], fg=c["DIM"],
                 font=(c["FONT"], 9), anchor="w").pack(side="left", fill="x", expand=True)
        ui._btn(foot, "Add Entry", self._add_entry, kind="ghost", padx=12, pady=6,
                font=(c["FONT"], 9)).pack(side="right", padx=(8, 0))
        ui._btn(foot, "SAVE RESOURCE", self._save, kind="primary", padx=16, pady=7,
                font=(c["FONT_BOLD"], 10), image=ui._icon("save"),
                compound="left").pack(side="right")

        self._render_rows()

    def _browse(self):
        folder = filedialog.askdirectory(
            parent=self.ui.root, title="Choose the MTA resource folder",
            initialdir=os.path.expanduser("~/Desktop"), mustexist=True)
        if folder:
            self.load(folder)

    def load(self, folder):
        try:
            data = parse_resource(folder)
        except Exception as exc:
            self.data = None
            self.folder_var.set(folder or "No resource folder open")
            self.info_var.set("Could not open resource: %s" % exc)
            self.entries = []
            self._render_rows()
            return
        self.data = data
        self.folder_var.set(folder)
        self.info_var.set("Author: %s  ·  %d model(s)  ·  cache %s" % (
            data["author"] or "(none)", len(data["entries"]),
            "off" if not data["cache"] else "on"))
        self.entries = [self._make_entry(e) for e in data["entries"]]
        self._render_rows()
        self.status_var.set("Loaded: %s" % folder)

    def _make_entry(self, e):
        txd = e.get("txd_path", "")
        dff = e.get("dff_path", "")
        col = e.get("col_path", "")
        return {
            "id_var": tk.StringVar(value=str(e.get("id", ""))),
            "txd_path": txd, "dff_path": dff, "col_path": col,
            "txd_var": tk.StringVar(value=os.path.basename(txd) if txd else "No TXD"),
            "dff_var": tk.StringVar(value=os.path.basename(dff) if dff else "No DFF"),
            "col_var": tk.StringVar(value=os.path.basename(col) if col else "No COL"),
        }

    def _render_rows(self):
        c = self.c
        for w in self.rows_frame.winfo_children():
            w.destroy()
        if self.data is None:
            tk.Label(self.rows_frame,
                     text="No resource open. Click Open Resource Folder.",
                     bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
                anchor="w", pady=16, padx=4)
            return
        if not self.entries:
            tk.Label(self.rows_frame, text="No models in this resource. Click Add Entry.",
                     bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
                anchor="w", pady=16, padx=4)
            return
        for entry in self.entries:
            frame = tk.Frame(self.rows_frame, bg=c["PANEL"], highlightthickness=1,
                             highlightbackground=c["BORDER"])
            frame.pack(fill="x", pady=3)
            tk.Label(frame, text="Model ID", bg=c["PANEL"], fg=c["DIM"],
                     font=(c["FONT"], 9)).pack(side="left", padx=(10, 6), pady=6)
            tk.Entry(frame, textvariable=entry["id_var"], width=8, bg=c["FIELD"],
                     fg=c["TEXT"], insertbackground=c["ACCENT"], relief="flat",
                     highlightthickness=1, highlightbackground=c["BORDER"],
                     font=(c["FONT"], 9)).pack(side="left", pady=5)
            for kind, label in (("txd", "TXD"), ("dff", "DFF"), ("col", "COL")):
                tk.Label(frame, text=label, bg=c["PANEL"], fg=c["ACCENT"],
                         font=(c["FONT_BOLD"], 9)).pack(side="left", padx=(14, 4))
                tk.Label(frame, textvariable=entry[kind + "_var"], bg=c["PANEL"],
                         fg=c["TEXT"], font=(c["FONT"], 9), width=20,
                         anchor="w").pack(side="left")
                tk.Button(frame, text="Swap", command=lambda e=entry, k=kind: self._swap(e, k),
                          bg="#182331", fg=c["TEXT"], activebackground="#22303f",
                          activeforeground=c["TEXT"], relief="flat", bd=0,
                          highlightthickness=0, cursor="hand2",
                          font=(c["FONT"], 8), padx=8, pady=4).pack(side="left", padx=(4, 0))
            tk.Button(frame, text="Remove", command=lambda e=entry: self._remove(e),
                      bg="#182331", fg=c["TEXT"], activebackground="#22303f",
                      activeforeground=c["TEXT"], relief="flat", bd=0,
                      highlightthickness=0, cursor="hand2", font=(c["FONT"], 8),
                      padx=8, pady=4).pack(side="right", padx=8)

    def _swap(self, entry, kind):
        if kind == "txd":
            title, types = "Choose the TXD file", [("TXD files", "*.txd"), ("All files", "*.*")]
        elif kind == "dff":
            title, types = "Choose the DFF file", [("DFF files", "*.dff"), ("All files", "*.*")]
        else:
            title, types = "Choose the COL file", [("COL files", "*.col"), ("All files", "*.*")]
        start = self.data["folder"] if self.data else os.path.expanduser("~/Desktop")
        path = filedialog.askopenfilename(parent=self.ui.root, title=title,
                                          initialdir=start, filetypes=types)
        if not path:
            return
        entry[kind + "_path"] = path
        entry[kind + "_var"].set(os.path.basename(path))
        self.status_var.set("Changed %s file for model ID %s. Save to apply." % (
            kind.upper(), entry["id_var"].get() or "?"))

    def _add_entry(self):
        if self.data is None:
            messagebox.showinfo(APP_TITLE_SAFE, "Open a resource folder first.",
                                parent=self.ui.root)
            return
        self.entries.append(self._make_entry({}))
        self._render_rows()
        self.status_var.set("Added an entry. Set its model ID and pick TXD / DFF files.")

    def _remove(self, entry):
        if entry in self.entries:
            self.entries.remove(entry)
        self._render_rows()

    def _save(self):
        if self.data is None:
            messagebox.showinfo(APP_TITLE_SAFE, "Open a resource folder first.",
                                parent=self.ui.root)
            return
        folder = self.data["folder"]
        out = []
        problems = []
        for i, e in enumerate(self.entries, start=1):
            txt = (e["id_var"].get() or "").strip()
            if not (txt.isdigit() and md.CUSTOM_ID_MIN <= int(txt) <= md.CUSTOM_ID_MAX):
                problems.append("Row %d: model ID is not valid." % i)
                continue
            if not e["txd_path"] or not os.path.isfile(e["txd_path"]):
                problems.append("Row %d: TXD file is missing." % i)
                continue
            if not e["dff_path"] or not os.path.isfile(e["dff_path"]):
                problems.append("Row %d: DFF file is missing." % i)
                continue
            col = e["col_path"] if e["col_path"] and os.path.isfile(e["col_path"]) else ""
            out.append({
                "id": int(txt),
                "txd": os.path.basename(e["txd_path"]),
                "dff": os.path.basename(e["dff_path"]),
                "col": os.path.basename(col) if col else "",
                "txd_path": e["txd_path"],
                "dff_path": e["dff_path"],
                "col_path": col,
            })
        if problems:
            messagebox.showwarning(APP_TITLE_SAFE, "\n".join(problems[:8]),
                                   parent=self.ui.root)
            return
        if not out:
            messagebox.showwarning(APP_TITLE_SAFE, "Add at least one model entry.",
                                   parent=self.ui.root)
            return
        try:
            save_pack(folder, self.data["author"], self.data["name"], out,
                      cache=self.data["cache"])
        except Exception as exc:
            messagebox.showerror(APP_TITLE_SAFE,
                                 "Could not save the resource:\n%s" % exc,
                                 parent=self.ui.root)
            return
        self.load(folder)
        self.status_var.set("Saved: %s (%d models)" % (folder, len(out)))
        self.ui._show_toast(os.path.basename(os.path.normpath(folder)), folder)

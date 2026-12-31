"""Pack Builder: build one MTA resource from many TXD / DFF pairs."""

import os
import re
import shutil
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import models_data as md
import dff_view

RESOURCE_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def xml_escape(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def lua_escape(text):
    return str(text).replace("\\", "\\\\").replace("'", "\\'")


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def match_model(stem):
    """Match a file stem to a model name. Returns (id, name, category) or None."""
    key = _norm(stem)
    if not key:
        return None
    for cat, items in md.CATEGORY_LISTS.items():
        for vid, name in items:
            if _norm(name) == key:
                return vid, name, cat
    return None


def group_files(paths):
    """Group TXD / DFF / COL paths by file name stem."""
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
    """Write a pack resource folder. Entries need id, txd/dff/col names and paths."""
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


class PackBuilderView:
    def __init__(self, ui, parent):
        self.ui = ui
        self.parent = parent
        self.rows = []
        c = ui.theme
        self.c = c
        parent.rowconfigure(4, weight=1)
        parent.columnconfigure(0, weight=1)

        head = tk.Frame(parent, bg=c["BG"])
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 8))
        tk.Label(head, text="Pack Builder", bg=c["BG"], fg=c["TEXT"],
                 font=(c["FONT_BOLD"], 16)).pack(side="left")
        tk.Label(head, text="Build one resource from many TXD / DFF pairs",
                 bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
            side="left", padx=(12, 0), pady=(4, 0))

        bar = tk.Frame(parent, bg=c["BG"])
        bar.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 8))
        ui._btn(bar, "Add Files", self._browse, kind="outline", padx=12, pady=6,
                font=(c["FONT"], 9), image=ui._icon("browse"),
                compound="left").pack(side="left")
        ui._btn(bar, "Clear", self._clear, kind="ghost", padx=12, pady=6,
                font=(c["FONT"], 9)).pack(side="left", padx=(8, 0))
        tk.Label(bar, text="Pack name (required)", bg=c["BG"], fg=c["DIM"],
                 font=(c["FONT"], 9)).pack(side="left", padx=(16, 6))
        self.name_var = tk.StringVar()
        tk.Entry(bar, textvariable=self.name_var, width=24, bg=c["FIELD"],
                 fg=c["TEXT"], insertbackground=c["ACCENT"], relief="flat",
                 highlightthickness=1, highlightbackground=c["BORDER"],
                 font=(c["FONT"], 10)).pack(side="left")
        self.build_btn = ui._btn(bar, "BUILD PACK", self._build, kind="primary",
                                 padx=16, pady=7, font=(c["FONT_BOLD"], 10),
                                 image=ui._icon("save"), compound="left")
        self.build_btn.pack(side="right")

        dnd = ui._dnd_available()
        drop = tk.Frame(parent, bg=c["FIELD"], highlightthickness=1,
                        highlightbackground=c["ACCENT"] if dnd else c["BORDER"])
        drop.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 8))
        tk.Label(drop,
                 text="Drop many TXD, DFF and COL files here" if dnd
                 else "Add many TXD, DFF and COL files (pairs group by file name)",
                 bg=c["FIELD"], fg=c["TEXT"], font=(c["FONT_BOLD"], 9)).pack(
            anchor="w", padx=12, pady=(8, 0))
        tk.Label(drop,
                 text="Pairs with the same file name go into one row." if dnd
                 else "Drag and drop needs the optional tkinterdnd2 package. Use Add Files.",
                 bg=c["FIELD"], fg=c["DIM"], font=(c["FONT"], 8)).pack(
            anchor="w", padx=12, pady=(1, 8))
        if dnd:
            ui._register_drop_handler(drop, self._on_drop)

        header = tk.Frame(parent, bg=c["BG"])
        header.grid(row=3, column=0, sticky="ew", padx=22, pady=(0, 2))
        for text, width in (("Use", 4), ("Model ID", 9), ("Name", 16),
                            ("TXD", 24), ("DFF", 24), ("Warning", 18)):
            tk.Label(header, text=text, bg=c["BG"], fg=c["DIM"],
                     font=(c["FONT_BOLD"], 9), width=width, anchor="w").pack(side="left")

        wrap = tk.Frame(parent, bg=c["BG"])
        wrap.grid(row=4, column=0, sticky="nsew", padx=22)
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

        self.status_var = tk.StringVar(
            value="Add TXD / DFF pairs, set a model ID for each row, then Build Pack.")
        tk.Label(parent, textvariable=self.status_var, bg=c["BG"], fg=c["DIM"],
                 font=(c["FONT"], 9), anchor="w").grid(
            row=5, column=0, sticky="ew", padx=24, pady=(6, 8))
        self._render_rows()

    # ---------------- files ----------------
    def _browse(self):
        paths = filedialog.askopenfilenames(
            parent=self.ui.root, title="Add TXD, DFF and COL files",
            filetypes=[("MTA model files", "*.txd *.dff *.col"),
                       ("TXD files", "*.txd"), ("DFF files", "*.dff"),
                       ("COL files", "*.col"), ("All files", "*.*")])
        self._add_paths(paths)

    def _on_drop(self, event):
        data = getattr(event, "data", "") or ""
        try:
            paths = list(self.ui.root.tk.splitlist(data))
        except Exception:
            paths = data.split()
        self._add_paths(paths)

    def _add_paths(self, paths):
        groups = group_files(paths)
        existing = {row["stem"].lower(): row for row in self.rows}
        added = 0
        for g in groups:
            row = existing.get(g["stem"].lower())
            if row is None:
                row = self._make_row(g)
                self.rows.append(row)
                existing[g["stem"].lower()] = row
                added += 1
            else:
                if g["txd_path"]:
                    row["txd_path"] = g["txd_path"]
                if g["dff_path"]:
                    row["dff_path"] = g["dff_path"]
                if g["col_path"]:
                    row["col_path"] = g["col_path"]
        self._render_rows()
        if added or groups:
            self.status_var.set("%d rows in the queue." % len(self.rows))

    def _make_row(self, g):
        match = match_model(g["stem"])
        mid = str(match[0]) if match else ""
        return {
            "stem": g["stem"],
            "txd_path": g.get("txd_path", ""),
            "dff_path": g.get("dff_path", ""),
            "col_path": g.get("col_path", ""),
            "model_name": match[1] if match else "",
            "enabled_var": tk.BooleanVar(value=True),
            "id_var": tk.StringVar(value=mid),
        }

    def _clear(self):
        self.rows = []
        self._render_rows()
        self.status_var.set("Queue cleared.")

    def _remove(self, row):
        if row in self.rows:
            self.rows.remove(row)
        self._render_rows()

    # ---------------- queue rendering ----------------
    def _warnings(self, row):
        msgs = []
        if not row["txd_path"]:
            msgs.append("Missing TXD")
        if not row["dff_path"]:
            msgs.append("Missing DFF")
        if (row["txd_path"] and os.path.isfile(row["txd_path"]) and
                os.path.getsize(row["txd_path"]) > 10 * 1024 * 1024):
            msgs.append("TXD > 10 MB")
        txt = (row["id_var"].get() or "").strip()
        if not (txt.isdigit() and md.CUSTOM_ID_MIN <= int(txt) <= md.CUSTOM_ID_MAX):
            msgs.append("Set model ID")
        return msgs

    def _render_rows(self):
        c = self.c
        for w in self.rows_frame.winfo_children():
            w.destroy()
        if not self.rows:
            tk.Label(self.rows_frame, text="No files in the queue yet. Click Add Files.",
                     bg=c["BG"], fg=c["DIM"], font=(c["FONT"], 10)).pack(
                anchor="w", pady=16, padx=4)
            return
        for row in self.rows:
            frame = tk.Frame(self.rows_frame, bg=c["PANEL"], highlightthickness=1,
                             highlightbackground=c["BORDER"])
            frame.pack(fill="x", pady=3)
            tk.Checkbutton(frame, variable=row["enabled_var"], bg=c["PANEL"],
                           activebackground=c["PANEL"], selectcolor=c["FIELD"],
                           highlightthickness=0, bd=0, cursor="hand2").pack(
                side="left", padx=(8, 2), pady=5)
            id_entry = tk.Entry(frame, textvariable=row["id_var"], width=8,
                                bg=c["FIELD"], fg=c["TEXT"],
                                insertbackground=c["ACCENT"], relief="flat",
                                highlightthickness=1, highlightbackground=c["BORDER"],
                                font=(c["FONT"], 9))
            id_entry.pack(side="left", padx=(4, 8), pady=5)
            tk.Label(frame, text=row["model_name"] or "Custom", bg=c["PANEL"],
                     fg=c["TEXT"], font=(c["FONT"], 9), width=15, anchor="w").pack(
                side="left")

            def file_text(path):
                if not path:
                    return "—"
                name = os.path.basename(path)
                if len(name) > 18:
                    name = name[:15] + "..."
                try:
                    mb = os.path.getsize(path) / (1024 * 1024)
                    return "%s (%.1f MB)" % (name, mb)
                except OSError:
                    return name

            tk.Label(frame, text=file_text(row["txd_path"]), bg=c["PANEL"],
                     fg=c["TEXT"] if row["txd_path"] else c["RED"],
                     font=(c["FONT"], 9), width=23, anchor="w").pack(side="left")
            tk.Label(frame, text=file_text(row["dff_path"]), bg=c["PANEL"],
                     fg=c["TEXT"] if row["dff_path"] else c["RED"],
                     font=(c["FONT"], 9), width=23, anchor="w").pack(side="left")
            warn = tk.Label(frame, text="", bg=c["PANEL"], fg="#f59e0b",
                            font=(c["FONT"], 8), width=18, anchor="w",
                            justify="left")
            warn.pack(side="left")

            def refresh(w=warn, r=row):
                try:
                    w.configure(text=" · ".join(self._warnings(r)))
                except tk.TclError:
                    pass

            id_entry.bind("<KeyRelease>", lambda _e, f=refresh: f())
            id_entry.bind("<FocusOut>", lambda _e, f=refresh: f())
            refresh()
            tk.Button(frame, text="Remove", command=lambda r=row: self._remove(r),
                      bg="#182331", fg=c["TEXT"], activebackground="#22303f",
                      activeforeground=c["TEXT"], relief="flat", bd=0,
                      highlightthickness=0, cursor="hand2", font=(c["FONT"], 8),
                      padx=8, pady=4).pack(side="right", padx=8)

    # ---------------- build ----------------
    def _build(self):
        ui = self.ui
        c = self.c
        author = (ui.settings.get("author") or "").strip()
        if not author:
            messagebox.showinfo(APP_TITLE_SAFE,
                                "Set your author name once in Settings. It is saved for next time.",
                                parent=ui.root)
            ui._open_settings(required=True)
            author = (ui.settings.get("author") or "").strip()
            if not author:
                return
        mod_name = self.name_var.get().strip()
        if not mod_name:
            messagebox.showwarning(APP_TITLE_SAFE, "Write the pack name. It is required.",
                                   parent=ui.root)
            return
        entries = []
        problems = []
        for i, row in enumerate(self.rows, start=1):
            if not row["enabled_var"].get():
                continue
            txt = (row["id_var"].get() or "").strip()
            if not (txt.isdigit() and md.CUSTOM_ID_MIN <= int(txt) <= md.CUSTOM_ID_MAX):
                problems.append("Row %d (%s): model ID is not valid." % (i, row["stem"]))
                continue
            if not row["txd_path"] or not os.path.isfile(row["txd_path"]):
                problems.append("Row %d (%s): TXD file is missing." % (i, row["stem"]))
                continue
            if not row["dff_path"] or not os.path.isfile(row["dff_path"]):
                problems.append("Row %d (%s): DFF file is missing." % (i, row["stem"]))
                continue
            col_path = row["col_path"] if row["col_path"] and os.path.isfile(row["col_path"]) else ""
            entries.append({
                "id": int(txt),
                "txd": os.path.basename(row["txd_path"]),
                "dff": os.path.basename(row["dff_path"]),
                "col": os.path.basename(col_path) if col_path else "",
                "txd_path": row["txd_path"],
                "dff_path": row["dff_path"],
                "col_path": col_path,
            })
        if problems:
            messagebox.showwarning(APP_TITLE_SAFE, "\n".join(problems[:8]), parent=ui.root)
            return
        if not entries:
            messagebox.showwarning(APP_TITLE_SAFE,
                                   "Add at least one enabled row with a TXD and a DFF.",
                                   parent=ui.root)
            return

        default_res = re.sub(r"[^A-Za-z0-9_\-]+", "_", mod_name).strip("_") or "MyModelPack"
        res_name = ui._ask_resource_name(default_res)
        if res_name is None:
            return
        res_name = res_name.strip()
        while not RESOURCE_NAME_RE.match(res_name or ""):
            messagebox.showwarning(
                APP_TITLE_SAFE,
                "Resource name can use only letters, numbers, underscore (_) and hyphen (-). No spaces.",
                parent=ui.root)
            res_name = ui._ask_resource_name(default_res)
            if res_name is None:
                return
            res_name = res_name.strip()

        parent_dir = (ui.settings.get("output_dir") or "").strip()
        if not parent_dir or not os.path.isdir(parent_dir):
            parent_dir = filedialog.askdirectory(
                parent=ui.root,
                title="Choose the folder where the pack folder will be saved",
                initialdir=os.path.expanduser("~/Desktop"), mustexist=True)
            if not parent_dir:
                return
            ui.settings.set("output_dir", parent_dir)
            ui.settings.save()

        folder = os.path.join(parent_dir, res_name)
        if os.path.isdir(folder):
            if not messagebox.askyesno(
                    APP_TITLE_SAFE,
                    "The folder '%s' already exists in that place.\nOverwrite the files inside it?" % res_name,
                    parent=ui.root):
                return
        try:
            save_pack(folder, author, mod_name, entries, cache=True)
        except Exception as exc:
            messagebox.showerror(APP_TITLE_SAFE,
                                 "Could not build the pack:\n%s" % exc, parent=ui.root)
            return
        self.status_var.set("Saved: %s  (%d models)" % (folder, len(entries)))
        if ui.settings.get("open_after_save"):
            ui._open_folder(folder)
        ui._show_toast(res_name, folder)


APP_TITLE_SAFE = "MTA Model Forge"


# Keep the shown error text in the theme's danger colour when Tk allows it.
def _tk_warning_label(parent, text, c):
    return tk.Label(parent, text=text, bg=c["PANEL"], fg="#f59e0b",
                    font=(c["FONT"], 9), anchor="w", justify="left")

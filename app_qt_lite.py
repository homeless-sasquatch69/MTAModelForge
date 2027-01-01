"""MTA Model Forge Lite - lightweight PySide6 UI (v2.0.0).

Same model tools as MTA Model Forge, in a plain black window:
- Builder, Pack Builder, Resources, TXD Viewer, Handling, Report a Problem.
- No themes, no accent colors, no animations, no custom title bar, no icons
  and no bundled model thumbnails. Tabs are built only when you open them.
- Uses the same qt_backend.py logic, so output files are identical.

Run:  python app_qt_lite.py
"""
from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
import threading
import urllib.request
import webbrowser
import zipfile

from PySide6.QtCore import QObject, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import dff_view
import models_data as md
import qt_backend as qb
from qt_backend import APP_VERSION, Settings, parse_version

APP_TITLE = "MTA Model Forge Lite"

LITE_QSS = """
QWidget { background-color: #0a0a0a; color: #e4e4e4; font-family: "Segoe UI"; font-size: 13px; }
QTabWidget::pane { border: 1px solid #262626; top: -1px; }
QTabBar::tab { background: #111111; color: #9a9a9a; padding: 8px 14px;
               border: 1px solid #262626; border-bottom: none; }
QTabBar::tab:selected { background: #1c1c1c; color: #ffffff; }
QPushButton { background: #181818; border: 1px solid #333333; border-radius: 4px;
              padding: 6px 12px; }
QPushButton:hover { background: #242424; }
QPushButton:disabled { color: #666666; }
QPushButton#primary { background: #2f6fde; border-color: #2f6fde; color: #ffffff;
                      font-weight: 600; }
QPushButton#primary:hover { background: #3b7ceb; }
QLineEdit, QPlainTextEdit, QComboBox, QListWidget {
    background: #121212; border: 1px solid #2c2c2c; border-radius: 3px;
    padding: 5px 6px; selection-background-color: #2f6fde; selection-color: #ffffff; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView { background: #161616; border: 1px solid #2c2c2c;
                              selection-background-color: #2f6fde; }
QListWidget { outline: none; }
QListWidget::item { padding: 4px 5px; }
QListWidget::item:selected { background: #2f6fde; color: #ffffff; }
QScrollArea { border: none; background: #0a0a0a; }
QScrollArea > QWidget > QWidget { background: #0a0a0a; }
QLabel#heading { font-size: 18px; font-weight: 600; }
QLabel#section { font-size: 11px; font-weight: 700; color: #9a9a9a; letter-spacing: 1px; }
QLabel#dim { color: #9a9a9a; }
QLabel#warn { color: #e0a030; }
QLabel#ok { color: #35c07a; }
QLabel#err { color: #e05555; }
QFrame#line { background: #262626; max-height: 1px; border: none; }
QScrollBar:vertical { background: #0a0a0a; width: 10px; }
QScrollBar::handle:vertical { background: #333333; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 0; }
QCheckBox, QRadioButton { spacing: 7px; }
"""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def make_btn(text: str, primary: bool = False, slot=None) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot is not None:
        b.clicked.connect(slot)
    return b


def section(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("section")
    return lbl


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def dim_label(text: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("dim")
    return lbl


def fmt_size(size: int) -> str:
    if size >= 1024 * 1024 * 1024:
        return "%.2f GB" % (size / (1024.0 ** 3))
    if size >= 1024 * 1024:
        return "%.2f MB" % (size / (1024.0 ** 2))
    if size >= 1024:
        return "%.1f KB" % (size / 1024.0)
    return "%d B" % size


class DropBox(QLabel):
    pathsDropped = Signal(list)

    def __init__(self, text: str):
        super().__init__(text)
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(54)
        self.setWordWrap(True)
        self.setStyleSheet("border: 1px dashed #3a3a3a; color: #9a9a9a; padding: 10px;")

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        event.acceptProposedAction()
        if paths:
            self.pathsDropped.emit(paths)


# ---------------------------------------------------------------------------
# 3D preview widget (same renderer as the full app, no animation)
# ---------------------------------------------------------------------------
class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.mesh = None
        self.yaw = -0.75
        self.pitch = 0.32
        self.zoom = 1.0
        self.message = "Load a DFF model to preview it here."
        self._pixmap: QPixmap | None = None
        self._drag = None
        self._kind = "full"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._render_now)
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set_message(self, text: str) -> None:
        self.mesh = None
        self._timer.stop()
        self._pixmap = None
        self.message = text
        self.update()

    def load(self, dff_path: str):
        if not dff_path or not os.path.isfile(dff_path):
            self.set_message("Load a DFF model to preview it here.")
            return None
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

    def _schedule(self, kind: str, delay: int) -> None:
        self._kind = kind
        self._timer.start(delay)

    def _render_now(self) -> None:
        if not self.mesh:
            return
        cw, ch = max(20, self.width()), max(20, self.height())
        if self._kind == "drag":
            scale = 2
            w, h = max(32, cw // 2), max(32, ch // 2)
            ntri = dff_view.DRAG_PREVIEW_TRIS
        else:
            scale = 1
            w, h = cw, ch
            ntri = dff_view.MAX_PREVIEW_TRIS
        try:
            png = dff_view.render_png(self.mesh, self.yaw, self.pitch, w, h,
                                      self.zoom, ntri)
            img = QImage.fromData(png, "PNG")
            if img.isNull():
                return
            pm = QPixmap.fromImage(img)
            if scale > 1:
                pm = pm.scaled(cw, ch, Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            self._pixmap = pm
            self.update()
        except Exception:
            pass

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(0, 0, -1, -1)
        p.setBrush(QColor("#0f0f0f"))
        p.setPen(QPen(QColor("#2c2c2c"), 1))
        p.drawRoundedRect(rect, 4, 4)
        if self._pixmap is not None and not self._pixmap.isNull():
            x = (self.width() - self._pixmap.width()) // 2
            y = (self.height() - self._pixmap.height()) // 2
            p.drawPixmap(x, y, self._pixmap)
        else:
            p.setPen(QColor("#8a8a8a"))
            flags = int(Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value)
            p.drawText(rect.adjusted(14, 14, -14, -14), flags, self.message)
        p.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.mesh:
            self._drag = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag is None or not self.mesh:
            return
        pos = event.position()
        dx = pos.x() - self._drag.x()
        dy = pos.y() - self._drag.y()
        self._drag = pos
        self.yaw += dx * 0.011
        self.pitch = max(-1.45, min(1.45, self.pitch + dy * 0.011))
        self._schedule("drag", 5)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self.mesh:
                self._schedule("full", 20)
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        if not self.mesh:
            return
        step = 1.12 if event.angleDelta().y() > 0 else (1 / 1.12)
        self.zoom = max(0.4, min(3.0, self.zoom * step))
        self._schedule("drag", 10)
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.mesh:
            self._schedule("full", 140)


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------
class BuilderTab(QWidget):
    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win
        self.settings = win.settings
        self.txd_path = ""
        self.dff_path = ""
        self.col_path = ""
        self.selected_target = None
        self.filtered = []
        self.mesh = None
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("Builder")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("TXD + DFF -> ready MTA resource. Drop files here."))
        top.addStretch(1)
        top.addWidget(make_btn("Clear", slot=self._clear_builder))
        root.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(14)
        root.addLayout(body, 1)

        # ---- left column ----
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_w = QWidget()
        left = QVBoxLayout(left_w)
        left.setContentsMargins(0, 0, 8, 0)
        left.setSpacing(6)
        scroll.setWidget(left_w)
        body.addWidget(scroll, 1)

        left.addWidget(section("Model files"))
        fgrid = QGridLayout()
        fgrid.setHorizontalSpacing(8)
        fgrid.setVerticalSpacing(4)
        self.file_labels = {}
        for r, (kind, text) in enumerate((("TXD", "Browse TXD"),
                                          ("DFF", "Browse DFF"),
                                          ("COL", "Browse COL"))):
            k = QLabel(kind)
            k.setFixedWidth(32)
            fgrid.addWidget(k, r, 0)
            nl = dim_label("No %s file chosen" % kind)
            self.file_labels[kind] = nl
            fgrid.addWidget(nl, r, 1)
            fgrid.addWidget(make_btn(text, slot=lambda _c, kd=kind: self._browse(kd)), r, 2)
        left.addLayout(fgrid)
        self.warn_label = QLabel("")
        self.warn_label.setObjectName("warn")
        self.warn_label.setWordWrap(True)
        self.warn_label.setVisible(False)
        left.addWidget(self.warn_label)

        left.addWidget(section("Model to replace"))
        trow = QHBoxLayout()
        trow.setSpacing(6)
        trow.addWidget(dim_label("Type"))
        self.type_combo = QComboBox()
        self.type_combo.addItems(md.CATEGORIES)
        self.type_combo.setMinimumWidth(180)
        self.type_combo.currentIndexChanged.connect(self._on_type_change)
        trow.addWidget(self.type_combo)
        trow.addWidget(dim_label("Search"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Name or ID")
        self.search_edit.textChanged.connect(self._refresh_model_list)
        trow.addWidget(self.search_edit, 1)
        left.addLayout(trow)

        self.custom_row = QWidget()
        cr = QHBoxLayout(self.custom_row)
        cr.setContentsMargins(0, 0, 0, 0)
        cr.setSpacing(6)
        cr.addWidget(dim_label("Model ID"))
        self.custom_id_edit = QLineEdit()
        self.custom_id_edit.setFixedWidth(90)
        self.custom_id_edit.textChanged.connect(self._on_custom_id)
        cr.addWidget(self.custom_id_edit)
        cr.addWidget(dim_label("Any model ID (0 - %d)" % md.CUSTOM_ID_MAX))
        cr.addStretch(1)
        self.custom_row.setVisible(False)
        left.addWidget(self.custom_row)

        self.model_list = QListWidget()
        self.model_list.setMinimumHeight(170)
        self.model_list.setMaximumHeight(220)
        self.model_list.currentRowChanged.connect(self._on_model_pick)
        left.addWidget(self.model_list)
        self.picked_label = dim_label("No model selected yet")
        left.addWidget(self.picked_label)

        left.addWidget(section("Details"))
        left.addWidget(dim_label("Real model name (required)"))
        self.name_edit = QLineEdit()
        left.addWidget(self.name_edit)
        self.author_label = dim_label("Author: not set")
        left.addWidget(self.author_label)

        left.addWidget(section("Options"))
        orow = QHBoxLayout()
        orow.setSpacing(12)
        self.opt_zip = QCheckBox("Export as .zip")
        self.opt_nocache = QCheckBox('cache="false" (anti-rip)')
        orow.addWidget(self.opt_zip)
        orow.addWidget(self.opt_nocache)
        orow.addStretch(1)
        left.addLayout(orow)
        mrow = QHBoxLayout()
        mrow.setSpacing(8)
        mrow.addWidget(dim_label("Output mode"))
        self.radio_replace = QRadioButton("Standard replace")
        self.radio_newmodels = QRadioButton("Newmodels (engineRequestModel)")
        self.radio_replace.setChecked(True)
        mrow.addWidget(self.radio_replace)
        mrow.addWidget(self.radio_newmodels)
        mrow.addStretch(1)
        left.addLayout(mrow)
        left.addStretch(1)

        # ---- right column ----
        right = QVBoxLayout()
        right.setSpacing(6)
        body.addLayout(right, 1)
        self.preview = Preview()
        right.addWidget(self.preview, 1)
        self.stats_label = dim_label("Triangles —  ·  Vertices —  ·  Parts —  ·  File size —")
        right.addWidget(self.stats_label)
        self.info_label = dim_label("Load a DFF file to preview it. Drag to rotate, wheel to zoom.")
        self.info_label.setWordWrap(True)
        right.addWidget(self.info_label)
        arow = QHBoxLayout()
        arow.setSpacing(8)
        arow.addWidget(make_btn("Open Resources Folder", slot=self._open_output_folder))
        self.save_btn = make_btn("SAVE RESOURCE", primary=True, slot=self._on_save)
        self.save_btn.setMinimumHeight(36)
        arow.addWidget(self.save_btn, 1)
        right.addLayout(arow)

        self.status_label = dim_label(
            "Pick the files and the model to replace. Save writes meta.xml, client.lua and the model files.")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self._on_type_change()
        self.refresh_author()

    # ---------------- helpers ----------------
    def _set_status(self, text: str, color: str | None = None) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: %s;" % (color or "#9a9a9a"))

    def refresh_author(self) -> None:
        author = (self.settings.get("author") or "").strip()
        if author:
            self.author_label.setText("Author: %s    (change it in Settings)" % author)
            self.author_label.setStyleSheet("color: #9a9a9a;")
        else:
            self.author_label.setText("Author: not set — set it in Settings.")
            self.author_label.setStyleSheet("color: #e05555;")

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        event.acceptProposedAction()
        if paths:
            self._handle_paths(paths)

    # ---------------- files ----------------
    def _start_dir(self) -> str:
        for p in (self.dff_path, self.txd_path, self.col_path):
            if p and os.path.isfile(p):
                return os.path.dirname(p)
        out = (self.settings.get("output_dir") or "").strip()
        if out and os.path.isdir(out):
            return out
        return os.path.expanduser("~/Desktop")

    def _browse(self, kind: str) -> None:
        if kind == "TXD":
            title, filt = "Choose the TXD file", "TXD files (*.txd);;All files (*.*)"
        elif kind == "DFF":
            title, filt = "Choose the DFF file", "DFF files (*.dff);;All files (*.*)"
        else:
            title, filt = "Choose the COL file", "COL files (*.col);;All files (*.*)"
        path, _ = QFileDialog.getOpenFileName(self, title, self._start_dir(), filt)
        if path:
            self._handle_paths([path])

    def _handle_paths(self, paths) -> None:
        unknown = []
        handled = False
        for p in paths or ():
            if not os.path.isfile(p):
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext == ".txd":
                self.txd_path = p
                self.file_labels["TXD"].setText(os.path.basename(p))
                handled = True
            elif ext == ".dff":
                self._set_dff(p)
                handled = True
            elif ext == ".col":
                self.col_path = p
                self.file_labels["COL"].setText(os.path.basename(p))
                handled = True
            else:
                unknown.append(os.path.basename(p))
        if handled:
            self._auto_match_from_files()
            self._update_warnings()
            base = os.path.basename(self.dff_path or self.txd_path or self.col_path or "")
            self._set_status("Files loaded: %s" % base)
        if unknown:
            self._set_status("Unsupported file type: " + ", ".join(unknown) +
                             " (use .txd, .dff or .col)", "#e05555")

    def _set_dff(self, path: str) -> None:
        self.dff_path = path
        self.file_labels["DFF"].setText(os.path.basename(path))
        size_mb = os.path.getsize(path) / (1024 * 1024)
        mesh = self.preview.load(path)
        self.mesh = mesh
        if mesh:
            sx, sy, sz = mesh["size"]
            self.stats_label.setText(
                "Triangles %s  ·  Vertices %s  ·  Parts %s  ·  File size %.2f MB" % (
                    f"{mesh['tri_count']:,}", f"{mesh['vert_count']:,}",
                    mesh["geometry_count"], size_mb))
            self.info_label.setText(
                "Size: %.2f x %.2f x %.2f m (X x Y x Z). Drag to rotate, wheel to zoom." % (sx, sy, sz))
        else:
            self.stats_label.setText(
                "Triangles —  ·  Vertices —  ·  Parts —  ·  File size %.2f MB" % size_mb)
            self.info_label.setText("Preview not available for this file. You can still save the mod.")

    def _update_warnings(self) -> None:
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
        self.warn_label.setText("\n".join(msgs))
        self.warn_label.setVisible(bool(msgs))

    def _clear_builder(self) -> None:
        self.txd_path = ""
        self.dff_path = ""
        self.col_path = ""
        self.mesh = None
        self.selected_target = None
        for kind in ("TXD", "DFF", "COL"):
            self.file_labels[kind].setText("No %s file chosen" % kind)
        self.custom_id_edit.setText("")
        self.search_edit.setText("")
        self.name_edit.setText("")
        self.opt_zip.setChecked(False)
        self.opt_nocache.setChecked(False)
        self.radio_replace.setChecked(True)
        self.model_list.blockSignals(True)
        self.model_list.clear()
        self.model_list.blockSignals(False)
        self.picked_label.setText("No model selected yet")
        self.picked_label.setStyleSheet("color: #9a9a9a;")
        self.preview.set_message("Load a DFF model to preview it here.")
        self.stats_label.setText("Triangles —  ·  Vertices —  ·  Parts —  ·  File size —")
        self.info_label.setText("Load a DFF file to preview it. Drag to rotate, wheel to zoom.")
        self.warn_label.setVisible(False)
        self._set_status("Builder cleared.")

    def _auto_match_from_files(self) -> None:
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
                    idx = self.type_combo.findText(cat)
                    if idx >= 0:
                        if self.type_combo.currentIndex() == idx:
                            self._on_type_change()
                        else:
                            self.type_combo.setCurrentIndex(idx)
                    self.search_edit.setText(name)
                    row = None
                    for i, item in enumerate(self.filtered):
                        if item[0] == vid and item[1] == name:
                            row = i
                            break
                    if row is not None:
                        self.model_list.setCurrentRow(row)
                    self.name_edit.setText(name)
                    self._set_status("Auto-matched model: %s (ID %s) from the file name." % (name, vid))
                    return

    # ---------------- model picker ----------------
    def _on_type_change(self, *_args) -> None:
        cat = self.type_combo.currentText()
        self.selected_target = None
        custom = (cat == md.CATEGORY_CUSTOM)
        self.custom_row.setVisible(custom)
        self.search_edit.setEnabled(not custom)
        self.model_list.setEnabled(not custom)
        if custom:
            self._on_custom_id()
        else:
            self._refresh_model_list()
            self.picked_label.setText("No model selected yet")
            self.picked_label.setStyleSheet("color: #9a9a9a;")

    def _refresh_model_list(self, *_args) -> None:
        cat = self.type_combo.currentText()
        items = md.CATEGORY_LISTS.get(cat, [])
        text = (self.search_edit.text() or "").strip().lower()
        if text:
            self.filtered = [(vid, name) for vid, name in items
                             if text in name.lower() or text in str(vid)]
        else:
            self.filtered = list(items)
        self.model_list.blockSignals(True)
        self.model_list.clear()
        for vid, name in self.filtered:
            self.model_list.addItem("%s  (%s)" % (name, vid))
        self.model_list.blockSignals(False)

    def _on_model_pick(self, row: int) -> None:
        if row < 0 or row >= len(self.filtered):
            return
        vid, name = self.filtered[row]
        self.selected_target = (vid, name)
        self.picked_label.setText("Selected: %s  ·  ID %s" % (name, vid))
        self.picked_label.setStyleSheet("color: #35c07a;")

    def _on_custom_id(self, *_args) -> None:
        txt = self.custom_id_edit.text().strip()
        if txt.isdigit():
            vid = int(txt)
            if md.CUSTOM_ID_MIN <= vid <= md.CUSTOM_ID_MAX:
                self.selected_target = (vid, "Custom model")
                self.picked_label.setText("Selected: custom model  ·  ID %d" % vid)
                self.picked_label.setStyleSheet("color: #35c07a;")
                return
        self.selected_target = None
        if self.type_combo.currentText() == md.CATEGORY_CUSTOM:
            self.picked_label.setText("Enter a valid model ID (0 - %d)" % md.CUSTOM_ID_MAX)
            self.picked_label.setStyleSheet("color: #e05555;")

    # ---------------- output ----------------
    def _open_output_folder(self) -> None:
        out = (self.settings.get("output_dir") or "").strip()
        if not out or not os.path.isdir(out):
            d = QFileDialog.getExistingDirectory(
                self, "Choose the resources folder", os.path.expanduser("~/Desktop"))
            if not d:
                return
            out = d
            self.settings.set("output_dir", out)
            self.settings.save()
        open_folder(out)

    def _on_save(self) -> None:
        settings = self.settings
        author = (settings.get("author") or "").strip()
        mod_name = self.name_edit.text().strip()
        if not self.txd_path or not os.path.isfile(self.txd_path):
            QMessageBox.warning(self, APP_TITLE, "Choose a TXD file first.")
            return
        if not self.dff_path or not os.path.isfile(self.dff_path):
            QMessageBox.warning(self, APP_TITLE, "Choose a DFF file first.")
            return
        if not self.selected_target:
            QMessageBox.warning(self, APP_TITLE, "Pick the model to replace from the list.")
            return
        if not mod_name:
            QMessageBox.warning(self, APP_TITLE, "Write the real model name. It is required.")
            self.name_edit.setFocus()
            return
        if not author:
            QMessageBox.information(self, APP_TITLE,
                                    "Set your author name once in Settings. It is saved for next time.")
            self.win.show_tab("settings")
            return

        default_res = re.sub(r"[^A-Za-z0-9_\-]+", "_", mod_name).strip("_") or "MyModelMod"
        res_name = self._ask_resource_name(default_res)
        if res_name is None:
            return
        res_name = res_name.strip()
        while not qb.is_valid_resource_name(res_name):
            QMessageBox.warning(
                self, APP_TITLE,
                "Resource name can use only letters, numbers, underscore (_) and hyphen (-). No spaces.")
            res_name = self._ask_resource_name(default_res)
            if res_name is None:
                return
            res_name = res_name.strip()

        parent_dir = (settings.get("output_dir") or "").strip()
        if not parent_dir or not os.path.isdir(parent_dir):
            parent_dir = QFileDialog.getExistingDirectory(
                self, "Choose the folder where the resource folder will be saved",
                os.path.expanduser("~/Desktop"))
            if not parent_dir:
                return
            settings.set("output_dir", parent_dir)
            settings.save()

        folder = os.path.join(parent_dir, res_name)
        if os.path.isdir(folder):
            answer = QMessageBox.question(
                self, APP_TITLE,
                "The folder '%s' already exists in that place.\nOverwrite the files inside it?" % res_name,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return

        model_id, _target_name = self.selected_target
        use_col = bool(self.col_path and os.path.isfile(self.col_path))
        cache = not bool(self.opt_nocache.isChecked())
        newmodels = bool(self.radio_newmodels.isChecked())
        if self.type_combo.currentText() == md.CATEGORY_VEHICLES:
            model_type = "vehicle"
        elif self.type_combo.currentText() == md.CATEGORY_PEDS:
            model_type = "ped"
        else:
            model_type = "object"
        try:
            qb.create_resource(parent_dir, res_name, self.txd_path, self.dff_path,
                               model_id, author, mod_name,
                               col_path=self.col_path if use_col else None,
                               cache=cache, newmodels=newmodels, model_type=model_type)
            if self.opt_zip.isChecked():
                qb.zip_resource(folder)
        except Exception as exc:
            QMessageBox.critical(self, APP_TITLE, "Could not save the resource:\n%s" % exc)
            return
        self._set_status("Saved: %s" % folder, "#35c07a")
        if settings.get("open_after_save"):
            open_folder(folder)
        QMessageBox.information(self, APP_TITLE, "Saved:\n%s" % folder)

    def _ask_resource_name(self, initial: str):
        text, ok = QInputDialog.getText(self, APP_TITLE, "Resource name:", text=initial)
        if not ok:
            return None
        return text


# ---------------------------------------------------------------------------
# Pack Builder
# ---------------------------------------------------------------------------
class PackTab(QWidget):
    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win
        self.settings = win.settings
        self.rows = []
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("Pack Builder")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("Many TXD / DFF pairs -> one resource. Drop files here."))
        top.addStretch(1)
        root.addLayout(top)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(make_btn("Add Files", slot=self._browse))
        bar.addWidget(make_btn("Clear", slot=self._clear))
        bar.addWidget(dim_label("Pack name (required)"))
        self.name_edit = QLineEdit()
        self.name_edit.setFixedWidth(220)
        bar.addWidget(self.name_edit)
        bar.addStretch(1)
        self.build_btn = make_btn("BUILD PACK", primary=True, slot=self._build)
        bar.addWidget(self.build_btn)
        root.addLayout(bar)

        header = QHBoxLayout()
        header.setSpacing(8)
        for text, width in (("Use", 44), ("Model ID", 84), ("Name", 130),
                            ("TXD", 190), ("DFF", 190), ("Warning", 140)):
            lbl = dim_label(text)
            lbl.setFixedWidth(width)
            header.addWidget(lbl)
        header.addStretch(1)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_wrap = QWidget()
        self.rows_box = QVBoxLayout(self.rows_wrap)
        self.rows_box.setContentsMargins(0, 0, 8, 6)
        self.rows_box.setSpacing(4)
        self.rows_box.addStretch(1)
        scroll.setWidget(self.rows_wrap)
        root.addWidget(scroll, 1)

        self.status_label = dim_label("Add TXD / DFF pairs, set a model ID for each row, then Build Pack.")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)
        self._render_rows()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        event.acceptProposedAction()
        self._add_paths(paths)

    def _browse(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add TXD, DFF and COL files", os.path.expanduser("~/Desktop"),
            "MTA model files (*.txd *.dff *.col);;TXD files (*.txd);;"
            "DFF files (*.dff);;COL files (*.col);;All files (*.*)")
        if paths:
            self._add_paths(paths)

    def _add_paths(self, paths) -> None:
        groups = qb.group_files(paths)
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
                for key in ("txd_path", "dff_path", "col_path"):
                    if g.get(key):
                        row[key] = g[key]
        self._render_rows()
        if added or groups:
            self.status_label.setText("%d rows in the queue." % len(self.rows))

    def _make_row(self, g):
        match = qb.match_model(g["stem"])
        return {
            "stem": g["stem"],
            "txd_path": g.get("txd_path", ""),
            "dff_path": g.get("dff_path", ""),
            "col_path": g.get("col_path", ""),
            "model_name": match[1] if match else "",
            "id": str(match[0]) if match else "",
            "enabled": True,
        }

    def _clear(self) -> None:
        self.rows = []
        self._render_rows()
        self.status_label.setText("Queue cleared.")

    def _remove(self, row) -> None:
        if row in self.rows:
            self.rows.remove(row)
        self._render_rows()

    def _warnings(self, row):
        msgs = []
        if not row["txd_path"]:
            msgs.append("Missing TXD")
        if not row["dff_path"]:
            msgs.append("Missing DFF")
        if (row["txd_path"] and os.path.isfile(row["txd_path"]) and
                os.path.getsize(row["txd_path"]) > 10 * 1024 * 1024):
            msgs.append("TXD > 10 MB")
        txt = (row.get("id", "") or "").strip()
        if not (txt.isdigit() and md.CUSTOM_ID_MIN <= int(txt) <= md.CUSTOM_ID_MAX):
            msgs.append("Set model ID")
        return msgs

    @staticmethod
    def _file_text(path: str) -> str:
        if not path:
            return "—"
        name = os.path.basename(path)
        if len(name) > 18:
            name = name[:15] + "..."
        try:
            return "%s (%.1f MB)" % (name, os.path.getsize(path) / (1024 * 1024))
        except OSError:
            return name

    def _render_rows(self) -> None:
        while self.rows_box.count() > 1:
            item = self.rows_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not self.rows:
            self.rows_box.insertWidget(0, dim_label("No files in the queue yet. Click Add Files."))
            return
        for idx, row in enumerate(self.rows):
            frame = QFrame()
            h = QHBoxLayout(frame)
            h.setContentsMargins(4, 3, 4, 3)
            h.setSpacing(8)
            cb = QCheckBox()
            cb.setChecked(row["enabled"])
            cb.toggled.connect(lambda v, r=row: r.__setitem__("enabled", bool(v)))
            cb.setFixedWidth(40)
            h.addWidget(cb)
            id_edit = QLineEdit(row["id"])
            id_edit.setFixedWidth(76)
            h.addWidget(id_edit)
            name_lbl = QLabel(row["model_name"] or "Custom")
            name_lbl.setFixedWidth(130)
            h.addWidget(name_lbl)
            txd_lbl = QLabel(self._file_text(row["txd_path"]))
            txd_lbl.setFixedWidth(190)
            h.addWidget(txd_lbl)
            dff_lbl = QLabel(self._file_text(row["dff_path"]))
            dff_lbl.setFixedWidth(190)
            h.addWidget(dff_lbl)
            warn = QLabel("")
            warn.setObjectName("warn")
            warn.setFixedWidth(140)
            h.addWidget(warn)
            h.addStretch(1)
            h.addWidget(make_btn("Remove", slot=lambda _c, r=row: self._remove(r)))

            def on_id(text, r=row, lbl=warn):
                r["id"] = text
                lbl.setText(" · ".join(self._warnings(r)))

            id_edit.textChanged.connect(on_id)
            warn.setText(" · ".join(self._warnings(row)))
            self.rows_box.insertWidget(idx, frame)

    def _build(self) -> None:
        settings = self.settings
        author = (settings.get("author") or "").strip()
        if not author:
            QMessageBox.information(self, APP_TITLE,
                                    "Set your author name once in Settings. It is saved for next time.")
            self.win.show_tab("settings")
            return
        mod_name = self.name_edit.text().strip()
        if not mod_name:
            QMessageBox.warning(self, APP_TITLE, "Write the pack name. It is required.")
            return
        entries = []
        problems = []
        for i, row in enumerate(self.rows, start=1):
            if not row["enabled"]:
                continue
            txt = (row["id"] or "").strip()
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
            QMessageBox.warning(self, APP_TITLE, "\n".join(problems[:8]))
            return
        if not entries:
            QMessageBox.warning(self, APP_TITLE, "Add at least one enabled row with a TXD and a DFF.")
            return

        default_res = re.sub(r"[^A-Za-z0-9_\-]+", "_", mod_name).strip("_") or "MyModelPack"
        res_name = self._ask_resource_name(default_res)
        if res_name is None:
            return
        res_name = res_name.strip()
        while not qb.is_valid_resource_name(res_name):
            QMessageBox.warning(
                self, APP_TITLE,
                "Resource name can use only letters, numbers, underscore (_) and hyphen (-). No spaces.")
            res_name = self._ask_resource_name(default_res)
            if res_name is None:
                return
            res_name = res_name.strip()

        parent_dir = (settings.get("output_dir") or "").strip()
        if not parent_dir or not os.path.isdir(parent_dir):
            parent_dir = QFileDialog.getExistingDirectory(
                self, "Choose the folder where the pack folder will be saved",
                os.path.expanduser("~/Desktop"))
            if not parent_dir:
                return
            settings.set("output_dir", parent_dir)
            settings.save()

        folder = os.path.join(parent_dir, res_name)
        if os.path.isdir(folder):
            answer = QMessageBox.question(
                self, APP_TITLE,
                "The folder '%s' already exists in that place.\nOverwrite the files inside it?" % res_name,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            qb.save_pack(folder, author, mod_name, entries, cache=True)
        except Exception as exc:
            QMessageBox.critical(self, APP_TITLE, "Could not build the pack:\n%s" % exc)
            return
        self.status_label.setText("Saved: %s  (%d models)" % (folder, len(entries)))
        if settings.get("open_after_save"):
            open_folder(folder)
        QMessageBox.information(self, APP_TITLE, "Saved:\n%s" % folder)

    def _ask_resource_name(self, initial: str):
        text, ok = QInputDialog.getText(self, APP_TITLE, "Resource name:", text=initial)
        if not ok:
            return None
        return text


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------
class ResourcesTab(QWidget):
    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win
        self.data = None
        self.entries = []

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("Resources")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("Open and edit an existing MTA resource folder"))
        top.addStretch(1)
        root.addLayout(top)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.folder_label = dim_label("No resource folder open")
        bar.addWidget(self.folder_label, 1)
        self.info_label = QLabel("")
        bar.addWidget(self.info_label)
        bar.addWidget(make_btn("Open Resource Folder", slot=self._browse))
        root.addLayout(bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_wrap = QWidget()
        self.rows_box = QVBoxLayout(self.rows_wrap)
        self.rows_box.setContentsMargins(0, 0, 8, 6)
        self.rows_box.setSpacing(4)
        self.rows_box.addStretch(1)
        scroll.setWidget(self.rows_wrap)
        root.addWidget(scroll, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.status_label = dim_label("Open a resource folder to edit its models.")
        self.status_label.setWordWrap(True)
        foot.addWidget(self.status_label, 1)
        foot.addWidget(make_btn("Add Entry", slot=self._add_entry))
        foot.addWidget(make_btn("SAVE RESOURCE", primary=True, slot=self._save))
        root.addLayout(foot)
        self._render_rows()

    def _browse(self) -> None:
        start = os.path.expanduser("~/Desktop")
        if self.data and self.data.get("folder"):
            start = self.data["folder"]
        folder = QFileDialog.getExistingDirectory(self, "Choose the MTA resource folder", start)
        if folder:
            self.load(folder)

    def load(self, folder: str) -> None:
        try:
            data = qb.parse_resource(folder)
        except Exception as exc:
            self.data = None
            self.folder_label.setText(folder or "No resource folder open")
            self.info_label.setText("Could not open resource: %s" % exc)
            self.entries = []
            self._render_rows()
            return
        self.data = data
        self.folder_label.setText(folder)
        self.info_label.setText("Author: %s  ·  %d model(s)  ·  cache %s" % (
            data["author"] or "(none)", len(data["entries"]),
            "off" if not data["cache"] else "on"))
        self.entries = [self._make_entry(e) for e in data["entries"]]
        self._render_rows()
        self.status_label.setText("Loaded: %s" % folder)

    @staticmethod
    def _make_entry(e):
        txd = e.get("txd_path", "")
        dff = e.get("dff_path", "")
        col = e.get("col_path", "")
        return {"id": str(e.get("id", "")), "txd_path": txd, "dff_path": dff, "col_path": col}

    def _render_rows(self) -> None:
        while self.rows_box.count() > 1:
            item = self.rows_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if self.data is None:
            self.rows_box.insertWidget(0, dim_label("No resource open. Click Open Resource Folder."))
            return
        if not self.entries:
            self.rows_box.insertWidget(0, dim_label("No models in this resource. Click Add Entry."))
            return
        for idx, entry in enumerate(self.entries):
            frame = QFrame()
            h = QHBoxLayout(frame)
            h.setContentsMargins(4, 3, 4, 3)
            h.setSpacing(6)
            h.addWidget(dim_label("Model ID"))
            id_edit = QLineEdit(entry["id"])
            id_edit.setFixedWidth(76)
            id_edit.textChanged.connect(lambda t, e=entry: e.__setitem__("id", t))
            h.addWidget(id_edit)
            for kind, label in (("txd", "TXD"), ("dff", "DFF"), ("col", "COL")):
                kl = QLabel(label)
                h.addWidget(kl)
                path = entry.get(kind + "_path", "")
                name = os.path.basename(path) if path else "No " + label
                nl = QLabel(name)
                nl.setFixedWidth(130)
                h.addWidget(nl)
                h.addWidget(make_btn("Swap", slot=lambda _c, e=entry, k=kind: self._swap(e, k)))
            h.addStretch(1)
            h.addWidget(make_btn("Remove", slot=lambda _c, e=entry: self._remove(e)))
            self.rows_box.insertWidget(idx, frame)

    def _swap(self, entry, kind: str) -> None:
        if kind == "txd":
            title, filt = "Choose the TXD file", "TXD files (*.txd);;All files (*.*)"
        elif kind == "dff":
            title, filt = "Choose the DFF file", "DFF files (*.dff);;All files (*.*)"
        else:
            title, filt = "Choose the COL file", "COL files (*.col);;All files (*.*)"
        start = self.data["folder"] if self.data else os.path.expanduser("~/Desktop")
        path, _ = QFileDialog.getOpenFileName(self, title, start, filt)
        if not path:
            return
        entry[kind + "_path"] = path
        self._render_rows()
        self.status_label.setText("Changed %s file for model ID %s. Save to apply." % (
            kind.upper(), entry.get("id") or "?"))

    def _add_entry(self) -> None:
        if self.data is None:
            QMessageBox.information(self, APP_TITLE, "Open a resource folder first.")
            return
        self.entries.append(self._make_entry({}))
        self._render_rows()
        self.status_label.setText("Added an entry. Set its model ID and pick TXD / DFF files.")

    def _remove(self, entry) -> None:
        if entry in self.entries:
            self.entries.remove(entry)
        self._render_rows()

    def _save(self) -> None:
        if self.data is None:
            QMessageBox.information(self, APP_TITLE, "Open a resource folder first.")
            return
        folder = self.data["folder"]
        out = []
        problems = []
        for i, e in enumerate(self.entries, start=1):
            txt = (e.get("id") or "").strip()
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
            QMessageBox.warning(self, APP_TITLE, "\n".join(problems[:8]))
            return
        if not out:
            QMessageBox.warning(self, APP_TITLE, "Add at least one model entry.")
            return
        try:
            qb.save_pack(folder, self.data["author"], self.data["name"], out,
                         cache=self.data["cache"])
        except Exception as exc:
            QMessageBox.critical(self, APP_TITLE, "Could not save the resource:\n%s" % exc)
            return
        self.load(folder)
        self.status_label.setText("Saved: %s (%d models)" % (folder, len(out)))
        if self.win.settings.get("open_after_save"):
            open_folder(folder)


# ---------------------------------------------------------------------------
# TXD Viewer
# ---------------------------------------------------------------------------
class TxdTab(QWidget):
    LARGE_LIMIT = 1024
    THUMB_LIMIT = 1024
    MAX_THUMBS = 80

    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win
        self.path = ""
        self.textures = []

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("TXD Viewer")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("Inspect the textures in a TXD file"))
        top.addStretch(1)
        root.addLayout(top)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.path_label = dim_label("No TXD file selected")
        bar.addWidget(self.path_label, 1)
        self.info_label = dim_label("Pick a .txd file to list its textures.")
        bar.addWidget(self.info_label)
        bar.addWidget(make_btn("Browse TXD", slot=self._browse))
        root.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_wrap = QWidget()
        self.grid = QGridLayout(self.grid_wrap)
        self.grid.setContentsMargins(0, 0, 8, 6)
        self.grid.setSpacing(10)
        self.scroll.setWidget(self.grid_wrap)
        root.addWidget(self.scroll, 1)
        self._render()

    def _browse(self) -> None:
        start = os.path.dirname(self.path) if self.path else os.path.expanduser("~/Desktop")
        path, _ = QFileDialog.getOpenFileName(self, "Choose the TXD file", start,
                                              "TXD files (*.txd);;All files (*.*)")
        if path:
            self.load(path)

    def load(self, path: str) -> None:
        self.path = path
        self.path_label.setText(path)
        try:
            self.textures = qb.parse_txd(path)
        except Exception as exc:
            self.textures = []
            self.info_label.setText("Could not read TXD: %s" % exc)
            self._render()
            return
        try:
            total_mb = os.path.getsize(path) / (1024 * 1024)
        except OSError:
            total_mb = 0.0
        self.info_label.setText("%d textures  ·  %.2f MB" % (len(self.textures), total_mb))
        self._render()

    def _render(self) -> None:
        clear_layout(self.grid)
        if not self.textures:
            self.grid.addWidget(dim_label("No textures to show."), 0, 0)
            return
        cols = 4
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)
        count = min(len(self.textures), self.MAX_THUMBS)
        for i in range(count):
            tex = self.textures[i]
            box = QFrame()
            lay = QVBoxLayout(box)
            lay.setContentsMargins(4, 4, 4, 4)
            lay.setSpacing(2)
            thumb = QLabel()
            thumb.setFixedSize(96, 96)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pm = self._thumb_pixmap(tex)
            if pm is not None:
                thumb.setPixmap(pm)
            else:
                thumb.setObjectName("dim")
                thumb.setText("No thumbnail")
            lay.addWidget(thumb, 0, Qt.AlignmentFlag.AlignLeft)
            nl = QLabel(tex["name"])
            nl.setWordWrap(True)
            lay.addWidget(nl)
            kb = tex["size"] / 1024.0
            size_txt = ("%.1f KB" % kb) if kb < 1024 else ("%.2f MB" % (kb / 1024.0))
            il = dim_label("%d × %d  ·  %s\n%s" % (
                tex["width"], tex["height"], tex["format"], size_txt))
            il.setWordWrap(True)
            lay.addWidget(il)
            if tex["width"] > self.LARGE_LIMIT or tex["height"] > self.LARGE_LIMIT:
                badge = QLabel(" Large texture (>1024 px) ")
                badge.setObjectName("warn")
                lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)
            lay.addStretch(1)
            self.grid.addWidget(box, i // cols, i % cols)
        if len(self.textures) > self.MAX_THUMBS:
            self.grid.addWidget(
                dim_label("Showing the first %d of %d textures." % (self.MAX_THUMBS, len(self.textures))),
                count // cols + 1, 0, 1, cols)

    def _thumb_pixmap(self, tex) -> QPixmap | None:
        if tex["width"] > self.THUMB_LIMIT or tex["height"] > self.THUMB_LIMIT:
            return None
        try:
            rgba = qb.decode_texture_rgba(tex)
        except Exception:
            rgba = None
        if not rgba:
            return None
        w, h, data = rgba
        img = QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
        if img.isNull():
            return None
        return QPixmap.fromImage(img).scaled(
            96, 96, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)


# ---------------------------------------------------------------------------
# Handling
# ---------------------------------------------------------------------------
class HandlingTab(QWidget):
    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win
        self.lua_text = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("Handling")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("handling.cfg line -> readable stats + handling.lua"))
        top.addStretch(1)
        root.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(14)
        root.addLayout(body, 1)

        left = QVBoxLayout()
        left.setSpacing(6)
        body.addLayout(left, 1)
        left.addWidget(section("Handling.cfg line"))
        left.addWidget(dim_label("Paste a raw GTA:SA handling.cfg line (or type it)."))
        self.input = QPlainTextEdit()
        self.input.setFont(QFont("Consolas", 10))
        self.input.setMinimumHeight(220)
        self.input.setPlaceholderText("INFERNUS 1400.0 3000.0 ...")
        self.input.textChanged.connect(self._update)
        left.addWidget(self.input, 1)
        brow = QHBoxLayout()
        brow.setSpacing(8)
        brow.addWidget(make_btn("Paste sample", slot=self._sample))
        brow.addWidget(make_btn("Clear", slot=self._clear))
        brow.addStretch(1)
        left.addLayout(brow)

        right = QVBoxLayout()
        right.setSpacing(6)
        body.addLayout(right, 1)
        right.addWidget(section("Parsed stats"))
        self.stats_box = QGridLayout()
        self.stats_box.setHorizontalSpacing(10)
        self.stats_box.setVerticalSpacing(3)
        right.addLayout(self.stats_box)
        self.stats_hint = dim_label("Paste a handling.cfg line to see its stats.")
        self.stats_hint.setWordWrap(True)
        right.addWidget(self.stats_hint)

        right.addWidget(section("handling.lua"))
        lrow = QHBoxLayout()
        lrow.setSpacing(8)
        lrow.addWidget(dim_label("Model ID"))
        self.model_edit = QLineEdit("411")
        self.model_edit.setFixedWidth(80)
        self.model_edit.textChanged.connect(self._update)
        lrow.addWidget(self.model_edit)
        lrow.addStretch(1)
        lrow.addWidget(make_btn("Copy Lua", slot=self._copy))
        right.addLayout(lrow)
        self.lua_view = QPlainTextEdit()
        self.lua_view.setFont(QFont("Consolas", 10))
        self.lua_view.setReadOnly(True)
        self.lua_view.setMinimumHeight(180)
        right.addWidget(self.lua_view, 1)
        self.copy_info = QLabel("")
        self.copy_info.setObjectName("ok")
        right.addWidget(self.copy_info)

    def _sample(self) -> None:
        self.input.setPlainText(qb.HANDLING_SAMPLE)

    def _clear(self) -> None:
        self.input.setPlainText("")

    def _copy(self) -> None:
        if not self.lua_text:
            return
        QGuiApplication.clipboard().setText(self.lua_text)
        self.copy_info.setText("Copied handling.lua to the clipboard.")

    def _update(self, *_args) -> None:
        clear_layout(self.stats_box)
        raw = self.input.toPlainText()
        try:
            data = qb.parse_handling_line(raw)
        except ValueError as exc:
            self.stats_hint.setText(str(exc))
            self.lua_text = ""
            self.lua_view.setPlainText("")
            self.copy_info.setText("")
            return
        except Exception:
            self.stats_hint.setText(
                "Could not read the handling line. Paste one full handling.cfg line.")
            self.lua_text = ""
            self.lua_view.setPlainText("")
            self.copy_info.setText("")
            return
        self.stats_hint.setText("")
        rows = qb.stats_rows(data)
        for r, (label, value) in enumerate(rows):
            self.stats_box.addWidget(dim_label(label), r // 2, (r % 2) * 2)
            vv = QLabel(value)
            vv.setStyleSheet("font-weight: 600;")
            self.stats_box.addWidget(vv, r // 2, (r % 2) * 2 + 1)
        self.lua_text = qb.render_handling_lua(data, self.model_edit.text().strip())
        self.lua_view.setPlainText(self.lua_text)
        self.copy_info.setText("")


# ---------------------------------------------------------------------------
# Report a Problem
# ---------------------------------------------------------------------------
class ReportTab(QWidget):
    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win
        self.files = []

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("Report a Problem")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("Open a pre-filled GitHub issue, or save a ZIP"))
        top.addStretch(1)
        root.addLayout(top)

        root.addWidget(section("Subject"))
        self.subject_edit = QLineEdit()
        self.subject_edit.setPlaceholderText("Short title")
        root.addWidget(self.subject_edit)
        root.addWidget(section("Description"))
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText("What happened? What did you expect?")
        self.desc_edit.setMinimumHeight(130)
        root.addWidget(self.desc_edit, 1)
        root.addWidget(section("Contact (optional)"))
        self.contact_edit = QLineEdit()
        root.addWidget(self.contact_edit)

        root.addWidget(section("Files"))
        self.drop = DropBox("Drag & drop files to attach (or use Add Files)")
        self.drop.pathsDropped.connect(self._add_paths)
        root.addWidget(self.drop)
        self.file_list = QListWidget()
        self.file_list.setFixedHeight(100)
        root.addWidget(self.file_list)
        frow = QHBoxLayout()
        frow.setSpacing(8)
        frow.addWidget(make_btn("Add Files", slot=self._browse))
        frow.addWidget(make_btn("Remove Selected", slot=self._remove_selected))
        frow.addWidget(make_btn("Clear", slot=self._clear_files))
        frow.addStretch(1)
        frow.addWidget(make_btn("Save ZIP", slot=self._save_zip))
        frow.addWidget(make_btn("Open GitHub Issue", primary=True, slot=self._open_issue))
        root.addLayout(frow)

        self.status_label = dim_label("GitHub issues are public. Do not share private info.")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

    def _browse(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose files to attach", "")
        if paths:
            self._add_paths(paths)

    def _add_paths(self, paths) -> None:
        skipped = []
        for p in paths:
            if not p or not os.path.isfile(p):
                continue
            if os.path.abspath(p) in [os.path.abspath(x) for x in self.files]:
                continue
            try:
                size = os.path.getsize(p)
            except OSError:
                size = 0
            if size > qb.REPORT_MAX_FILE_BYTES:
                skipped.append(os.path.basename(p))
                continue
            self.files.append(p)
        self._render_files()
        if skipped:
            self.status_label.setText("Skipped files over 25 MB: " + ", ".join(skipped))
            self.status_label.setStyleSheet("color: #e05555;")
        elif self.files:
            self.status_label.setText("%d file(s) attached." % len(self.files))

    def _render_files(self) -> None:
        self.file_list.clear()
        for p in self.files:
            try:
                size = fmt_size(os.path.getsize(p))
            except OSError:
                size = "?"
            self.file_list.addItem("%s  (%s)" % (os.path.basename(p), size))

    def _remove_selected(self) -> None:
        rows = sorted({i.row() for i in self.file_list.selectedItems()}, reverse=True)
        for r in rows:
            if 0 <= r < len(self.files):
                del self.files[r]
        self._render_files()

    def _clear_files(self) -> None:
        self.files = []
        self._render_files()

    def _build_report(self):
        build_mode = "exe" if getattr(sys, "frozen", False) else "source"
        return qb.build_github_issue_url(
            self.subject_edit.text(),
            self.desc_edit.toPlainText(),
            self.contact_edit.text(),
            self.files,
            build_mode=build_mode,
            os_version=platform.platform(),
            edition="Lite",
        )

    def _open_issue(self) -> None:
        url, full_body, truncated = self._build_report()
        QGuiApplication.clipboard().setText(full_body)
        if truncated:
            self.status_label.setText("Report URL was long. The full report text is copied to the clipboard.")
        else:
            self.status_label.setText("Opening GitHub issue in your browser...")
        webbrowser.open(url)

    def _save_zip(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save report ZIP", "MTAModelForge_report.zip", "ZIP files (*.zip)")
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        _url, full_body, _trunc = self._build_report()
        try:
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("report.txt", full_body)
                for p in self.files:
                    try:
                        zf.write(p, os.path.join("files", os.path.basename(p)))
                    except OSError:
                        pass
        except Exception as exc:
            QMessageBox.critical(self, APP_TITLE, "Could not save the ZIP:\n%s" % exc)
            return
        self.status_label.setText("Saved ZIP: %s" % path)


# ---------------------------------------------------------------------------
# Settings (minimal)
# ---------------------------------------------------------------------------
class SettingsTab(QWidget):
    def __init__(self, win: "LiteWindow"):
        super().__init__()
        self.win = win

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        t = QLabel("Settings")
        t.setObjectName("heading")
        top.addWidget(t)
        top.addWidget(dim_label("Author and output folder. Saved once, used for every mod."))
        top.addStretch(1)
        root.addLayout(top)

        root.addWidget(section("Author name"))
        self.author_edit = QLineEdit()
        root.addWidget(self.author_edit)
        root.addWidget(section("Output folder"))
        orow = QHBoxLayout()
        orow.setSpacing(8)
        self.output_edit = QLineEdit()
        orow.addWidget(self.output_edit, 1)
        orow.addWidget(make_btn("Browse", slot=self._pick_output_dir))
        root.addLayout(orow)
        self.open_after = QCheckBox("Open the folder after save")
        root.addWidget(self.open_after)

        root.addWidget(section("Update check"))
        self.auto_toggle = QCheckBox("Check GitHub for a new release on start")
        root.addWidget(self.auto_toggle)
        root.addWidget(dim_label("Update repo (owner/name)"))
        self.repo_edit = QLineEdit()
        root.addWidget(self.repo_edit)
        urow = QHBoxLayout()
        urow.setSpacing(8)
        urow.addWidget(make_btn("Check now", slot=lambda: self.win.check_updates(False)))
        urow.addStretch(1)
        root.addLayout(urow)

        root.addWidget(section("Support"))
        sprow = QHBoxLayout()
        sprow.setSpacing(8)
        sprow.addWidget(make_btn("Report a Problem", slot=lambda: self.win.show_tab("report")))
        sprow.addWidget(dim_label("Open the report page to make a GitHub issue."))
        sprow.addStretch(1)
        root.addLayout(sprow)

        srow = QHBoxLayout()
        srow.setSpacing(8)
        srow.addWidget(make_btn("Save", primary=True, slot=self._save))
        srow.addStretch(1)
        root.addLayout(srow)
        self.status_label = dim_label("")
        root.addWidget(self.status_label)
        root.addStretch(1)
        note = dim_label("This whole app was made by an AI.")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(note)
        self._load()

    def _load(self) -> None:
        s = self.win.settings
        self.author_edit.setText(str(s.get("author") or ""))
        self.output_edit.setText(str(s.get("output_dir") or ""))
        self.open_after.setChecked(bool(s.get("open_after_save")))
        self.auto_toggle.setChecked(bool(s.get("check_updates_on_start")))
        self.repo_edit.setText(str(s.get("update_repo") or ""))

    def _pick_output_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "Choose the output folder",
            self.output_edit.text() or os.path.expanduser("~/Desktop"))
        if d:
            self.output_edit.setText(d)

    def _save(self) -> None:
        s = self.win.settings
        s.set("author", self.author_edit.text().strip())
        s.set("output_dir", self.output_edit.text().strip())
        s.set("open_after_save", bool(self.open_after.isChecked()))
        s.set("check_updates_on_start", bool(self.auto_toggle.isChecked()))
        s.set("update_repo", self.repo_edit.text().strip() or "homeless-sasquatch69/MTAModelForge")
        s.save()
        self.status_label.setText("Settings saved.")
        self.status_label.setStyleSheet("color: #35c07a;")
        self.win.on_settings_saved()

    def refresh_author(self) -> None:
        self._load()


# ---------------------------------------------------------------------------
# Window
# ---------------------------------------------------------------------------
class ReleaseChecker(QObject):
    finished = Signal(bool, str, str, str)  # ok, tag, url, error

    def check(self, repo: str) -> None:
        def run() -> None:
            ok = False
            tag = ""
            url = ""
            err = ""
            try:
                req = urllib.request.Request(
                    "https://api.github.com/repos/%s/releases/latest" % repo,
                    headers={"User-Agent": "MTAModelForgeLite",
                             "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                tag = str(data.get("tag_name") or "")
                url = str(data.get("html_url") or "")
                ok = True
            except Exception as exc:
                err = str(exc)
            self.finished.emit(ok, tag, url, err)
        threading.Thread(target=run, daemon=True).start()


def open_folder(folder: str) -> None:
    if not folder or not os.path.isdir(folder):
        return
    try:
        if sys.platform.startswith("win"):
            os.startfile(folder)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
    except Exception:
        pass


class LiteWindow(QMainWindow):
    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.settings = settings or Settings()
        self.setWindowTitle("%s — v%s" % (APP_TITLE, APP_VERSION))
        self.setWindowIcon(QIcon(qb.resource_path("icon.ico")))
        self.resize(1180, 780)
        self.setMinimumSize(980, 660)
        self._update_silent = True
        self._checker = ReleaseChecker(self)
        self._checker.finished.connect(self._on_release_checked)

        self._order = ["builder", "pack", "resources", "txd", "handling", "report", "settings"]
        self._labels = {
            "builder": "Builder",
            "pack": "Pack Builder",
            "resources": "Resources",
            "txd": "TXD Viewer",
            "handling": "Handling",
            "report": "Report a Problem",
            "settings": "Settings",
        }
        self._factories = {
            "builder": BuilderTab,
            "pack": PackTab,
            "resources": ResourcesTab,
            "txd": TxdTab,
            "handling": HandlingTab,
            "report": ReportTab,
            "settings": SettingsTab,
        }
        self._tabs = {}

        self._tab_widget = QTabWidget()
        self._tab_widget.setDocumentMode(True)
        for key in self._order:
            holder = QWidget()
            lay = QVBoxLayout(holder)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            self._tab_widget.addTab(holder, self._labels[key])
        self.setCentralWidget(self._tab_widget)
        self._tab_widget.currentChanged.connect(self._on_tab_changed)
        self._build_tab(0)
        if bool(self.settings.get("check_updates_on_start")):
            QTimer.singleShot(600, lambda: self.check_updates(True))

    def _build_tab(self, index: int) -> QWidget | None:
        if index < 0 or index >= len(self._order):
            return None
        key = self._order[index]
        page = self._tabs.get(key)
        if page is not None:
            return page
        holder = self._tab_widget.widget(index)
        page = self._factories[key](self)
        holder.layout().addWidget(page)
        self._tabs[key] = page
        if hasattr(page, "refresh_author"):
            page.refresh_author()
        return page

    def _on_tab_changed(self, index: int) -> None:
        self._build_tab(index)

    def show_tab(self, key: str) -> None:
        if key not in self._order:
            return
        index = self._order.index(key)
        self._tab_widget.setCurrentIndex(index)
        self._build_tab(index)

    def on_settings_saved(self) -> None:
        builder = self._tabs.get("builder")
        if builder is not None:
            builder.refresh_author()

    def check_updates(self, silent: bool) -> None:
        self._update_silent = bool(silent)
        repo = (self.settings.get("update_repo") or "").strip() or \
            "homeless-sasquatch69/MTAModelForge"
        self._checker.check(repo)

    def _on_release_checked(self, ok: bool, tag: str, url: str, err: str) -> None:
        if not ok:
            if not self._update_silent:
                QMessageBox.warning(self, APP_TITLE,
                                    "Could not check for updates:\n%s" % err)
            return
        if parse_version(tag) > parse_version(APP_VERSION):
            answer = QMessageBox.question(
                self, APP_TITLE,
                "A new version is available: %s\n\nOpen the release page?" % tag,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes and url:
                webbrowser.open(url)
        elif not self._update_silent:
            QMessageBox.information(
                self, APP_TITLE, "You have the latest version (v%s)." % APP_VERSION)


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("Sassyntha")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(LITE_QSS)
    win = LiteWindow(Settings())
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

"""MTA Model Forge - PySide6 desktop UI (v2.0.0).

Full PySide6 port of the Tkinter app. It keeps APP_VERSION at 2.0.0 and
reuses the backend logic (DFF auto-repair, meta.xml / client.lua output,
handling.cfg parsing, settings.json migration, resource and TXD parsing)
through qt_backend.py without importing tkinter.

Run:  python app_qt.py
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
from string import Template
from typing import Dict, Optional

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QObject,
    QPropertyAnimation,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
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
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import dff_view
import models_data as md
import qt_backend as qb
from qt_backend import (
    ACCENT_PRESETS,
    APP_TITLE,
    APP_VERSION,
    CHANGELOG,
    THEME_PRESETS,
    Settings,
    parse_version,
)

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def resource_path(name: str) -> str:
    return qb.resource_path(name)


def make_button(text: str, kind: str = "ghost", icon: Optional[str] = None,
                slot=None, width: Optional[int] = None) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        b.setIcon(QIcon(resource_path(os.path.join("icons", icon + ".png"))))
        b.setIconSize(QSize(16, 16))
    if slot is not None:
        b.clicked.connect(slot)
    if width:
        b.setFixedWidth(width)
    return b


def make_card(title: str, hint: Optional[str] = None):
    """Return (card_frame, body_vbox)."""
    card = QFrame()
    card.setObjectName("card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(16, 14, 16, 16)
    lay.setSpacing(8)
    head = QHBoxLayout()
    head.setSpacing(8)
    t = QLabel(title.upper())
    t.setObjectName("cardTitle")
    head.addWidget(t)
    if hint:
        h = QLabel(hint)
        h.setObjectName("cardHint")
        head.addWidget(h)
    head.addStretch(1)
    lay.addLayout(head)
    body = QVBoxLayout()
    body.setSpacing(8)
    lay.addLayout(body)
    return card, body


def make_header(title: str, hint: str, show_version: bool = False) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(24, 16, 24, 12)
    lay.setSpacing(12)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    lay.addWidget(t)
    h = QLabel(hint)
    h.setObjectName("pageHint")
    lay.addWidget(h)
    lay.addStretch(1)
    if show_version:
        v = QLabel("v" + APP_VERSION)
        v.setObjectName("pageHint")
        lay.addWidget(v)
    return w


def section_label(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("sectionLabel")
    return lbl


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class ClickableLabel(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


def switch_row(ui, toggle, text: str) -> QWidget:
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    lay.addWidget(toggle)
    lbl = ClickableLabel(text)
    lbl.setCursor(Qt.CursorShape.PointingHandCursor)
    lbl.clicked.connect(toggle.toggle)
    lay.addWidget(lbl)
    lay.addStretch(1)
    return row


def model_thumb_pixmap(path: str, max_width: int = 320, max_height: int = 120,
                       dpr: float = 1.0) -> Optional[QPixmap]:
    """Load a model thumbnail at the best quality for the screen."""
    if not path:
        return None
    img = QImage(path)
    if img.isNull() or img.width() <= 0 or img.height() <= 0:
        return None
    w, h = img.width(), img.height()
    if h <= 40:
        # Tiny vehicle / weapon sprites: enlarge up to 3x so they stay clear.
        scale = min(3.0, max_height / h, max_width / w)
    elif h > max_height:
        scale = max_height / h
    else:
        scale = 1.0
    if w * scale > max_width:
        scale = max_width / w
    dpr = max(1.0, float(dpr or 1.0))
    tw = max(1, int(round(w * scale * dpr)))
    th = max(1, int(round(h * scale * dpr)))
    out = img.scaled(tw, th, Qt.AspectRatioMode.IgnoreAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    pm = QPixmap.fromImage(out)
    pm.setDevicePixelRatio(dpr)
    return pm


def fmt_size(size: int) -> str:
    if size >= 1024 * 1024 * 1024:
        return "%.2f GB" % (size / (1024.0 ** 3))
    if size >= 1024 * 1024:
        return "%.2f MB" % (size / (1024.0 ** 2))
    if size >= 1024:
        return "%.1f KB" % (size / 1024.0)
    return "%d B" % size


# ---------------------------------------------------------------------------
# Theme manager (QSS built from presets + accent, applied to the QApplication)
# ---------------------------------------------------------------------------
_QSS_TEMPLATE = Template("""
* { font-family: "Segoe UI"; }
QMainWindow { background-color: $BG; }
QWidget#root, QWidget#page { background-color: $BG; color: $TEXT; }
QWidget { color: $TEXT; }

QLabel#pageTitle { font-size: 21px; font-weight: 600; color: $TEXT; }
QLabel#pageHint { font-size: 12px; color: $DIM; padding-bottom: 2px; }
QLabel#cardTitle { font-size: 11px; font-weight: 700; color: $ACCENT; letter-spacing: 1px; }
QLabel#cardHint { font-size: 11px; color: $DIM; }
QLabel#sectionLabel { font-size: 11px; font-weight: 700; color: $ACCENT; letter-spacing: 1px; }
QLabel#dim { color: $DIM; }
QLabel#muted { color: $DIM; font-size: 12px; }
QLabel#err { color: $RED; }
QLabel#warn { color: #f59e0b; font-size: 12px; }
QLabel#ok { color: $GREEN; }
QLabel#credit { color: $DIM; font-size: 10px; }
QLabel#brandTitle { font-size: 14px; font-weight: 600; color: $SIDEBAR_TEXT; }
QLabel#brandSub { font-size: 11px; color: $SIDEBAR_DIM; }
QLabel#sidebarSection { font-size: 10px; font-weight: 700; color: $SIDEBAR_DIM; letter-spacing: 1px; }
QLabel#sidebarVersion { font-size: 10px; color: $SIDEBAR_DIM; }
QLabel#logo_badge { background-color: $ACCENT; color: #ffffff; font-size: 17px;
                    font-weight: 700; border-radius: 9px; }
QLabel#titleLabel { color: $SIDEBAR_TEXT; font-size: 12px; font-weight: 600; }
QLabel#titleSub { color: $SIDEBAR_DIM; font-size: 11px; }
QLabel#badge_warn { background-color: #b45309; color: #ffffff;
                    font-size: 10px; font-weight: 600; border-radius: 5px; padding: 2px 6px; }
QLabel#toastTitle { color: $GREEN; font-size: 13px; font-weight: 600; }

QFrame#card { background-color: $PANEL; border: 1px solid $BORDER; border-radius: 12px; }
QFrame#chip, QFrame#row_card { background-color: $PANEL; border: 1px solid $BORDER; border-radius: 8px; }
QFrame#chip { background-color: $FIELD; }
QFrame#drop_zone { background-color: $FIELD; border: 1px dashed $BORDER; border-radius: 10px; }
QFrame#thumb_box { background-color: $FIELD; border: 1px solid $BORDER; border-radius: 8px; }
QFrame#drop_zone[dragging="true"] { border: 1px solid $ACCENT; background-color: $PANEL_ALT; }
QFrame#sidebar { background-color: $SIDEBAR_BG; border-right: 1px solid $BORDER; }
QFrame#title_bar { background-color: $SIDEBAR_BG; border-bottom: 1px solid $BORDER; }
QFrame#toast { background-color: $PANEL; border: 1px solid $ACCENT; border-radius: 10px; }
QFrame#stats_box { background-color: transparent; border: none; }

QStackedWidget#workspace { background-color: $BG; border: none; }
QScrollArea { border: none; background-color: transparent; }
QScrollArea > QWidget > QWidget { background-color: $BG; }

QPushButton { background-color: $BUTTON_BG; color: $TEXT; border: 1px solid $BORDER;
              border-radius: 7px; padding: 7px 14px; }
QPushButton:hover { background-color: $BUTTON_HOVER; }
QPushButton:pressed { background-color: $OUTLINE_HOVER; }
QPushButton:disabled { color: $DIM; background-color: $PANEL; }
QPushButton#primary { background-color: $ACCENT; color: #ffffff; border: 1px solid $ACCENT;
                      font-weight: 600; }
QPushButton#primary:hover { background-color: $ACCENT_HOVER; border-color: $ACCENT_HOVER; }
QPushButton#success { background-color: $GREEN; color: #ffffff; border: 1px solid $GREEN;
                      font-weight: 600; }
QPushButton#success:hover { background-color: $GREEN_HOVER; border-color: $GREEN_HOVER; }
QPushButton#outline { background-color: $OUTLINE_BG; border: 1px solid $BORDER; }
QPushButton#outline:hover { background-color: $OUTLINE_HOVER; }
QPushButton#ghost { background-color: transparent; border: 1px solid transparent; color: $DIM; }
QPushButton#ghost:hover { background-color: $BUTTON_BG; color: $TEXT; }
QPushButton#nav_btn { background-color: transparent; border: none;
                      border-left: 3px solid transparent; border-radius: 8px;
                      text-align: left; padding: 9px 10px; color: $SIDEBAR_DIM;
                      font-weight: 600; }
QPushButton#nav_btn:hover { background-color: $SIDEBAR_HOVER; color: $SIDEBAR_TEXT; }
QPushButton#nav_btn:checked { background-color: $SIDEBAR_ACTIVE; color: $SIDEBAR_TEXT;
                              border-left: 3px solid $ACCENT; }
QPushButton#tab_btn { background-color: transparent; border: none; border-radius: 6px;
                      padding: 6px 14px; color: $DIM; font-weight: 600; }
QPushButton#tab_btn:hover { background-color: $BUTTON_BG; color: $TEXT; }
QPushButton#tab_btn:checked { background-color: $OUTLINE_BG; color: $ACCENT; }
QPushButton#title_btn { background-color: transparent; border: none; border-radius: 0;
                        padding: 0; color: $SIDEBAR_DIM; }
QPushButton#title_btn:hover { background-color: $SIDEBAR_HOVER; color: $TEXT; }
QPushButton#close_btn { background-color: transparent; border: none; border-radius: 0;
                        padding: 0; color: $SIDEBAR_DIM; }
QPushButton#close_btn:hover { background-color: #e81123; color: #ffffff; }
QPushButton#chip_x { background-color: transparent; border: none; padding: 2px 6px; color: $DIM; }
QPushButton#chip_x:hover { background-color: $BUTTON_HOVER; color: $TEXT; }
QPushButton#small { padding: 4px 9px; font-size: 11px; }

QLineEdit, QPlainTextEdit, QComboBox, QListWidget {
    background-color: $FIELD; color: $TEXT; border: 1px solid $BORDER;
    border-radius: 6px; padding: 6px 8px;
    selection-background-color: $ACCENT; selection-color: #ffffff;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QListWidget:focus {
    border: 1px solid $ACCENT;
}
QLineEdit:disabled, QComboBox:disabled, QListWidget:disabled { color: $DIM; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background-color: $PANEL; color: $TEXT;
    border: 1px solid $BORDER; selection-background-color: $ACCENT; outline: none; }
QListWidget { outline: none; }
QListWidget::item { padding: 5px 6px; border-radius: 4px; }
QListWidget::item:hover { background-color: $SIDEBAR_HOVER; }
QListWidget::item:selected { background-color: $ACCENT; color: #ffffff; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background-color: $SCROLL_BG; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background-color: $ACCENT; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { height: 0; }

QCheckBox, QRadioButton { color: $TEXT; spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QCheckBox::indicator { border: 1px solid $BORDER; border-radius: 4px; background-color: $FIELD; }
QCheckBox::indicator:checked { background-color: $ACCENT; border-color: $ACCENT; }
QRadioButton::indicator { border: 1px solid $BORDER; border-radius: 8px; background-color: $FIELD; }
QRadioButton::indicator:checked { background-color: $ACCENT; border: 3px solid $FIELD; }

QToolTip { background-color: $TOOLTIP_BG; color: $TEXT; border: 1px solid $BORDER; padding: 4px; }
""")


class ThemeManager(QObject):
    changed = Signal(dict)

    def __init__(self):
        super().__init__()
        self.theme_name = "Midnight"
        self.accent = "#3b82f6"
        self.palette: Dict[str, str] = {}

    def apply(self, theme_name: Optional[str] = None, accent: Optional[str] = None) -> None:
        if theme_name is not None:
            self.theme_name = theme_name if theme_name in THEME_PRESETS else "Midnight"
        if accent is not None:
            self.accent = accent or "#3b82f6"
        preset = dict(THEME_PRESETS.get(self.theme_name, THEME_PRESETS["Midnight"]))
        ac = QColor(self.accent)
        if not ac.isValid():
            ac = QColor("#3b82f6")
            self.accent = "#3b82f6"
        hover = "#%02x%02x%02x" % (
            min(255, int(ac.red() + (255 - ac.red()) * 0.22)),
            min(255, int(ac.green() + (255 - ac.green()) * 0.22)),
            min(255, int(ac.blue() + (255 - ac.blue()) * 0.22)),
        )
        preset.update({
            "ACCENT": self.accent,
            "ACCENT_HOVER": hover,
            "GREEN": "#10b981",
            "GREEN_HOVER": "#34d399",
            "RED": "#ef4444",
        })
        self.palette = preset
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(_QSS_TEMPLATE.substitute(preset))
        self.changed.emit(preset)


# ---------------------------------------------------------------------------
# Animated toggle switch
# ---------------------------------------------------------------------------
class ToggleSwitch(QAbstractButton):
    def __init__(self, ui, checked: bool = False):
        super().__init__()
        self.ui = ui
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._offset = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(float(self._offset))
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _on_anim(self, value) -> None:
        self._offset = float(value)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.ui.theme.palette
        w, h = self.width(), self.height()
        off = QColor(pal.get("BORDER", "#1d2b3f"))
        on = QColor(pal.get("ACCENT", "#3b82f6"))
        t = self._offset
        col = QColor(
            int(off.red() + (on.red() - off.red()) * t),
            int(off.green() + (on.green() - off.green()) * t),
            int(off.blue() + (on.blue() - off.blue()) * t),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(0, 0, w, h, h / 2.0, h / 2.0)
        r = h - 6
        x = 3 + t * (w - r - 6)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(int(round(x)), 3, r, r)
        p.end()


# ---------------------------------------------------------------------------
# Drop zone
# ---------------------------------------------------------------------------
class DropZone(QFrame):
    pathsDropped = Signal(list)

    def __init__(self, title: str, hint: str):
        super().__init__()
        self.setObjectName("drop_zone")
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(3)
        t = QLabel(title)
        t.setObjectName("dropTitle")
        t.setStyleSheet("font-weight: 600;")
        h = QLabel(hint)
        h.setObjectName("dim")
        t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(t)
        lay.addWidget(h)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> None:
        self.actions.addWidget(widget)

    def _set_dragging(self, value: bool) -> None:
        self.setProperty("dragging", value)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_dragging(True)

    def dragLeaveEvent(self, event) -> None:
        self._set_dragging(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._set_dragging(False)
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        event.acceptProposedAction()
        if paths:
            self.pathsDropped.emit(paths)


# ---------------------------------------------------------------------------
# 3D preview widget (dff_view software renderer -> QPixmap)
# ---------------------------------------------------------------------------
class PreviewWidget(QWidget):
    def __init__(self, ui):
        super().__init__()
        self.ui = ui
        self.mesh = None
        self.yaw = -0.75
        self.pitch = 0.32
        self.zoom = 1.0
        self.message = "Load a DFF model to preview it here."
        self._pixmap: Optional[QPixmap] = None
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
        kind = self._kind
        if kind == "drag":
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
        pal = self.ui.theme.palette
        rect = self.rect().adjusted(0, 0, -1, -1)
        p.setBrush(QColor(pal.get("FIELD", "#0a111c")))
        p.setPen(QPen(QColor(pal.get("BORDER", "#1d2b3f")), 1))
        p.drawRoundedRect(rect, 8, 8)
        if self._pixmap is not None and not self._pixmap.isNull():
            x = (self.width() - self._pixmap.width()) // 2
            y = (self.height() - self._pixmap.height()) // 2
            p.drawPixmap(x, y, self._pixmap)
        else:
            p.setPen(QColor(pal.get("DIM", "#8fa3bf")))
            flags = int(Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value)
            p.drawText(rect.adjusted(16, 16, -16, -16), flags, self.message)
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
# Page base
# ---------------------------------------------------------------------------
class PageBase(QWidget):
    def __init__(self, ui):
        super().__init__()
        self.ui = ui
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def apply_theme(self, pal: Dict[str, str]) -> None:
        pass


# ---------------------------------------------------------------------------
# Builder page
# ---------------------------------------------------------------------------
class BuilderPage(PageBase):
    def __init__(self, ui):
        super().__init__(ui)
        self.txd_path = ""
        self.dff_path = ""
        self.col_path = ""
        self.selected_target = None  # (id, name)
        self.filtered = []
        self.mesh = None
        self._picked_text = "No model selected yet"
        self._picked_ok = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(make_header("Builder", "Turn a TXD and DFF into a ready MTA resource", True))

        body = QHBoxLayout()
        body.setContentsMargins(24, 0, 24, 0)
        body.setSpacing(16)
        root.addLayout(body, 1)

        # ---------------- left column (scrolls) ----------------
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(420)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 10, 12)
        left_lay.setSpacing(12)
        scroll.setWidget(left)
        body.addWidget(scroll, 11)

        # --- files card ---
        card, cv = make_card("MODEL FILES", "TXD + DFF (+ optional COL)")
        self.drop = DropZone("Drag & drop TXD, DFF and COL files here",
                             "Drop them from File Explorer.")
        self.drop.pathsDropped.connect(self._handle_file_paths)
        self.drop.add_action(make_button("Browse files", "outline", "browse", self._browse_files))
        self.drop.add_action(make_button("Clear", "ghost", None, self._clear_builder))
        cv.addWidget(self.drop)
        self.chips_box = QVBoxLayout()
        self.chips_box.setSpacing(6)
        cv.addLayout(self.chips_box)
        self.warn_label = QLabel("")
        self.warn_label.setObjectName("warn")
        self.warn_label.setWordWrap(True)
        self.warn_label.setVisible(False)
        cv.addWidget(self.warn_label)
        left_lay.addWidget(card)

        # --- model to replace card ---
        card, cv = make_card("MODEL TO REPLACE", "the game model this mod will replace")
        type_row = QHBoxLayout()
        type_row.setSpacing(8)
        tl = QLabel("Type")
        tl.setObjectName("dim")
        type_row.addWidget(tl)
        self.type_combo = QComboBox()
        self.type_combo.addItems(md.CATEGORIES)
        self.type_combo.setMinimumWidth(190)
        self.type_combo.currentIndexChanged.connect(self._on_type_change)
        type_row.addWidget(self.type_combo)
        sl = QLabel("Search")
        sl.setObjectName("dim")
        type_row.addWidget(sl)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Name or ID")
        self.search_edit.textChanged.connect(self._refresh_model_list)
        type_row.addWidget(self.search_edit, 1)
        cv.addLayout(type_row)

        self.custom_row = QWidget()
        cr = QHBoxLayout(self.custom_row)
        cr.setContentsMargins(0, 0, 0, 0)
        cr.setSpacing(8)
        cl = QLabel("Model ID")
        cl.setObjectName("dim")
        cr.addWidget(cl)
        self.custom_id_edit = QLineEdit()
        self.custom_id_edit.setFixedWidth(90)
        self.custom_id_edit.textChanged.connect(self._on_custom_id)
        cr.addWidget(self.custom_id_edit)
        self.custom_hint = QLabel("Any model ID (0 - %d)" % md.CUSTOM_ID_MAX)
        self.custom_hint.setObjectName("muted")
        cr.addWidget(self.custom_hint)
        cr.addStretch(1)
        self.custom_row.setVisible(False)
        cv.addWidget(self.custom_row)

        self.model_list = QListWidget()
        self.model_list.setFixedHeight(190)
        self.model_list.currentRowChanged.connect(self._on_model_pick)
        cv.addWidget(self.model_list)

        self.picked_label = QLabel("No model selected yet")
        cv.addWidget(self.picked_label)
        self.thumb_frame = QFrame()
        self.thumb_frame.setObjectName("thumb_box")
        self.thumb_frame.setFixedHeight(120)
        tf_lay = QVBoxLayout(self.thumb_frame)
        tf_lay.setContentsMargins(8, 8, 8, 8)
        self.thumb_label = QLabel()
        self.thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tf_lay.addWidget(self.thumb_label)
        self.thumb_frame.setVisible(False)
        cv.addWidget(self.thumb_frame)
        credit = QLabel("Images: MTA Wiki (wiki.multitheftauto.com)")
        credit.setObjectName("credit")
        cv.addWidget(credit)
        left_lay.addWidget(card)

        # --- mod details card ---
        card, cv = make_card("MOD DETAILS", "saved into meta.xml")
        nl = QLabel("Real model name (required)")
        nl.setObjectName("dim")
        cv.addWidget(nl)
        self.name_edit = QLineEdit()
        self.name_edit.textChanged.connect(self._update_summary)
        cv.addWidget(self.name_edit)
        self.author_label = QLabel("Author: not set")
        self.author_label.setObjectName("dim")
        cv.addWidget(self.author_label)
        self.summary_label = QLabel("No target model selected.")
        self.summary_label.setObjectName("muted")
        self.summary_label.setWordWrap(True)
        cv.addWidget(self.summary_label)
        left_lay.addWidget(card)

        # --- options card ---
        card, cv = make_card("OPTIONS", "quick toggles")
        self.opt_zip = ToggleSwitch(ui)
        self.opt_nocache = ToggleSwitch(ui)
        self.opt_col = ToggleSwitch(ui)
        self.opt_col.toggled.connect(lambda _v: self._update_warnings())
        opt_row = QHBoxLayout()
        opt_row.setSpacing(14)
        opt_row.addWidget(switch_row(ui, self.opt_zip, "Export as .zip"))
        opt_row.addWidget(switch_row(ui, self.opt_nocache, 'cache="false" (anti-rip)'))
        opt_row.addWidget(switch_row(ui, self.opt_col, "Use .col collision"))
        opt_row.addStretch(1)
        cv.addLayout(opt_row)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        ml = QLabel("Output mode")
        ml.setObjectName("dim")
        mode_row.addWidget(ml)
        self.radio_replace = QRadioButton("Standard replace")
        self.radio_newmodels = QRadioButton("Newmodels (engineRequestModel)")
        self.radio_replace.setChecked(True)
        mode_row.addWidget(self.radio_replace)
        mode_row.addWidget(self.radio_newmodels)
        mode_row.addStretch(1)
        cv.addLayout(mode_row)
        nh = QLabel("Newmodels needs the 'newmodels' resource on the MTA server.")
        nh.setObjectName("muted")
        nh.setWordWrap(True)
        cv.addWidget(nh)
        left_lay.addWidget(card)
        left_lay.addStretch(1)

        # ---------------- right column ----------------
        right_w = QWidget()
        right_lay = QVBoxLayout(right_w)
        right_lay.setContentsMargins(0, 0, 0, 12)
        right_lay.setSpacing(10)
        body.addWidget(right_w, 9)

        pcard = QFrame()
        pcard.setObjectName("card")
        pl = QVBoxLayout(pcard)
        pl.setContentsMargins(16, 14, 16, 16)
        pl.setSpacing(8)
        phead = QHBoxLayout()
        pt = QLabel("PREVIEW")
        pt.setObjectName("cardTitle")
        ph = QLabel("3D model + textures")
        ph.setObjectName("cardHint")
        phead.addWidget(pt)
        phead.addWidget(ph)
        phead.addStretch(1)
        pl.addLayout(phead)

        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        self._tab_buttons = {}
        for idx, (key, label) in enumerate((("3d", "3D Model"), ("tex", "Textures"))):
            b = QPushButton(label)
            b.setObjectName("tab_btn")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, k=key: self._show_tab(k))
            self._tab_group.addButton(b, idx)
            self._tab_buttons[key] = b
            tabs.addWidget(b)
        tabs.addStretch(1)
        pl.addLayout(tabs)

        self.preview_stack = QStackedWidget()
        self.preview = PreviewWidget(ui)
        self.preview_stack.addWidget(self.preview)
        tex_wrap = QWidget()
        tex_lay = QVBoxLayout(tex_wrap)
        tex_lay.setContentsMargins(0, 0, 0, 0)
        self.tex_info = QLabel("Pick a TXD file to see its textures.")
        self.tex_info.setObjectName("dim")
        self.tex_info.setWordWrap(True)
        self.tex_info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        tex_lay.addWidget(self.tex_info)
        self.preview_stack.addWidget(tex_wrap)
        pl.addWidget(self.preview_stack, 1)

        self.stats_label = QLabel("Triangles —  ·  Vertices —  ·  Parts —  ·  File size —")
        self.stats_label.setObjectName("dim")
        pl.addWidget(self.stats_label)
        self.preview_info = QLabel("Load a DFF file to see the model here. Drag to rotate, wheel to zoom.")
        self.preview_info.setObjectName("muted")
        self.preview_info.setWordWrap(True)
        pl.addWidget(self.preview_info)
        right_lay.addWidget(pcard, 1)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addWidget(make_button("Open Resources Folder", "outline", "browse", self._open_output_folder))
        self.save_btn = make_button("SAVE RESOURCE", "primary", "save", self._on_save)
        self.save_btn.setMinimumHeight(40)
        actions.addWidget(self.save_btn, 1)
        right_lay.addLayout(actions)

        # ---------------- status line ----------------
        status_wrap = QWidget()
        slay = QHBoxLayout(status_wrap)
        slay.setContentsMargins(28, 6, 28, 10)
        self.status_label = QLabel("Pick the files and the model to replace. "
                                   "Save writes meta.xml, client.lua and the model files.")
        self.status_label.setObjectName("dim")
        self.status_label.setWordWrap(True)
        slay.addWidget(self.status_label)
        root.addWidget(status_wrap)

        self._show_tab("3d")
        self._on_type_change()
        self._render_chips()
        self.refresh_author()

    # ---------------- state helpers ----------------
    def _set_status(self, text: str, color: Optional[str] = None) -> None:
        self.status_label.setText(text)
        pal = self.ui.theme.palette
        self.status_label.setStyleSheet("color: %s;" % (color or pal.get("DIM", "#8fa3bf")))

    def _set_picked(self, text: str, ok: bool) -> None:
        self._picked_text = text
        self._picked_ok = ok
        pal = self.ui.theme.palette
        color = pal.get("GREEN", "#10b981") if ok else pal.get("DIM", "#8fa3bf")
        self.picked_label.setStyleSheet("color: %s; font-weight: %s;" % (color, "600" if ok else "400"))
        self.picked_label.setText(text)

    def refresh_author(self) -> None:
        author = (self.ui.settings.get("author") or "").strip()
        pal = self.ui.theme.palette
        if author:
            self.author_label.setText("Author: %s    (change it in Settings)" % author)
            self.author_label.setStyleSheet("color: %s;" % pal.get("DIM", "#8fa3bf"))
        else:
            self.author_label.setText("Author: not set — open Settings and write it once.")
            self.author_label.setStyleSheet("color: %s;" % pal.get("RED", "#ef4444"))

    def apply_theme(self, pal: Dict[str, str]) -> None:
        self._set_picked(self._picked_text, self._picked_ok)
        self.refresh_author()
        self._update_summary()
        self.preview.update()

    # ---------------- tabs ----------------
    def _show_tab(self, key: str) -> None:
        if key not in self._tab_buttons:
            return
        self._tab_buttons[key].setChecked(True)
        self.preview_stack.setCurrentIndex(0 if key == "3d" else 1)

    # ---------------- file handling ----------------
    def _start_dir(self) -> str:
        for p in (self.dff_path, self.txd_path, self.col_path):
            if p and os.path.isfile(p):
                return os.path.dirname(p)
        out = (self.ui.settings.get("output_dir") or "").strip()
        if out and os.path.isdir(out):
            return out
        return os.path.expanduser("~/Desktop")

    def _browse_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose TXD, DFF and COL files", self._start_dir(),
            "MTA model files (*.txd *.dff *.col);;TXD files (*.txd);;"
            "DFF files (*.dff);;COL files (*.col);;All files (*.*)")
        if paths:
            self._handle_file_paths(paths)

    def _handle_file_paths(self, paths) -> None:
        unknown = []
        handled = False
        for p in paths or ():
            if not os.path.isfile(p):
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext == ".txd":
                self.txd_path = p
                self._update_texture_tab()
                handled = True
            elif ext == ".dff":
                self._set_dff(p)
                handled = True
            elif ext == ".col":
                self.col_path = p
                self.opt_col.setChecked(True)
                handled = True
            else:
                unknown.append(os.path.basename(p))
        if handled:
            self._after_files_changed()
            base = os.path.basename(self.dff_path or self.txd_path or self.col_path or "")
            self._set_status("Files loaded: %s" % base)
        if unknown:
            self._set_status("Unsupported file type: " + ", ".join(unknown) +
                             " (use .txd, .dff or .col)", self.ui.theme.palette.get("RED"))

    def _set_dff(self, path: str) -> None:
        self.dff_path = path
        size_mb = os.path.getsize(path) / (1024 * 1024)
        mesh = self.preview.load(path)
        self.mesh = mesh
        if mesh:
            sx, sy, sz = mesh["size"]
            self.stats_label.setText(
                "Triangles %s  ·  Vertices %s  ·  Parts %s  ·  File size %.2f MB" % (
                    f"{mesh['tri_count']:,}", f"{mesh['vert_count']:,}",
                    mesh["geometry_count"], size_mb))
            self.preview_info.setText(
                "Size: %.2f × %.2f × %.2f m (X × Y × Z). Drag to rotate, wheel to zoom." % (sx, sy, sz))
        else:
            self.stats_label.setText(
                "Triangles —  ·  Vertices —  ·  Parts —  ·  File size %.2f MB" % size_mb)
            self.preview_info.setText(
                "Preview not available for this file. You can still save the mod.")

    def _clear_file(self, kind: str) -> None:
        if kind == "TXD":
            self.txd_path = ""
            self._update_texture_tab()
        elif kind == "DFF":
            self.dff_path = ""
            self.mesh = None
            self.stats_label.setText("Triangles —  ·  Vertices —  ·  Parts —  ·  File size —")
            self.preview.set_message("Load a DFF model to preview it here.")
            self.preview_info.setText(
                "Load a DFF file to see the model here. Drag to rotate, wheel to zoom.")
        else:
            self.col_path = ""
            self.opt_col.setChecked(False)
        self._after_files_changed()

    def _clear_builder(self) -> None:
        self.txd_path = ""
        self.dff_path = ""
        self.col_path = ""
        self.mesh = None
        self.selected_target = None
        self.custom_id_edit.blockSignals(True)
        self.custom_id_edit.setText("")
        self.custom_id_edit.blockSignals(False)
        self.search_edit.blockSignals(True)
        self.search_edit.setText("")
        self.search_edit.blockSignals(False)
        self.name_edit.setText("")
        self.opt_zip.setChecked(False)
        self.opt_nocache.setChecked(False)
        self.opt_col.setChecked(False)
        self.radio_replace.setChecked(True)
        self.preview.set_message("Load a DFF model to preview it here.")
        self.stats_label.setText("Triangles —  ·  Vertices —  ·  Parts —  ·  File size —")
        self.preview_info.setText("Load a DFF file to see the model here. Drag to rotate, wheel to zoom.")
        self.model_list.blockSignals(True)
        self.model_list.clear()
        self.model_list.blockSignals(False)
        self._set_picked("No model selected yet", False)
        self.thumb_frame.setVisible(False)
        self._update_texture_tab()
        self._render_chips()
        self._update_warnings()
        self._update_summary()
        self._set_status("Builder cleared.")

    def _render_chips(self) -> None:
        clear_layout(self.chips_box)
        any_chip = False
        for kind, path in (("TXD", self.txd_path), ("DFF", self.dff_path),
                           ("COL", self.col_path)):
            if not path or not os.path.isfile(path):
                continue
            any_chip = True
            row = QFrame()
            row.setObjectName("chip")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 4, 6, 4)
            rl.setSpacing(8)
            kl = QLabel(kind)
            kl.setStyleSheet("color: %s; font-weight: 700;" % self.ui.theme.palette.get("ACCENT", "#3b82f6"))
            kl.setFixedWidth(34)
            rl.addWidget(kl)
            nl = QLabel(os.path.basename(path))
            rl.addWidget(nl)
            sl = QLabel("%.2f MB" % (os.path.getsize(path) / (1024 * 1024)))
            sl.setObjectName("dim")
            rl.addWidget(sl)
            if kind == "TXD" and os.path.getsize(path) > 10 * 1024 * 1024:
                badge = QLabel(">10 MB")
                badge.setObjectName("badge_warn")
                rl.addWidget(badge)
            rl.addStretch(1)
            rm = make_button("✕", "chip_x", None, lambda k=kind: self._clear_file(k))
            rl.addWidget(rm)
            self.chips_box.addWidget(row)
        if not any_chip:
            lbl = QLabel("No files loaded yet.")
            lbl.setObjectName("muted")
            self.chips_box.addWidget(lbl)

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
        if self.opt_col.isChecked() and not (self.col_path and os.path.isfile(self.col_path)):
            msgs.append("The .col collision option is on, but no COL file is loaded.")
        self.warn_label.setText("\n".join(msgs))
        self.warn_label.setVisible(bool(msgs))

    def _update_texture_tab(self) -> None:
        if self.txd_path and os.path.isfile(self.txd_path):
            self.tex_info.setText(
                "%s\n%.2f MB\n\nUse the TXD Viewer in the sidebar for the full texture list." % (
                    os.path.basename(self.txd_path),
                    os.path.getsize(self.txd_path) / (1024 * 1024)))
        else:
            self.tex_info.setText("Pick a TXD file to see its textures.")

    def _after_files_changed(self) -> None:
        self._render_chips()
        self._auto_match_from_files()
        self._update_warnings()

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
                    self._update_summary()
                    self._set_status("Auto-matched model: %s (ID %s) from the file name." % (name, vid))
                    return

    # ---------------- model picker ----------------
    def _on_type_change(self, *_args) -> None:
        cat = self.type_combo.currentText()
        self.selected_target = None
        self.thumb_frame.setVisible(False)
        custom = (cat == md.CATEGORY_CUSTOM)
        self.custom_row.setVisible(custom)
        self.search_edit.setEnabled(not custom)
        self.model_list.setEnabled(not custom)
        if custom:
            self._on_custom_id()
        else:
            self._refresh_model_list()
            self._set_picked("No model selected yet", False)
        self._update_summary()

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
        self._set_picked("Selected: %s  ·  ID %s" % (name, vid), True)
        path = qb.thumb_path(vid)
        pm = model_thumb_pixmap(path, 320, 104, self.devicePixelRatioF())
        if pm is not None and not pm.isNull():
            self.thumb_label.setPixmap(pm)
            self.thumb_frame.setVisible(True)
        else:
            self.thumb_frame.setVisible(False)
        self._update_summary()

    def _on_custom_id(self, *_args) -> None:
        self.thumb_frame.setVisible(False)
        txt = self.custom_id_edit.text().strip()
        if txt.isdigit():
            vid = int(txt)
            if md.CUSTOM_ID_MIN <= vid <= md.CUSTOM_ID_MAX:
                self.selected_target = (vid, "Custom model")
                self._set_picked("Selected: custom model  ·  ID %d" % vid, True)
                self._update_summary()
                return
        self.selected_target = None
        if self.type_combo.currentText() == md.CATEGORY_CUSTOM:
            self._set_picked("Enter a valid model ID (0 - %d)" % md.CUSTOM_ID_MAX, False)
        self._update_summary()

    def _update_summary(self, *_args) -> None:
        pal = self.ui.theme.palette
        if not self.selected_target:
            self.summary_label.setText("No target model selected.")
            self.summary_label.setStyleSheet("color: %s;" % pal.get("DIM", "#8fa3bf"))
            return
        vid, name = self.selected_target
        mod_name = self.name_edit.text().strip() or "(write the real model name)"
        self.summary_label.setText("Will replace: %s (ID %s)  →  %s" % (name, vid, mod_name))
        self.summary_label.setStyleSheet("color: %s;" % pal.get("ACCENT", "#3b82f6"))

    # ---------------- output folder / save ----------------
    def _open_output_folder(self) -> None:
        out = (self.ui.settings.get("output_dir") or "").strip()
        if not out or not os.path.isdir(out):
            d = QFileDialog.getExistingDirectory(
                self, "Choose the resources folder", os.path.expanduser("~/Desktop"))
            if not d:
                return
            out = d
            self.ui.settings.set("output_dir", out)
            self.ui.settings.save()
        self.ui.open_folder(out)

    def _on_save(self) -> None:
        settings = self.ui.settings
        author = (settings.get("author") or "").strip()
        mod_name = self.name_edit.text().strip()

        if not self.txd_path or not os.path.isfile(self.txd_path):
            QMessageBox.warning(self, APP_TITLE, "Choose a TXD file first.")
            return
        if not self.dff_path or not os.path.isfile(self.dff_path):
            QMessageBox.warning(self, APP_TITLE, "Choose a DFF file first.")
            return
        use_col = bool(self.opt_col.isChecked())
        if use_col and (not self.col_path or not os.path.isfile(self.col_path)):
            QMessageBox.warning(self, APP_TITLE,
                                "The .col collision option is on. Add a COL file or turn the option off.")
            return
        if not self.selected_target:
            QMessageBox.warning(self, APP_TITLE, "Pick the model to replace from the list.")
            return
        if not mod_name:
            QMessageBox.warning(self, APP_TITLE, "Write the real model name. It is required.")
            self.name_edit.setFocus()
            return
        if not author:
            QMessageBox.information(
                self, APP_TITLE,
                "Set your author name once in Settings. It is saved for next time.")
            self.ui.show_page("settings")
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

        self._set_status("Saved: %s" % folder, self.ui.theme.palette.get("GREEN"))
        if settings.get("open_after_save"):
            self.ui.open_folder(folder)
        self.ui.show_toast(res_name, folder)

    def _ask_resource_name(self, initial: str):
        text, ok = QInputDialog.getText(self, APP_TITLE, "Resource name:", text=initial)
        if not ok:
            return None
        return text


# ---------------------------------------------------------------------------
# Pack Builder page
# ---------------------------------------------------------------------------
class PackBuilderPage(PageBase):
    def __init__(self, ui):
        super().__init__(ui)
        self.rows = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(make_header("Pack Builder", "Build one resource from many TXD / DFF pairs"))

        body = QVBoxLayout()
        body.setContentsMargins(24, 0, 24, 12)
        body.setSpacing(10)
        root.addLayout(body, 1)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(make_button("Add Files", "outline", "browse", self._browse))
        bar.addWidget(make_button("Clear", "ghost", None, self._clear))
        nl = QLabel("Pack name (required)")
        nl.setObjectName("dim")
        bar.addWidget(nl)
        self.name_edit = QLineEdit()
        self.name_edit.setFixedWidth(220)
        bar.addWidget(self.name_edit)
        bar.addStretch(1)
        self.build_btn = make_button("BUILD PACK", "primary", "save", self._build)
        self.build_btn.setMinimumHeight(38)
        bar.addWidget(self.build_btn)
        body.addLayout(bar)

        self.drop = DropZone("Drop many TXD, DFF and COL files here",
                             "Drop them from File Explorer. Pairs with the same file name go into one row.")
        self.drop.pathsDropped.connect(self._add_paths)
        body.addWidget(self.drop)

        header = QHBoxLayout()
        header.setSpacing(8)
        for text, width in (("Use", 44), ("Model ID", 84), ("Name", 130),
                            ("TXD", 190), ("DFF", 190), ("Warning", 140)):
            lbl = QLabel(text)
            lbl.setObjectName("dim")
            lbl.setFixedWidth(width)
            header.addWidget(lbl)
        header.addStretch(1)
        body.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_wrap = QWidget()
        self.rows_box = QVBoxLayout(self.rows_wrap)
        self.rows_box.setContentsMargins(0, 0, 10, 8)
        self.rows_box.setSpacing(6)
        self.rows_box.addStretch(1)
        scroll.setWidget(self.rows_wrap)
        body.addWidget(scroll, 1)

        self.status_label = QLabel(
            "Add TXD / DFF pairs, set a model ID for each row, then Build Pack.")
        self.status_label.setObjectName("dim")
        self.status_label.setWordWrap(True)
        body.addWidget(self.status_label)
        self._render_rows()

    def _set_status(self, text: str, color: Optional[str] = None) -> None:
        self.status_label.setText(text)
        pal = self.ui.theme.palette
        self.status_label.setStyleSheet("color: %s;" % (color or pal.get("DIM", "#8fa3bf")))

    def apply_theme(self, pal: Dict[str, str]) -> None:
        self._render_rows()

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
            self._set_status("%d rows in the queue." % len(self.rows))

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
        self._set_status("Queue cleared.")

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
        # Remove all row widgets (keep the trailing stretch).
        while self.rows_box.count() > 1:
            item = self.rows_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            elif item.layout() is not None:
                clear_layout(item.layout())
        if not self.rows:
            empty = QLabel("No files in the queue yet. Click Add Files.")
            empty.setObjectName("muted")
            self.rows_box.insertWidget(0, empty)
            return
        pal = self.ui.theme.palette
        for idx, row in enumerate(self.rows):
            frame = QFrame()
            frame.setObjectName("row_card")
            h = QHBoxLayout(frame)
            h.setContentsMargins(10, 6, 10, 6)
            h.setSpacing(8)

            sw = ToggleSwitch(self.ui, row["enabled"])
            sw.toggled.connect(lambda v, r=row: r.__setitem__("enabled", bool(v)))
            sw.setFixedWidth(40)
            h.addWidget(sw)

            id_edit = QLineEdit(row["id"])
            id_edit.setFixedWidth(76)
            h.addWidget(id_edit)

            name_lbl = QLabel(row["model_name"] or "Custom")
            name_lbl.setFixedWidth(130)
            h.addWidget(name_lbl)

            txd_lbl = QLabel(self._file_text(row["txd_path"]))
            txd_lbl.setStyleSheet("color: %s;" % (pal.get("TEXT") if row["txd_path"] else pal.get("RED")))
            txd_lbl.setFixedWidth(190)
            h.addWidget(txd_lbl)

            dff_lbl = QLabel(self._file_text(row["dff_path"]))
            dff_lbl.setStyleSheet("color: %s;" % (pal.get("TEXT") if row["dff_path"] else pal.get("RED")))
            dff_lbl.setFixedWidth(190)
            h.addWidget(dff_lbl)

            warn = QLabel("")
            warn.setObjectName("warn")
            warn.setFixedWidth(140)
            h.addWidget(warn)
            h.addStretch(1)

            rm = make_button("Remove", "ghost", None, lambda r=row: self._remove(r))
            rm.setObjectName("small")
            h.addWidget(rm)

            def refresh(_text=None, r=row, lbl=warn):
                lbl.setText(" · ".join(self._warnings(r)))

            def on_id_changed(text, r=row, lbl=warn):
                r["id"] = text
                lbl.setText(" · ".join(self._warnings(r)))

            id_edit.textChanged.connect(on_id_changed)
            refresh()
            self.rows_box.insertWidget(idx, frame)

        # keep stretch last
        self.rows_box.addStretch(1) if self.rows_box.count() == 0 else None

    def _build(self) -> None:
        settings = self.ui.settings
        author = (settings.get("author") or "").strip()
        if not author:
            QMessageBox.information(
                self, APP_TITLE,
                "Set your author name once in Settings. It is saved for next time.")
            self.ui.show_page("settings")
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
            QMessageBox.warning(self, APP_TITLE,
                                "Add at least one enabled row with a TXD and a DFF.")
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
        self._set_status("Saved: %s  (%d models)" % (folder, len(entries)))
        if settings.get("open_after_save"):
            self.ui.open_folder(folder)
        self.ui.show_toast(res_name, folder)

    def _ask_resource_name(self, initial: str):
        text, ok = QInputDialog.getText(self, APP_TITLE, "Resource name:", text=initial)
        if not ok:
            return None
        return text


# ---------------------------------------------------------------------------
# Resources page
# ---------------------------------------------------------------------------
class ResourcesPage(PageBase):
    def __init__(self, ui):
        super().__init__(ui)
        self.data = None
        self.entries = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(make_header("Resources", "Open and edit an existing MTA resource folder"))

        body = QVBoxLayout()
        body.setContentsMargins(24, 0, 24, 12)
        body.setSpacing(10)
        root.addLayout(body, 1)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.folder_label = QLabel("No resource folder open")
        self.folder_label.setObjectName("dim")
        bar.addWidget(self.folder_label, 1)
        self.info_label = QLabel("")
        self.info_label.setStyleSheet("font-weight: 600;")
        bar.addWidget(self.info_label)
        bar.addWidget(make_button("Open Resource Folder", "outline", "browse", self._browse))
        body.addLayout(bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_wrap = QWidget()
        self.rows_box = QVBoxLayout(self.rows_wrap)
        self.rows_box.setContentsMargins(0, 0, 10, 8)
        self.rows_box.setSpacing(6)
        self.rows_box.addStretch(1)
        scroll.setWidget(self.rows_wrap)
        body.addWidget(scroll, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.status_label = QLabel("Open a resource folder to edit its models.")
        self.status_label.setObjectName("dim")
        self.status_label.setWordWrap(True)
        foot.addWidget(self.status_label, 1)
        foot.addWidget(make_button("Add Entry", "ghost", None, self._add_entry))
        foot.addWidget(make_button("SAVE RESOURCE", "primary", "save", self._save))
        body.addLayout(foot)
        self._render_rows()

    def _set_info(self) -> None:
        pal = self.ui.theme.palette
        self.info_label.setStyleSheet("color: %s; font-weight: 600;" % pal.get("ACCENT", "#3b82f6"))

    def apply_theme(self, pal: Dict[str, str]) -> None:
        self._set_info()
        self._render_rows()

    def _set_status(self, text: str, color: Optional[str] = None) -> None:
        self.status_label.setText(text)
        pal = self.ui.theme.palette
        self.status_label.setStyleSheet("color: %s;" % (color or pal.get("DIM", "#8fa3bf")))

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
        self._set_info()
        self.entries = [self._make_entry(e) for e in data["entries"]]
        self._render_rows()
        self._set_status("Loaded: %s" % folder)

    @staticmethod
    def _make_entry(e):
        txd = e.get("txd_path", "")
        dff = e.get("dff_path", "")
        col = e.get("col_path", "")
        return {
            "id": str(e.get("id", "")),
            "txd_path": txd, "dff_path": dff, "col_path": col,
        }

    def _render_rows(self) -> None:
        while self.rows_box.count() > 1:
            item = self.rows_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if self.data is None:
            lbl = QLabel("No resource open. Click Open Resource Folder.")
            lbl.setObjectName("muted")
            self.rows_box.insertWidget(0, lbl)
            return
        if not self.entries:
            lbl = QLabel("No models in this resource. Click Add Entry.")
            lbl.setObjectName("muted")
            self.rows_box.insertWidget(0, lbl)
            return
        pal = self.ui.theme.palette
        for idx, entry in enumerate(self.entries):
            frame = QFrame()
            frame.setObjectName("row_card")
            h = QHBoxLayout(frame)
            h.setContentsMargins(10, 6, 10, 6)
            h.setSpacing(8)
            ml = QLabel("Model ID")
            ml.setObjectName("dim")
            h.addWidget(ml)
            id_edit = QLineEdit(entry["id"])
            id_edit.setFixedWidth(76)
            id_edit.textChanged.connect(lambda t, e=entry: e.__setitem__("id", t))
            h.addWidget(id_edit)
            for kind, label in (("txd", "TXD"), ("dff", "DFF"), ("col", "COL")):
                kl = QLabel(label)
                kl.setStyleSheet("color: %s; font-weight: 700;" % pal.get("ACCENT", "#3b82f6"))
                h.addWidget(kl)
                path = entry.get(kind + "_path", "")
                name = os.path.basename(path) if path else "No " + label
                nl = QLabel(name)
                nl.setFixedWidth(130)
                h.addWidget(nl)
                h.addWidget(make_button("Swap", "small", None,
                                        lambda e=entry, k=kind: self._swap(e, k)))
            h.addStretch(1)
            h.addWidget(make_button("Remove", "small", None,
                                    lambda e=entry: self._remove(e)))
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
        self._set_status("Changed %s file for model ID %s. Save to apply." % (
            kind.upper(), entry.get("id") or "?"))

    def _add_entry(self) -> None:
        if self.data is None:
            QMessageBox.information(self, APP_TITLE, "Open a resource folder first.")
            return
        self.entries.append(self._make_entry({}))
        self._render_rows()
        self._set_status("Added an entry. Set its model ID and pick TXD / DFF files.")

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
        self._set_status("Saved: %s (%d models)" % (folder, len(out)))
        self.ui.show_toast(os.path.basename(os.path.normpath(folder)), folder)


# ---------------------------------------------------------------------------
# TXD Viewer page
# ---------------------------------------------------------------------------
class TxdPage(PageBase):
    LARGE_LIMIT = 1024
    THUMB_LIMIT = 1024
    MAX_THUMBS = 80

    def __init__(self, ui):
        super().__init__(ui)
        self.path = ""
        self.textures = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(make_header("TXD Viewer", "Inspect the textures in a TXD file"))

        body = QVBoxLayout()
        body.setContentsMargins(24, 0, 24, 12)
        body.setSpacing(10)
        root.addLayout(body, 1)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.path_label = QLabel("No TXD file selected")
        self.path_label.setObjectName("dim")
        bar.addWidget(self.path_label, 1)
        self.info_label = QLabel("Pick a .txd file to list its textures.")
        self.info_label.setObjectName("dim")
        bar.addWidget(self.info_label)
        bar.addWidget(make_button("Browse TXD", "outline", "browse", self._browse))
        body.addLayout(bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_wrap = QWidget()
        self.grid = QGridLayout(self.grid_wrap)
        self.grid.setContentsMargins(0, 0, 10, 8)
        self.grid.setSpacing(10)
        self.scroll.setWidget(self.grid_wrap)
        body.addWidget(self.scroll, 1)
        self._render()

    def apply_theme(self, pal: Dict[str, str]) -> None:
        self._render()

    def _browse(self) -> None:
        start = os.path.dirname(self.path) if self.path else os.path.expanduser("~/Desktop")
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose the TXD file", start,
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
        pal = self.ui.theme.palette
        self.info_label.setStyleSheet("color: %s; font-weight: 600;" % pal.get("ACCENT", "#3b82f6"))
        if not self.textures:
            lbl = QLabel("No textures to show.")
            lbl.setObjectName("muted")
            self.grid.addWidget(lbl, 0, 0)
            return
        cols = 4
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)
        count = min(len(self.textures), self.MAX_THUMBS)
        for i in range(count):
            tex = self.textures[i]
            card = QFrame()
            card.setObjectName("card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(10, 10, 10, 8)
            lay.setSpacing(4)
            thumb = QLabel()
            thumb.setFixedSize(96, 96)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pm = self._thumb_pixmap(tex)
            if pm is not None:
                thumb.setPixmap(pm)
            else:
                thumb.setObjectName("muted")
                thumb.setText("No thumbnail")
            lay.addWidget(thumb, 0, Qt.AlignmentFlag.AlignLeft)
            nl = QLabel(tex["name"])
            nl.setWordWrap(True)
            nl.setStyleSheet("font-weight: 600;")
            lay.addWidget(nl)
            kb = tex["size"] / 1024.0
            size_txt = ("%.1f KB" % kb) if kb < 1024 else ("%.2f MB" % (kb / 1024.0))
            il = QLabel("%d × %d  ·  %s\n%s" % (
                tex["width"], tex["height"], tex["format"], size_txt))
            il.setObjectName("dim")
            il.setWordWrap(True)
            lay.addWidget(il)
            if tex["width"] > self.LARGE_LIMIT or tex["height"] > self.LARGE_LIMIT:
                badge = QLabel("Large texture (>1024 px)")
                badge.setObjectName("badge_warn")
                lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)
            lay.addStretch(1)
            self.grid.addWidget(card, i // cols, i % cols)
        if len(self.textures) > self.MAX_THUMBS:
            lbl = QLabel("Showing the first %d of %d textures." % (self.MAX_THUMBS, len(self.textures)))
            lbl.setObjectName("dim")
            self.grid.addWidget(lbl, count // cols + 1, 0, 1, cols)

    def _thumb_pixmap(self, tex) -> Optional[QPixmap]:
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
        dpr = max(1.0, float(self.devicePixelRatioF() or 1.0))
        size = int(round(96 * dpr))
        pm = QPixmap.fromImage(img).scaled(
            size, size, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        return pm


# ---------------------------------------------------------------------------
# Handling page
# ---------------------------------------------------------------------------
class HandlingPage(PageBase):
    def __init__(self, ui):
        super().__init__(ui)
        self.lua_text = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(make_header("Handling", "handling.cfg line → readable stats + handling.lua"))

        body = QHBoxLayout()
        body.setContentsMargins(24, 0, 24, 12)
        body.setSpacing(16)
        root.addLayout(body, 1)

        # left: paste box
        lcard, lv = make_card("HANDLING.CFG LINE", "paste one line")
        hint = QLabel("Paste a raw GTA:SA handling.cfg line (or type it).")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        lv.addWidget(hint)
        self.input = QPlainTextEdit()
        self.input.setFont(QFont("Consolas", 10))
        self.input.setMinimumHeight(220)
        self.input.setPlaceholderText("INFERNUS 1400.0 3000.0 ...")
        self.input.textChanged.connect(self._update)
        lv.addWidget(self.input, 1)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addWidget(make_button("Paste sample", "ghost", None, self._sample))
        btn_row.addWidget(make_button("Clear", "ghost", None, self._clear))
        btn_row.addStretch(1)
        lv.addLayout(btn_row)
        body.addWidget(lcard, 1)

        # right: stats + lua
        right = QVBoxLayout()
        right.setSpacing(10)
        body.addLayout(right, 1)

        scard, sv = make_card("PARSED STATS", "main values")
        self.stats_box = QGridLayout()
        self.stats_box.setHorizontalSpacing(10)
        self.stats_box.setVerticalSpacing(3)
        sv.addLayout(self.stats_box)
        self.stats_hint = QLabel("Paste a handling.cfg line to see its stats.")
        self.stats_hint.setObjectName("dim")
        self.stats_hint.setWordWrap(True)
        sv.addWidget(self.stats_hint)
        right.addWidget(scard)

        lcard2, lv2 = make_card("HANDLING.LUA", "setVehicleHandling")
        top = QHBoxLayout()
        top.setSpacing(8)
        ml = QLabel("Model ID")
        ml.setObjectName("dim")
        top.addWidget(ml)
        self.model_edit = QLineEdit("411")
        self.model_edit.setFixedWidth(80)
        self.model_edit.textChanged.connect(self._update)
        top.addWidget(self.model_edit)
        top.addStretch(1)
        top.addWidget(make_button("Copy Lua", "outline", None, self._copy))
        lv2.addLayout(top)
        self.lua_view = QPlainTextEdit()
        self.lua_view.setFont(QFont("Consolas", 10))
        self.lua_view.setReadOnly(True)
        self.lua_view.setMinimumHeight(180)
        lv2.addWidget(self.lua_view, 1)
        self.copy_info = QLabel("")
        self.copy_info.setObjectName("ok")
        lv2.addWidget(self.copy_info)
        right.addWidget(lcard2, 1)

    def apply_theme(self, pal: Dict[str, str]) -> None:
        self.stats_hint.setStyleSheet("color: %s;" % pal.get("DIM", "#8fa3bf"))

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
        pal = self.ui.theme.palette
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
            ll = QLabel(label)
            ll.setObjectName("dim")
            vv = QLabel(value)
            vv.setStyleSheet("font-weight: 600;")
            self.stats_box.addWidget(ll, r // 2, (r % 2) * 2)
            self.stats_box.addWidget(vv, r // 2, (r % 2) * 2 + 1)
        self.lua_text = qb.render_handling_lua(data, self.model_edit.text().strip())
        self.lua_view.setPlainText(self.lua_text)
        self.copy_info.setText("")


# ---------------------------------------------------------------------------
# Report a Problem page
# ---------------------------------------------------------------------------
class ReportPage(PageBase):
    def __init__(self, ui):
        super().__init__(ui)
        self.files = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(make_header("Report a Problem",
                                   "Open a pre-filled GitHub issue, or save a ZIP"))

        body = QVBoxLayout()
        body.setContentsMargins(24, 0, 24, 12)
        body.setSpacing(12)
        root.addLayout(body, 1)

        card, cv = make_card("REPORT", "issue text")
        sl = QLabel("Subject")
        sl.setObjectName("dim")
        cv.addWidget(sl)
        self.subject_edit = QLineEdit()
        self.subject_edit.setPlaceholderText("Short title")
        cv.addWidget(self.subject_edit)
        dl = QLabel("Description")
        dl.setObjectName("dim")
        cv.addWidget(dl)
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText("What happened? What did you expect?")
        self.desc_edit.setMinimumHeight(130)
        cv.addWidget(self.desc_edit)
        cl = QLabel("Contact (optional)")
        cl.setObjectName("dim")
        cv.addWidget(cl)
        self.contact_edit = QLineEdit()
        cv.addWidget(self.contact_edit)
        body.addWidget(card)

        card2, cv2 = make_card("FILES", "attach logs, screenshots or model files")
        self.drop = DropZone("Drag & drop files to attach",
                             "They are listed on the issue. Attach them again in the issue box.")
        self.drop.pathsDropped.connect(self._add_paths)
        self.drop.add_action(make_button("Add Files", "outline", "browse", self._browse))
        self.drop.add_action(make_button("Remove Selected", "ghost", None, self._remove_selected))
        self.drop.add_action(make_button("Clear", "ghost", None, self._clear_files))
        cv2.addWidget(self.drop)
        self.file_list = QListWidget()
        self.file_list.setFixedHeight(110)
        cv2.addWidget(self.file_list)
        body.addWidget(card2)

        foot = QHBoxLayout()
        foot.setSpacing(10)
        self.status_label = QLabel("GitHub issues are public. Do not share private info.")
        self.status_label.setObjectName("dim")
        self.status_label.setWordWrap(True)
        foot.addWidget(self.status_label, 1)
        foot.addWidget(make_button("Save ZIP", "outline", None, self._save_zip))
        foot.addWidget(make_button("Open GitHub Issue", "primary", "info", self._open_issue))
        body.addLayout(foot)

    def _set_status(self, text: str, color: Optional[str] = None) -> None:
        self.status_label.setText(text)
        pal = self.ui.theme.palette
        self.status_label.setStyleSheet("color: %s;" % (color or pal.get("DIM", "#8fa3bf")))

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
            self._set_status("Skipped files over 25 MB: " + ", ".join(skipped),
                             self.ui.theme.palette.get("RED"))
        elif self.files:
            self._set_status("%d file(s) attached." % len(self.files))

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
            edition="Full",
        )

    def _open_issue(self) -> None:
        url, full_body, truncated = self._build_report()
        QGuiApplication.clipboard().setText(full_body)
        if truncated:
            self._set_status("Report URL was long. The full report text is copied to the clipboard.")
        else:
            self._set_status("Opening GitHub issue in your browser...")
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
        self._set_status("Saved ZIP: %s" % path, self.ui.theme.palette.get("GREEN"))


# ---------------------------------------------------------------------------
# Settings page
# ---------------------------------------------------------------------------
class SettingsPage(PageBase):
    def __init__(self, ui):
        super().__init__(ui)
        self._sel_theme = "Midnight"
        self._sel_accent = "#3b82f6"
        self._theme_buttons = {}
        self._swatches = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # header with Save / Cancel
        header = QWidget()
        hl = QHBoxLayout(header)
        hl.setContentsMargins(24, 16, 24, 12)
        hl.setSpacing(10)
        t = QLabel("Settings")
        t.setObjectName("pageTitle")
        hl.addWidget(t)
        h = QLabel("Saved once. Used for every mod you build.")
        h.setObjectName("pageHint")
        hl.addWidget(h)
        hl.addStretch(1)
        hl.addWidget(make_button("Cancel", "ghost", "close", self._cancel))
        hl.addWidget(make_button("Save", "success", "save", self._save))
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(24, 0, 28, 18)
        col.setSpacing(10)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        # ---- GENERAL ----
        col.addWidget(section_label("General"))
        card, cv = make_card("AUTHOR & OUTPUT", "saved once")
        al = QLabel("Author name")
        cv.addWidget(al)
        self.author_edit = QLineEdit()
        cv.addWidget(self.author_edit)
        ol = QLabel("Output folder")
        cv.addWidget(ol)
        orow = QHBoxLayout()
        orow.setSpacing(8)
        self.output_edit = QLineEdit()
        orow.addWidget(self.output_edit, 1)
        orow.addWidget(make_button("Browse", "outline", "browse", self._pick_output_dir))
        cv.addLayout(orow)
        self.open_toggle = ToggleSwitch(ui)
        cv.addWidget(switch_row(ui, self.open_toggle, "Open the folder after save"))
        col.addWidget(card)

        card, cv = make_card("UPDATE CHECK", "optional")
        self.auto_toggle = ToggleSwitch(ui)
        cv.addWidget(switch_row(ui, self.auto_toggle,
                                "Check GitHub for a new release on start"))
        rl = QLabel("Update repo (owner/name)")
        cv.addWidget(rl)
        self.repo_edit = QLineEdit()
        cv.addWidget(self.repo_edit)
        ch1 = QLabel("Reads GitHub Releases (latest release). Keep the default unless you fork the app.")
        ch1.setObjectName("muted")
        ch1.setWordWrap(True)
        cv.addWidget(ch1)
        ch2 = QLabel("Report a Problem opens a pre-filled GitHub issue in your browser. "
                     "No upload URL or account is needed.")
        ch2.setObjectName("muted")
        ch2.setWordWrap(True)
        cv.addWidget(ch2)
        check_row = QHBoxLayout()
        check_row.addWidget(make_button("Check now", "outline", "refresh",
                                        lambda: self.ui.check_updates(False)))
        check_row.addStretch(1)
        cv.addLayout(check_row)
        col.addWidget(card)

        card, cv = make_card("SUPPORT", "report a problem")
        sh = QLabel("Found a bug or want to ask for a feature? Open the report page.")
        sh.setObjectName("muted")
        sh.setWordWrap(True)
        cv.addWidget(sh)
        srow = QHBoxLayout()
        srow.addWidget(make_button("Report a Problem", "outline", "info",
                                   lambda: self.ui.show_page("report")))
        srow.addStretch(1)
        cv.addLayout(srow)
        col.addWidget(card)

        # ---- APPEARANCE ----
        col.addWidget(section_label("Appearance"))
        card, cv = make_card("THEME", "window colors")
        th = QLabel("Pick the window theme. Your accent color is applied on top.")
        th.setObjectName("muted")
        cv.addWidget(th)
        trow = QHBoxLayout()
        trow.setSpacing(10)
        for name in THEME_PRESETS:
            b = QPushButton(name)
            b.setObjectName("theme_btn")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, n=name: self._pick_theme(n))
            self._theme_buttons[name] = b
            trow.addWidget(b)
        trow.addStretch(1)
        cv.addLayout(trow)
        col.addWidget(card)

        card, cv = make_card("APP COLOR", "choose a preset")
        ah = QLabel("Pick the accent color for the whole UI.")
        ah.setObjectName("muted")
        cv.addWidget(ah)
        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, (name, hexc) in enumerate(ACCENT_PRESETS):
            b = QPushButton()
            b.setFixedSize(42, 42)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(name)
            b.clicked.connect(lambda _c, h=hexc: self._pick_accent(h))
            self._swatches[hexc] = b
            grid.addWidget(b, idx // 5, idx % 5)
        for c in range(5):
            grid.setColumnStretch(c, 1)
        cv.addLayout(grid)
        col.addWidget(card)

        # ---- UPDATE PATCHES ----
        col.addWidget(section_label("Update Patches"))
        card, cv = make_card("CHANGELOG", "current and past")
        for ver, label, notes in CHANGELOG:
            title = QLabel("v%s  —  %s" % (ver, label))
            title.setObjectName("changeTitle")
            if ver == APP_VERSION:
                title.setStyleSheet("color: %s; font-weight: 600;" % ui.theme.palette.get("ACCENT", "#3b82f6"))
            else:
                title.setStyleSheet("color: %s; font-weight: 600;" % ui.theme.palette.get("DIM", "#8fa3bf"))
            notes_lbl = QLabel(notes)
            notes_lbl.setWordWrap(True)
            cv.addWidget(title)
            cv.addWidget(notes_lbl)
        col.addWidget(card)

        # ---- CREDITS ----
        col.addWidget(section_label("Credits"))
        card, cv = make_card("CREDITS", "thanks")
        for line in (
            "Images: MTA Wiki (wiki.multitheftauto.com) — all credit goes to the MTA Wiki and its contributors.",
            "Icons: Tabler Icons (MIT License).",
        ):
            lbl = QLabel(line)
            lbl.setWordWrap(True)
            cv.addWidget(lbl)
        col.addWidget(card)

        note = QLabel("This whole app was made by an AI.")
        note.setObjectName("credit")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(note)
        col.addStretch(1)

        self.sync_from_settings()

    # ---------------- settings sync ----------------
    def sync_from_settings(self) -> None:
        s = self.ui.settings
        self.author_edit.setText(str(s.get("author") or ""))
        self.output_edit.setText(str(s.get("output_dir") or ""))
        self.open_toggle.setChecked(bool(s.get("open_after_save")))
        self.repo_edit.setText(str(s.get("update_repo") or ""))
        self.auto_toggle.setChecked(bool(s.get("check_updates_on_start")))
        self._sel_theme = str(s.get("theme") or "Midnight")
        self._sel_accent = str(s.get("accent") or "#3b82f6")
        self.ui.theme.apply(self._sel_theme, self._sel_accent)
        self._refresh_theme_buttons()
        self._refresh_swatches()

    def _pick_output_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "Choose the output folder",
            self.output_edit.text() or os.path.expanduser("~/Desktop"))
        if d:
            self.output_edit.setText(d)

    def _pick_theme(self, name: str) -> None:
        self._sel_theme = name
        self.ui.theme.apply(name, self._sel_accent)
        self._refresh_theme_buttons()
        self._refresh_swatches()

    def _pick_accent(self, hexc: str) -> None:
        self._sel_accent = hexc
        self.ui.theme.apply(self._sel_theme, hexc)
        self._refresh_theme_buttons()
        self._refresh_swatches()

    def _refresh_theme_buttons(self) -> None:
        accent = self.ui.theme.palette.get("ACCENT", "#3b82f6")
        for name, btn in self._theme_buttons.items():
            preset = THEME_PRESETS[name]
            selected = name.lower() == self._sel_theme.lower()
            btn.setChecked(selected)
            border = accent if selected else preset["BORDER"]
            btn.setStyleSheet(
                "QPushButton { background-color: %s; color: %s; border: 2px solid %s; "
                "border-radius: 8px; padding: 10px 18px; font-weight: 600; } "
                "QPushButton:hover { background-color: %s; }" % (
                    preset["PANEL"], preset["TEXT"], border, preset["PANEL_ALT"]))

    def _refresh_swatches(self) -> None:
        border_default = self.ui.theme.palette.get("BORDER", "#1d2b3f")
        for hexc, btn in self._swatches.items():
            selected = hexc.lower() == self._sel_accent.lower()
            border = "#ffffff" if selected else border_default
            btn.setStyleSheet(
                "QPushButton { background-color: %s; border: 3px solid %s; "
                "border-radius: 21px; padding: 0; }" % (hexc, border))

    def apply_theme(self, pal: Dict[str, str]) -> None:
        self._refresh_theme_buttons()
        self._refresh_swatches()

    def _save(self) -> None:
        s = self.ui.settings
        s.set("author", self.author_edit.text().strip())
        s.set("output_dir", self.output_edit.text().strip())
        s.set("open_after_save", bool(self.open_toggle.isChecked()))
        s.set("update_repo", self.repo_edit.text().strip() or "homeless-sasquatch69/MTAModelForge")
        s.set("check_updates_on_start", bool(self.auto_toggle.isChecked()))
        s.set("theme", self._sel_theme)
        s.set("accent", self._sel_accent)
        s.save()
        self.ui.on_settings_saved()

    def _cancel(self) -> None:
        self.sync_from_settings()


# ---------------------------------------------------------------------------
# GitHub release check (background thread, queued signal)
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
                    headers={"User-Agent": "MTAModelForge",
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


# ---------------------------------------------------------------------------
# Frameless title bar
# ---------------------------------------------------------------------------
class TitleBar(QFrame):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self._win = win
        self.setObjectName("title_bar")
        self.setFixedHeight(40)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(8)
        logo = QLabel("M")
        logo.setObjectName("logo_badge")
        logo.setFixedSize(24, 24)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("font-size: 12px; border-radius: 6px;")
        lay.addWidget(logo)
        title = QLabel(APP_TITLE)
        title.setObjectName("titleLabel")
        lay.addWidget(title)
        sub = QLabel("Model Studio  ·  v" + APP_VERSION)
        sub.setObjectName("titleSub")
        lay.addWidget(sub)
        lay.addStretch(1)
        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("title_btn")
        self.min_btn.setFixedSize(46, 40)
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.setToolTip("Minimize")
        self.min_btn.clicked.connect(win.showMinimized)
        lay.addWidget(self.min_btn)
        self.max_btn = QPushButton("□")
        self.max_btn.setObjectName("title_btn")
        self.max_btn.setFixedSize(46, 40)
        self.max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.max_btn.setToolTip("Maximize")
        self.max_btn.clicked.connect(win._toggle_maximize)
        lay.addWidget(self.max_btn)
        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("close_btn")
        self.close_btn.setFixedSize(46, 40)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip("Close")
        self.close_btn.clicked.connect(win.close)
        lay.addWidget(self.close_btn)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._win._toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
_NAV_ITEMS = (
    ("builder", "Builder", "browse"),
    ("pack", "Pack Builder", "save"),
    ("resources", "Resources", "patches"),
    ("txd", "TXD Viewer", "preview"),
    ("handling", "Handling", "refresh"),
)
_SUPPORT_ITEMS = (
    ("report", "Report a Problem", "info"),
    ("settings", "Settings", "settings"),
)


class MainWindow(QMainWindow):
    def __init__(self, settings: Optional[Settings] = None):
        super().__init__()
        self.settings = settings or Settings()
        self.setWindowTitle("%s — v%s" % (APP_TITLE, APP_VERSION))
        self.setWindowIcon(QIcon(resource_path("icon.ico")))
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1280, 840)
        self.setMinimumSize(1120, 720)

        self.theme = ThemeManager()
        self.theme.apply(str(self.settings.get("theme") or "Midnight"),
                         str(self.settings.get("accent") or "#3b82f6"))
        self.theme.changed.connect(self._on_theme_changed)

        self._pages = {}
        self._page_defs = {
            "builder": BuilderPage,
            "pack": PackBuilderPage,
            "resources": ResourcesPage,
            "txd": TxdPage,
            "handling": HandlingPage,
            "report": ReportPage,
            "settings": SettingsPage,
        }
        self._nav_buttons = {}
        self._nav_ids = {}
        self._current_key = None
        self._page_anim = None
        self._anim_page = None
        self._toast = None
        self._update_silent = True
        self._checker = ReleaseChecker(self)
        self._checker.finished.connect(self._on_release_checked)

        self._build_ui()
        self.show_page("builder")

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        if bool(self.settings.get("check_updates_on_start")):
            QTimer.singleShot(600, lambda: self.check_updates(True))

    # ---------------- chrome ----------------
    def _build_ui(self) -> None:
        root = QFrame()
        root.setObjectName("root")
        root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        self.title_bar = TitleBar(self)
        v.addWidget(self.title_bar)

        body = QWidget()
        h = QHBoxLayout(body)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        v.addWidget(body, 1)

        h.addWidget(self._build_sidebar())
        self._workspace = QStackedWidget()
        self._workspace.setObjectName("workspace")
        h.addWidget(self._workspace, 1)

    def _build_sidebar(self) -> QFrame:
        sb = QFrame()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(236)
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(14, 16, 14, 14)
        lay.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel("M")
        logo.setObjectName("logo_badge")
        logo.setFixedSize(38, 38)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(logo)
        btxt = QVBoxLayout()
        btxt.setSpacing(0)
        bt = QLabel(APP_TITLE)
        bt.setObjectName("brandTitle")
        bs = QLabel("Model Studio")
        bs.setObjectName("brandSub")
        btxt.addWidget(bt)
        btxt.addWidget(bs)
        brand.addLayout(btxt)
        brand.addStretch(1)
        lay.addLayout(brand)
        lay.addSpacing(14)

        ws = QLabel("WORKSPACE")
        ws.setObjectName("sidebarSection")
        lay.addWidget(ws)
        lay.addSpacing(2)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        nav_id = 0
        for key, label, icon in _NAV_ITEMS:
            btn = self._nav_button(label, icon)
            self._nav_group.addButton(btn, nav_id)
            self._nav_ids[nav_id] = key
            nav_id += 1
            self._nav_buttons[key] = btn
            lay.addWidget(btn)

        lay.addStretch(1)

        sup = QLabel("SUPPORT")
        sup.setObjectName("sidebarSection")
        lay.addWidget(sup)
        lay.addSpacing(2)
        for key, label, icon in _SUPPORT_ITEMS:
            btn = self._nav_button(label, icon)
            self._nav_group.addButton(btn, nav_id)
            self._nav_ids[nav_id] = key
            nav_id += 1
            self._nav_buttons[key] = btn
            lay.addWidget(btn)

        ver = QLabel("v" + APP_VERSION + "  ·  Open source")
        ver.setObjectName("sidebarVersion")
        lay.addWidget(ver)
        lay.setContentsMargins(14, 16, 14, 12)

        self._nav_group.idClicked.connect(self._on_nav_clicked)
        return sb

    def _nav_button(self, label: str, icon: str) -> QPushButton:
        btn = QPushButton("  " + label)
        btn.setObjectName("nav_btn")
        btn.setCheckable(True)
        btn.setIcon(QIcon(resource_path(os.path.join("icons", icon + ".png"))))
        btn.setIconSize(QSize(18, 18))
        btn.setFixedHeight(40)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return btn

    def _on_nav_clicked(self, nav_id: int) -> None:
        key = self._nav_ids.get(nav_id)
        if key:
            self.show_page(key)

    # ---------------- pages ----------------
    def _ensure_page(self, key: str) -> QWidget:
        page = self._pages.get(key)
        if page is None:
            cls = self._page_defs[key]
            page = cls(self)
            self._pages[key] = page
            self._workspace.addWidget(page)
        return page

    def show_page(self, key: str) -> None:
        if key not in self._page_defs:
            return
        if key == self._current_key:
            return
        page = self._ensure_page(key)
        self._current_key = key
        btn = self._nav_buttons.get(key)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)

        if self._page_anim is not None:
            try:
                self._page_anim.stop()
            except RuntimeError:
                pass
            self._page_anim = None
        if self._anim_page is not None:
            try:
                self._anim_page.setGraphicsEffect(None)
            except RuntimeError:
                pass
            self._anim_page = None

        self._workspace.setCurrentWidget(page)
        if hasattr(page, "refresh_author"):
            page.refresh_author()

        eff = QGraphicsOpacityEffect(page)
        eff.setOpacity(0.0)
        page.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(170)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _done(a=anim, p=page):
            try:
                p.setGraphicsEffect(None)
            except Exception:
                pass
            if self._page_anim is a:
                self._page_anim = None
            if self._anim_page is p:
                self._anim_page = None

        anim.finished.connect(_done)
        anim.start()
        self._page_anim = anim
        self._anim_page = page

    def _on_theme_changed(self, pal: Dict[str, str]) -> None:
        for w in self.findChildren(ToggleSwitch):
            w.update()
        for page in self._pages.values():
            if hasattr(page, "apply_theme"):
                page.apply_theme(pal)

    def on_settings_saved(self) -> None:
        builder = self._pages.get("builder")
        if builder is not None:
            builder.refresh_author()
        self.show_toast("Settings saved")

    # ---------------- dialogs / updates ----------------
    def open_folder(self, folder: str) -> None:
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

    # ---------------- toast ----------------
    def show_toast(self, res_name: str, folder: Optional[str] = None) -> None:
        self._hide_toast()
        bar = QFrame(self)
        bar.setObjectName("toast")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 10, 8, 10)
        lay.setSpacing(8)
        title = QLabel(("Saved " + res_name) if folder else res_name)
        title.setObjectName("toastTitle")
        lay.addWidget(title)
        lay.addSpacing(6)
        if folder:
            lay.addWidget(make_button("Open Folder", "outline", None,
                                      lambda f=folder: self.open_folder(f)))
            lay.addWidget(make_button('Copy "start %s"' % res_name, "ghost", None,
                                      lambda r=res_name: self.copy_text("start " + r)))
            lay.addWidget(make_button("Copy mtaserver.conf line", "ghost", None,
                                      lambda r=res_name: self.copy_text(
                                          '<resource src="%s" startup="1" protected="0" />' % r)))
        close = make_button("✕", "ghost", None, self._hide_toast, width=30)
        lay.addWidget(close)
        self._toast = bar
        bar.adjustSize()
        self._place_toast()
        bar.show()
        bar.raise_()
        QTimer.singleShot(9000, lambda b=bar: self._hide_toast(b))

    def _place_toast(self) -> None:
        if self._toast is None:
            return
        bar = self._toast
        x = max(0, (self.width() - bar.width()) // 2)
        y = max(0, self.height() - bar.height() - 24)
        bar.move(x, y)

    def _hide_toast(self, bar=None) -> None:
        if self._toast is None:
            return
        if bar is not None and bar is not self._toast:
            return
        self._toast.hide()
        self._toast.deleteLater()
        self._toast = None

    def copy_text(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)

    # ---------------- window behaviour ----------------
    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            if hasattr(self, "title_bar"):
                if self.isMaximized():
                    self.title_bar.max_btn.setText("❐")
                    self.title_bar.max_btn.setToolTip("Restore")
                else:
                    self.title_bar.max_btn.setText("□")
                    self.title_bar.max_btn.setToolTip("Maximize")

    def _edge_at(self, pos) -> Qt.Edge:
        edges = Qt.Edge(0)
        margin = 6
        w, h = self.width(), self.height()
        if pos.x() <= margin:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= w - margin:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= margin:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= h - margin:
            edges |= Qt.Edge.BottomEdge
        return edges

    def eventFilter(self, obj, event) -> bool:
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and isinstance(obj, QWidget)
                and obj.window() is self
                and not self.isMaximized()):
            pos = obj.mapTo(self, event.position().toPoint())
            edges = self._edge_at(pos)
            if edges:
                handle = self.windowHandle()
                if handle is not None:
                    handle.startSystemResize(edges)
                    return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_toast()


# ---------------------------------------------------------------------------
def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("Sassyntha")
    app.setStyle("Fusion")
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    settings = Settings()
    win = MainWindow(settings)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

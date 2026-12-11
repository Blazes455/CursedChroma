"""Obsidian dark QSS theme, custom GlowSlider, Win32 DWM titlebar helper, and portrait pixmap framers."""

from __future__ import annotations

import os
import sys
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QSlider, QWidget

BG_ROOT = "#0B0D13"
BG_SURFACE = "#101420"
BG_CARD = "#131722"
BG_CARD_HOVER = "#181D2C"
BG_CARD_ACTIVE = "#1D2436"
BORDER_SUBTLE = "#232A3E"
TEXT_PRIMARY = "#F1F5F9"
TEXT_SECONDARY = "#CBD5E1"
TEXT_MUTED = "#94A3B8"


def apply_dark_palette(app) -> None:
    """Sets dark QPalette across all Qt viewports, checkboxes, and dialogs."""
    if app is None:
        return
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG_ROOT))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Base, QColor(BG_ROOT))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(BG_CARD))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(BG_CARD))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Button, QColor(BG_CARD))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#A855F7"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#090B10"))
    app.setPalette(pal)


def apply_win32_dark_titlebar(widget: QWidget) -> None:
    """Enables native Windows 11/10 dark titlebar when running on Win32."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        val = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def load_rounded_pixmap(
    image_path: str,
    size: int = 76,
    radius: int = 12,
    border_hex: str = "#A855F7",
    border_w: int = 2,
) -> QPixmap:
    """Loads an image, resizes with smooth filtering, clips corners, and strokes a cursed-energy border."""
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip_path = QPainterPath()
    clip_path.addRoundedRect(1, 1, size - 2, size - 2, radius, radius)

    painter.save()
    painter.setClipPath(clip_path)
    painter.fillRect(0, 0, size, size, QColor(BG_CARD))

    if image_path and os.path.exists(image_path):
        src = QPixmap(image_path)
        if not src.isNull():
            scaled = src.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            ox = max(0, (scaled.width() - size) // 2)
            oy = max(0, (scaled.height() - size) // 2)
            painter.drawPixmap(0, 0, scaled, ox, oy, size, size)
    painter.restore()

    if border_w > 0:
        pen = QPen(QColor(border_hex))
        pen.setWidth(border_w)
        painter.setPen(pen)
        painter.drawRoundedRect(
            border_w / 2.0,
            border_w / 2.0,
            size - border_w,
            size - border_w,
            radius,
            radius,
        )
    painter.end()
    return out


def load_circle_pixmap(
    image_path: str,
    size: int = 34,
    border_hex: str = "#A855F7",
) -> QPixmap:
    return load_rounded_pixmap(
        image_path,
        size=size,
        radius=size // 2,
        border_hex=border_hex,
        border_w=2,
    )


class GlowSlider(QSlider):
    """Sleek obsidian slider with smooth gradient cursed-energy fill."""

    def __init__(
        self,
        orientation: Qt.Orientation = Qt.Orientation.Horizontal,
        accent_hex: str = "#A855F7",
        secondary_hex: str = "#00F0FF",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(orientation, parent)
        self._accent = QColor(accent_hex)
        self._secondary = QColor(secondary_hex)
        self.setMinimumHeight(22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_colors(self, accent_hex: str, secondary_hex: Optional[str] = None):
        self._accent = QColor(accent_hex)
        if secondary_hex:
            self._secondary = QColor(secondary_hex)
        self.update()

    def paintEvent(self, event):  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = self.width()
        h = self.height()
        pad = 8
        track_h = 6
        cy = h // 2
        usable = max(1, w - 2 * pad)
        span = max(1, self.maximum() - self.minimum())
        frac = max(0.0, min(1.0, (self.value() - self.minimum()) / span))
        fill_w = int(round(usable * frac))

        # Background track
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#1A2033"))
        painter.drawRoundedRect(pad, cy - track_h // 2, usable, track_h, 3, 3)

        # Active gradient track
        if fill_w > 0:
            grad = QLinearGradient(pad, 0, pad + usable, 0)
            grad.setColorAt(0.0, self._accent)
            grad.setColorAt(1.0, self._secondary)
            painter.setBrush(grad)
            painter.drawRoundedRect(pad, cy - track_h // 2, fill_w, track_h, 3, 3)

        # Glowing handle knob
        kx = pad + fill_w
        painter.setBrush(QColor("#F8FAFC"))
        painter.setPen(QPen(self._accent, 2))
        painter.drawEllipse(kx - 7, cy - 7, 14, 14)
        painter.end()


def build_qss(accent_hex: str = "#A855F7", secondary_hex: str = "#00F0FF") -> str:
    return f"""
    QMainWindow, QDialog {{
        background-color: {BG_ROOT};
        color: {TEXT_PRIMARY};
        font-family: "Segoe UI", "Inter", "DejaVu Sans", sans-serif;
        font-size: 12px;
    }}
    QWidget {{
        color: {TEXT_PRIMARY};
    }}
    QFrame#panelCard, QFrame#topBar, QFrame#hardwareStrip, QFrame#bottomDock, QFrame#studioDrawer {{
        background-color: {BG_SURFACE};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 10px;
    }}
    QFrame#oledMirrorPanel {{
        background-color: #080A10;
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 10px;
    }}
    QFrame#presetCard {{
        background-color: {BG_CARD};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 12px;
    }}
    QFrame#presetCard:hover {{
        background-color: {BG_CARD_HOVER};
        border: 1px solid #3B4668;
    }}
    QFrame#presetCard[active="true"] {{
        background-color: {BG_CARD_ACTIVE};
        border: 2px solid {accent_hex};
    }}
    QLabel#mutedLabel {{
        color: {TEXT_MUTED};
        font-size: 11px;
    }}
    QLabel#sectionTitle {{
        color: {TEXT_PRIMARY};
        font-size: 13px;
        font-weight: 700;
    }}
    QPushButton {{
        background-color: {BG_CARD};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 7px;
        padding: 5px 10px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {BG_CARD_HOVER};
        border-color: {accent_hex};
    }}
    QPushButton:pressed {{
        background-color: {BG_CARD_ACTIVE};
    }}
    QPushButton[accent="true"] {{
        background-color: {accent_hex};
        color: #090B10;
        border: 1px solid {secondary_hex};
        font-weight: 700;
    }}
    QPushButton[checked="true"], QPushButton:checked, QPushButton[selectedTab="true"] {{
        background-color: {BG_CARD_ACTIVE};
        border: 1px solid {accent_hex};
        color: {secondary_hex};
    }}
    QPushButton#powerBtn[powerOn="true"] {{
        background-color: #064E3B;
        border: 1px solid #10B981;
        color: #ECFDF5;
    }}
    QPushButton#powerBtn[powerOn="false"] {{
        background-color: #450A0A;
        border: 1px solid #EF4444;
        color: #FEF2F2;
    }}
    QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {BG_ROOT};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        padding: 4px 8px;
        selection-background-color: {accent_hex};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {accent_hex};
    }}
    QComboBox QAbstractItemView {{
        background-color: {BG_CARD};
        color: {TEXT_PRIMARY};
        selection-background-color: {BG_CARD_ACTIVE};
        border: 1px solid {BORDER_SUBTLE};
    }}
    QListWidget {{
        background-color: {BG_ROOT};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 8px;
        padding: 4px;
    }}
    QListWidget::item {{
        padding: 6px 8px;
        border-radius: 6px;
    }}
    QListWidget::item:selected {{
        background-color: {BG_CARD_ACTIVE};
        border: 1px solid {accent_hex};
    }}
    QTabWidget::pane {{
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 8px;
        background-color: {BG_CARD};
        padding: 6px;
    }}
    QTabBar::tab {{
        background-color: {BG_ROOT};
        color: {TEXT_MUTED};
        border: 1px solid {BORDER_SUBTLE};
        border-bottom: none;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        padding: 6px 12px;
        margin-right: 4px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {BG_CARD};
        color: {TEXT_PRIMARY};
        border-color: {accent_hex};
    }}
    QCheckBox {{
        spacing: 6px;
        color: {TEXT_PRIMARY};
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1px solid #3B4668;
        background-color: {BG_ROOT};
    }}
    QCheckBox::indicator:checked {{
        background-color: {accent_hex};
        border-color: {secondary_hex};
    }}
    QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
        border: none;
        background-color: {BG_CARD};
    }}
    QScrollArea#gridScroll, QWidget#gridHost {{
        border: none;
        background-color: {BG_ROOT};
    }}
    QScrollArea#chipsScroll, QWidget#chipsHost {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: {BG_ROOT};
        width: 8px;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical {{
        background: #2B344E;
        min-height: 24px;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {accent_hex};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: {BG_ROOT};
        height: 6px;
        border-radius: 3px;
    }}
    QScrollBar::handle:horizontal {{
        background: #2B344E;
        min-width: 24px;
        border-radius: 3px;
    }}
    """

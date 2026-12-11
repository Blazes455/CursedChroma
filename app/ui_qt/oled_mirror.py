"""2x Crisp Live OLED Mirror (128x40 -> 256x80) and mode switcher panel."""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OledCanvasWidget(QWidget):
    """Renders 640-byte 1-bit MSB bitmap onto a crisp 2x (256x80) phosphor bezel."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(256, 80)
        self._bitmap: List[int] = [0] * 640
        self._fg = QColor("#E0F2FE")
        self._bg = QColor("#04060A")
        self._image = QImage(128, 40, QImage.Format.Format_ARGB32)
        self._image.fill(self._bg)

    def set_phosphor_color(self, hex_color: str):
        # Mix lightly toward pure phosphor white so small glyphs remain razor crisp
        c = QColor(hex_color)
        if c.isValid():
            r = min(255, int(c.red() * 0.45 + 255 * 0.55))
            g = min(255, int(c.green() * 0.45 + 255 * 0.55))
            b = min(255, int(c.blue() * 0.45 + 255 * 0.55))
            self._fg = QColor(r, g, b)
            self._rebuild_image()
            self.update()

    def set_bitmap(self, packed_640: Optional[List[int]]):
        if not packed_640 or len(packed_640) < 640:
            return
        bmp = list(packed_640[:640])
        if bmp == self._bitmap:
            return
        self._bitmap = bmp
        self._rebuild_image()
        self.update()

    def _rebuild_image(self):
        fg_px = self._fg.rgba()
        bg_px = self._bg.rgba()
        img = self._image
        bmp = self._bitmap
        for y in range(40):
            row_off = y * 16
            for bx in range(16):
                byte_val = bmp[row_off + bx]
                x0 = bx * 8
                if byte_val == 0:
                    for bit in range(8):
                        img.setPixel(x0 + bit, y, bg_px)
                elif byte_val == 255:
                    for bit in range(8):
                        img.setPixel(x0 + bit, y, fg_px)
                else:
                    for bit in range(8):
                        lit = (byte_val >> (7 - bit)) & 1
                        img.setPixel(x0 + bit, y, fg_px if lit else bg_px)

    def paintEvent(self, event):  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.fillRect(self.rect(), self._bg)
        painter.drawImage(self.rect(), self._image)
        painter.setPen(QPen(QColor("#1E293B"), 1))
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)
        painter.end()


class OledMirrorPanel(QFrame):
    """Inline 2x live OLED preview + 4 mode buttons + Replay & 777 Spin."""

    mode_changed = Signal(str)
    replay_clicked = Signal()
    spin_clicked = Signal()

    MODE_LABELS = (
        ("domain_seal", "Seal"),
        ("action_anim", "Action"),
        ("graphic_eq", "EQ"),
        ("telemetry", "Stats"),
    )

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("oledMirrorPanel")

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(10)

        self.canvas = OledCanvasWidget()
        root.addWidget(self.canvas)

        ctrl_col = QVBoxLayout()
        ctrl_col.setSpacing(5)
        ctrl_col.setContentsMargins(0, 0, 0, 0)

        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        self.status_badge = QLabel("OLED PREVIEW")
        self.status_badge.setStyleSheet(
            "font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;"
            "background:#151B2B;color:#38BDF8;border:1px solid #26314D;"
        )
        self.fps_label = QLabel("0.0 FPS")
        self.fps_label.setObjectName("mutedLabel")
        status_row.addWidget(self.status_badge)
        status_row.addWidget(self.fps_label)
        status_row.addStretch()
        ctrl_col.addLayout(status_row)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        self._mode_buttons: Dict[str, QPushButton] = {}
        for mode_id, label in self.MODE_LABELS:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setFixedHeight(26)
            btn.setStyleSheet("padding: 2px 8px; font-size: 11px;")
            btn.clicked.connect(lambda _=False, m=mode_id: self.mode_changed.emit(m))
            self._mode_buttons[mode_id] = btn
            mode_row.addWidget(btn)
        ctrl_col.addLayout(mode_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(4)
        self.replay_btn = QPushButton("▶ Cut-In")
        self.replay_btn.setFixedHeight(26)
        self.replay_btn.setStyleSheet("padding: 2px 9px; font-size: 11px;")
        self.replay_btn.clicked.connect(self.replay_clicked.emit)

        self.spin_btn = QPushButton("🎰 777 Spin")
        self.spin_btn.setFixedHeight(26)
        self.spin_btn.setStyleSheet("padding: 2px 9px; font-size: 11px;")
        self.spin_btn.clicked.connect(self.spin_clicked.emit)

        action_row.addWidget(self.replay_btn)
        action_row.addWidget(self.spin_btn)
        ctrl_col.addLayout(action_row)

        root.addLayout(ctrl_col)

    def sync_state(
        self,
        bitmap: Optional[List[int]],
        mode: str,
        fps: float,
        hw_active: bool,
        oled_pref: str = "auto",
        idle_throttled: bool = False,
        accent_hex: str = "#00F0FF",
    ):
        self.canvas.set_phosphor_color(accent_hex)
        if bitmap:
            self.canvas.set_bitmap(bitmap)

        for m_id, btn in self._mode_buttons.items():
            btn.setChecked(m_id == mode)

        if oled_pref == "off":
            self.status_badge.setText("OLED OFF")
            self.status_badge.setStyleSheet(
                "font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;"
                "background:#1F1215;color:#F87171;border:1px solid #7F1D1D;"
            )
        elif hw_active:
            txt = "OLED IDLE 1Hz" if idle_throttled else "OLED LIVE"
            self.status_badge.setText(txt)
            self.status_badge.setStyleSheet(
                "font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;"
                "background:#064E3B;color:#6EE7B7;border:1px solid #059669;"
            )
        else:
            self.status_badge.setText("PREVIEW ONLY")
            self.status_badge.setStyleSheet(
                "font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;"
                "background:#151B2B;color:#93C5FD;border:1px solid #26314D;"
            )

        self.fps_label.setText(f"{fps:.1f} FPS")

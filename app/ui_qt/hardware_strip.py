"""Live 3-zone OKLab wave canvas and clickable hardware device strip."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.backend.config import normalize_device_override
from app.backend.hardware.base import HardwareDevice


class ZoneWaveCanvas(QWidget):
    """Animated live 3-zone OKLab gradient strip showing Zone A, Zone B, and Peripheral aura."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(22)
        self.setMinimumWidth(180)
        self._za = QColor(0, 240, 255)
        self._zb = QColor(37, 99, 235)
        self._zp = QColor(168, 85, 247)
        self._phase = 0.0

    def set_zone_colors(
        self,
        za: Tuple[int, int, int],
        zb: Tuple[int, int, int],
        zp: Tuple[int, int, int],
        phase_step: float = 0.08,
    ):
        self._za = QColor(*za)
        self._zb = QColor(*zb)
        self._zp = QColor(*zp)
        self._phase = (self._phase + phase_step) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, event):  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.rect().adjusted(1, 1, -1, -1)

        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        painter.setClipPath(path)

        grad = QLinearGradient(r.left(), 0, r.right(), 0)
        shift = 0.08 * math.sin(self._phase)
        grad.setColorAt(0.0, self._za)
        grad.setColorAt(max(0.15, min(0.85, 0.5 + shift)), self._zb)
        grad.setColorAt(1.0, self._zp)
        painter.fillRect(r, grad)

        # Subtle undulating cursed energy wave line
        wave_pen = QPen(QColor(255, 255, 255, 95), 1.5)
        painter.setPen(wave_pen)
        w = max(1, r.width())
        cy = r.center().y()
        pts = []
        for x in range(r.left(), r.right() + 1, 6):
            frac = (x - r.left()) / w
            y = cy + math.sin(frac * 8.0 - self._phase * 2.0) * 5.0
            pts.append((x, y))
        for i in range(len(pts) - 1):
            painter.drawLine(int(pts[i][0]), int(pts[i][1]), int(pts[i + 1][0]), int(pts[i + 1][1]))

        painter.setClipping(False)
        painter.setPen(QPen(QColor("#232A3E"), 1))
        painter.drawRoundedRect(r, 6, 6)
        painter.end()


class HardwareStripWidget(QFrame):
    """Displays live zone wave, clickable device override chips, Rescan & Restart GG."""

    device_clicked = Signal(str)
    rescan_clicked = Signal()
    restart_gg_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("hardwareStrip")

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 7, 10, 7)
        root.setSpacing(6)

        # Top row: Wave + Action buttons
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        lbl = QLabel("LIVE RIG AURA")
        lbl.setStyleSheet("font-size:10px;font-weight:800;letter-spacing:1px;color:#94A3B8;")
        top_row.addWidget(lbl)

        self.wave = ZoneWaveCanvas()
        top_row.addWidget(self.wave, 1)

        self.dev_count_lbl = QLabel("0 devices")
        self.dev_count_lbl.setObjectName("mutedLabel")
        top_row.addWidget(self.dev_count_lbl)

        self.rescan_btn = QPushButton("↻ Rescan")
        self.rescan_btn.setFixedHeight(24)
        self.rescan_btn.setStyleSheet("padding:2px 9px;font-size:11px;")
        self.rescan_btn.clicked.connect(self.rescan_clicked.emit)
        top_row.addWidget(self.rescan_btn)

        self.restart_gg_btn = QPushButton("⚡ Restart GG")
        self.restart_gg_btn.setFixedHeight(24)
        self.restart_gg_btn.setStyleSheet("padding:2px 9px;font-size:11px;")
        self.restart_gg_btn.clicked.connect(self.restart_gg_clicked.emit)
        top_row.addWidget(self.restart_gg_btn)

        root.addLayout(top_row)

        # Bottom row: Horizontally scrollable clickable device chips
        self.chips_scroll = QScrollArea()
        self.chips_scroll.setObjectName("chipsScroll")
        self.chips_scroll.setWidgetResizable(True)
        self.chips_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.chips_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chips_scroll.setFixedHeight(36)

        self.chips_host = QWidget()
        self.chips_host.setObjectName("chipsHost")
        self.chips_layout = QHBoxLayout(self.chips_host)
        self.chips_layout.setContentsMargins(0, 1, 0, 3)
        self.chips_layout.setSpacing(6)
        self.chips_layout.addStretch()
        self.chips_scroll.setWidget(self.chips_host)
        root.addWidget(self.chips_scroll)

        self._chip_buttons: Dict[str, QPushButton] = {}
        self._last_device_sig: Tuple[str, ...] = ()

    def sync_devices(
        self,
        devices: List[HardwareDevice],
        overrides: Dict[str, Any],
        live_colors: Dict[str, Tuple[int, int, int]],
        zone_colors: Dict[str, Tuple[int, int, int]],
    ):
        self.wave.set_zone_colors(
            zone_colors.get("zone_a", (0, 240, 255)),
            zone_colors.get("zone_b", (37, 99, 235)),
            zone_colors.get("peripheral", (168, 85, 247)),
        )

        self.dev_count_lbl.setText(f"{len(devices)} device{'s' if len(devices) != 1 else ''}")
        sig = tuple(d.id for d in devices)
        if sig != self._last_device_sig:
            self._rebuild_chips(devices)
            self._last_device_sig = sig

        zone_tag_map = {"zone_a": "Z-A", "zone_b": "Z-B", "peripheral": "PERIPH", "excluded": "EXCL"}
        for dev in devices:
            btn = self._chip_buttons.get(dev.id)
            if btn is None:
                continue
            ov = normalize_device_override(overrides.get(dev.id), dev.default_zone)
            name = ov["alias"] or dev.name
            if len(name) > 20:
                name = name[:19] + "…"
            if not ov["enabled"] or ov["zone"] == "excluded":
                tag = "EXCL"
                dot_hex = "#475569"
            else:
                tag = "CUSTOM" if not ov["follow_preset"] else zone_tag_map.get(ov["zone"], "Z-A")
                rgb = live_colors.get(dev.id, (0, 240, 255))
                dot_hex = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
            btn.setText(f"● {dev.icon} {name} [{tag}]")
            btn.setStyleSheet(
                f"QPushButton {{ text-align:left; padding: 2px 9px; font-size: 11px; "
                f"border-radius: 13px; border: 1px solid #26314D; background: #131722; color: #E2E8F0; }}"
                f"QPushButton:hover {{ border-color: {dot_hex}; background: #181D2C; }}"
            )
            btn.setToolTip(
                f"{dev.name} ({dev.vendor} · {dev.backend})\n"
                f"Zone: {ov['zone']} · Channel: {ov['channel_order']} · Cap: {ov['brightness_scale']}%\n"
                f"Click to configure device overrides"
            )

    def _rebuild_chips(self, devices: List[HardwareDevice]):
        self._chip_buttons.clear()
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not devices:
            empty = QLabel("No RGB hardware detected — click a device override preset or use --mock to simulate")
            empty.setObjectName("mutedLabel")
            self.chips_layout.addWidget(empty)
            self.chips_layout.addStretch()
            return

        for dev in devices:
            btn = QPushButton(f"{dev.icon} {dev.name}")
            btn.setFixedHeight(26)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, did=dev.id: self.device_clicked.emit(did))
            self._chip_buttons[dev.id] = btn
            self.chips_layout.addWidget(btn)

        self.chips_layout.addStretch()

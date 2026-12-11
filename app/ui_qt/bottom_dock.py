"""Persistent bottom dock for master Brightness, Speed, SFX Volume, Audio Sync, Studio Drawer, and Power."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from app.ui_qt.theme import GlowSlider


class AudioVuWidget(QWidget):
    """Compact 3-band (Bass / Mid / High) live equalizer indicator beside Music Sync."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self._levels = (0.0, 0.0, 0.0)
        self._beat = 0.0
        self._active = False
        self._accent = QColor("#A855F7")
        self._secondary = QColor("#00F0FF")

    def set_levels(
        self,
        levels: tuple[float, float, float],
        beat: float = 0.0,
        active: bool = False,
        accent_hex: str = "#A855F7",
        secondary_hex: str = "#00F0FF",
    ):
        b = max(0.0, min(1.0, float(levels[0]))) if levels else 0.0
        m = max(0.0, min(1.0, float(levels[1]))) if levels and len(levels) > 1 else 0.0
        h = max(0.0, min(1.0, float(levels[2]))) if levels and len(levels) > 2 else 0.0
        bt = max(0.0, min(1.0, float(beat)))
        new_state = (round(b, 2), round(m, 2), round(h, 2), round(bt, 2), bool(active), accent_hex, secondary_hex)
        old_state = getattr(self, "_last_paint_state", None)
        if new_state == old_state:
            return
        self._last_paint_state = new_state
        self._levels = (b, m, h)
        self._beat = bt
        self._active = bool(active)
        self._accent = QColor(accent_hex)
        self._secondary = QColor(secondary_hex)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.fillRect(self.rect(), QColor(12, 16, 26, 200))
        p.setPen(QColor(45, 55, 78))
        p.drawRect(0, 0, self.width() - 1, self.height() - 1)

        bars = self._levels
        for i, lvl in enumerate(bars):
            x = 3 + i * 6
            w = 4
            if self._active:
                h = max(2, int(round(lvl * (self.height() - 6))))
                col = self._secondary if i == 2 else self._accent
                if self._beat > 0.38 and i == 0:
                    col = QColor("#FFFFFF")
            else:
                h = 2
                col = QColor(72, 85, 108)
            y = (self.height() - 3) - h
            p.fillRect(x, y, w, h, col)
        p.end()


class BottomDockWidget(QFrame):
    brightness_changed = Signal(int)
    speed_changed = Signal(int)
    volume_changed = Signal(int)
    audio_toggled = Signal()
    audio_reactive_toggled = Signal()
    studio_toggled = Signal()
    tray_toggled = Signal()
    shortcuts_clicked = Signal()
    power_toggled = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("bottomDock")

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(12)

        # Brightness
        b_lbl = QLabel("☀ Bright")
        b_lbl.setObjectName("mutedLabel")
        self.bright_slider = GlowSlider(Qt.Orientation.Horizontal)
        self.bright_slider.setRange(0, 100)
        self.bright_slider.setFixedWidth(105)
        self.bright_slider.valueChanged.connect(self._on_bright)
        self.bright_val = QLabel("100%")
        self.bright_val.setFixedWidth(34)
        self.bright_val.setObjectName("mutedLabel")
        row.addWidget(b_lbl)
        row.addWidget(self.bright_slider)
        row.addWidget(self.bright_val)

        # Speed
        s_lbl = QLabel("⚡ Speed")
        s_lbl.setObjectName("mutedLabel")
        self.speed_slider = GlowSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(1, 100)
        self.speed_slider.setFixedWidth(95)
        self.speed_slider.valueChanged.connect(self._on_speed)
        self.speed_val = QLabel("52")
        self.speed_val.setFixedWidth(24)
        self.speed_val.setObjectName("mutedLabel")
        row.addWidget(s_lbl)
        row.addWidget(self.speed_slider)
        row.addWidget(self.speed_val)

        # Voice SFX Mute + Volume
        self.audio_btn = QPushButton("🔊 SFX")
        self.audio_btn.setCheckable(True)
        self.audio_btn.setFixedHeight(28)
        self.audio_btn.clicked.connect(self.audio_toggled.emit)
        self.vol_slider = GlowSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setFixedWidth(82)
        self.vol_slider.valueChanged.connect(self._on_vol)
        row.addWidget(self.audio_btn)
        row.addWidget(self.vol_slider)

        row.addStretch()

        # Feature toggles + Live Audio VU Meter
        self.music_btn = QPushButton("🎵 Music Sync")
        self.music_btn.setCheckable(True)
        self.music_btn.setFixedHeight(28)
        self.music_btn.clicked.connect(self.audio_reactive_toggled.emit)
        row.addWidget(self.music_btn)

        self.vu_meter = AudioVuWidget(self)
        self.vu_meter.setToolTip("Live Bass / Mid / High audio reactive level meter")
        row.addWidget(self.vu_meter)

        self.studio_btn = QPushButton("⚙ Studio")
        self.studio_btn.setCheckable(True)
        self.studio_btn.setFixedHeight(28)
        self.studio_btn.clicked.connect(self.studio_toggled.emit)
        row.addWidget(self.studio_btn)

        self.tray_btn = QPushButton("🗗 Tray")
        self.tray_btn.setCheckable(True)
        self.tray_btn.setFixedHeight(28)
        self.tray_btn.setToolTip("Minimize/close to system tray (keeps running cleanly)")
        self.tray_btn.clicked.connect(self.tray_toggled.emit)
        row.addWidget(self.tray_btn)

        self.help_btn = QPushButton("?")
        self.help_btn.setFixedSize(28, 28)
        self.help_btn.setToolTip("Keyboard Shortcuts (F1)")
        self.help_btn.clicked.connect(self.shortcuts_clicked.emit)
        row.addWidget(self.help_btn)

        self.power_btn = QPushButton("⏻ RGB ON")
        self.power_btn.setObjectName("powerBtn")
        self.power_btn.setFixedHeight(30)
        self.power_btn.setMinimumWidth(88)
        self.power_btn.clicked.connect(self.power_toggled.emit)
        row.addWidget(self.power_btn)

    def _on_bright(self, v: int):
        self.bright_val.setText(f"{v}%")
        self.brightness_changed.emit(v)

    def _on_speed(self, v: int):
        self.speed_val.setText(str(v))
        self.speed_changed.emit(v)

    def _on_vol(self, v: int):
        self.volume_changed.emit(v)

    def sync_state(
        self,
        brightness: int,
        speed: int,
        audio_enabled: bool,
        audio_volume: int,
        audio_reactive_on: bool,
        studio_open: bool,
        close_to_tray: bool,
        power: bool,
        accent_hex: str,
        secondary_hex: str,
        audio_levels: tuple[float, float, float] = (0.0, 0.0, 0.0),
        audio_beat: float = 0.0,
        audio_tooltip: str = "",
    ):
        for sl in (self.bright_slider, self.speed_slider, self.vol_slider):
            sl.set_colors(accent_hex, secondary_hex)

        self.bright_slider.blockSignals(True)
        self.bright_slider.setValue(brightness)
        self.bright_slider.blockSignals(False)
        self.bright_val.setText(f"{brightness}%")

        self.speed_slider.blockSignals(True)
        self.speed_slider.setValue(speed)
        self.speed_slider.blockSignals(False)
        self.speed_val.setText(str(speed))

        self.vol_slider.blockSignals(True)
        self.vol_slider.setValue(audio_volume)
        self.vol_slider.blockSignals(False)

        self.audio_btn.setChecked(audio_enabled)
        self.audio_btn.setText("🔊 SFX" if audio_enabled else "🔇 Muted")
        self.music_btn.setChecked(audio_reactive_on)
        if audio_tooltip:
            self.music_btn.setToolTip(audio_tooltip)
            self.vu_meter.setToolTip(audio_tooltip)
        self.vu_meter.set_levels(
            audio_levels,
            beat=audio_beat,
            active=audio_reactive_on,
            accent_hex=accent_hex,
            secondary_hex=secondary_hex,
        )
        self.studio_btn.setChecked(studio_open)
        self.tray_btn.setChecked(close_to_tray)

        self.power_btn.setProperty("powerOn", "true" if power else "false")
        self.power_btn.setText("⏻ RGB ON" if power else "⏻ RGB OFF")
        self.power_btn.style().unpolish(self.power_btn)
        self.power_btn.style().polish(self.power_btn)

"""Expandable 5-Tab Studio Drawer: Color & Thermal, Devices & Overrides, Cursed Dojo, AI Forge, Portable Settings."""

from __future__ import annotations

import json
import threading
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.backend.color_math import CHANNEL_ORDERS
from app.backend.config import (
    ALLOWED_DEVICE_MODES,
    ALLOWED_OLED_PREFS,
    ALLOWED_SENSOR_SOURCES,
    ALLOWED_ZONES,
    normalize_device_override,
)
from app.backend.hardware.base import HardwareDevice
from app.jjk_standalone.gemini_generator import gemini_generator
from app.ui_qt.modals import ApiKeyDialog


class StudioDrawer(QFrame):
    """5-tab expandable Studio workspace for tuning colors, per-device overrides, Dojo typing, AI Forge & portable config."""

    custom_color_applied = Signal(int, int, int, str, object)
    device_override_changed = Signal(str, dict)
    device_flash_requested = Signal(str, int, int, int)
    device_overrides_reset = Signal()
    portable_config_applied = Signal(dict)
    bundle_export_requested = Signal(bool)
    bundle_import_requested = Signal(dict)
    defaults_reset_requested = Signal()
    ai_technique_forged = Signal(dict)
    dojo_keystroke = Signal()

    _ai_forge_finished = Signal(bool, object, str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("studioDrawer")
        self.setFixedHeight(310)

        self._devices: List[HardwareDevice] = []
        self._overrides: Dict[str, Any] = {}
        self._selected_device_id: Optional[str] = None
        self._primary_rgb: Tuple[int, int, int] = (168, 85, 247)
        self._secondary_rgb: Tuple[int, int, int] = (0, 240, 255)
        self._dev_c1: Tuple[int, int, int] = (168, 85, 247)
        self._dev_c2: Tuple[int, int, int] = (0, 240, 255)
        self._loading_dev_form = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        layout.setSpacing(4)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self._build_color_thermal_tab()
        self._build_devices_overrides_tab()
        self._build_dojo_tab()
        self._build_ai_forge_tab()
        self._build_portable_settings_tab()

        self._ai_forge_finished.connect(self._on_ai_forge_done)

    # -----------------------------------------------------------------------
    # Tab 1: Color / Thermal
    # -----------------------------------------------------------------------
    def _build_color_thermal_tab(self):
        tab = QWidget()
        row = QHBoxLayout(tab)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(14)

        # Left column: Custom color & mode
        left = QVBoxLayout()
        left.setSpacing(8)
        hdr = QLabel("Custom Studio Color & Effect Mode")
        hdr.setObjectName("sectionTitle")
        left.addWidget(hdr)

        pick_row = QHBoxLayout()
        self.primary_pick_btn = QPushButton("Primary Color")
        self.primary_pick_btn.clicked.connect(lambda: self._pick_studio_color(True))
        self.secondary_pick_btn = QPushButton("Secondary Color")
        self.secondary_pick_btn.clicked.connect(lambda: self._pick_studio_color(False))
        pick_row.addWidget(self.primary_pick_btn)
        pick_row.addWidget(self.secondary_pick_btn)
        left.addLayout(pick_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        self.studio_mode_combo = QComboBox()
        for m in ("static", "breathing", "rainbow", "thermal_reactive", "audio_reactive"):
            self.studio_mode_combo.addItem(m)
        mode_row.addWidget(self.studio_mode_combo, 1)
        self.apply_color_btn = QPushButton("Apply Studio Mode")
        self.apply_color_btn.setProperty("accent", "true")
        self.apply_color_btn.clicked.connect(self._emit_studio_color)
        mode_row.addWidget(self.apply_color_btn)
        left.addLayout(mode_row)

        swatches_row = QHBoxLayout()
        swatches_row.addWidget(QLabel("Quick Palette:"))
        for label, hex_c in (
            ("Gojo Cyan", "#00F0FF"),
            ("Purple", "#A855F7"),
            ("Baal Crimson", "#DC0A0A"),
            ("Sanguinius Gold", "#FFD700"),
            ("Hinokami", "#FF4500"),
            ("Pure White", "#F8FAFC"),
        ):
            sw = QPushButton("")
            sw.setFixedSize(26, 22)
            sw.setToolTip(label)
            sw.setStyleSheet(f"background:{hex_c};border-radius:5px;border:1px solid #334155;")
            sw.clicked.connect(lambda _=False, h=hex_c: self._apply_quick_swatch(h))
            swatches_row.addWidget(sw)
        swatches_row.addStretch()
        left.addLayout(swatches_row)
        left.addStretch()
        row.addLayout(left, 3)

        # Right column: Generic multi-rig hardware telemetry cards
        right = QFrame()
        right.setObjectName("panelCard")
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(10, 8, 10, 8)
        r_lay.setSpacing(6)
        t_hdr = QLabel("Live Thermal & Rig Telemetry")
        t_hdr.setObjectName("sectionTitle")
        r_lay.addWidget(t_hdr)

        self.tel_cpu_lbl = QLabel("CPU: --%  (--°C)")
        self.tel_gpu_lbl = QLabel("GPU: --%  (--°C)")
        self.tel_ram_lbl = QLabel("RAM: --%")
        self.tel_primary_lbl = QLabel("Thermal Sensor: 45.0°C")
        for lbl in (self.tel_cpu_lbl, self.tel_gpu_lbl, self.tel_ram_lbl, self.tel_primary_lbl):
            lbl.setStyleSheet("font-size:12px;font-weight:600;color:#E2E8F0;")
            r_lay.addWidget(lbl)
        r_lay.addStretch()
        row.addWidget(right, 2)

        self.tabs.addTab(tab, "🎨 Color / Thermal")

    def _pick_studio_color(self, is_primary: bool):
        init = QColor(*(self._primary_rgb if is_primary else self._secondary_rgb))
        chosen = QColorDialog.getColor(init, self, "Pick Studio RGB Color")
        if chosen.isValid():
            rgb = (chosen.red(), chosen.green(), chosen.blue())
            if is_primary:
                self._primary_rgb = rgb
            else:
                self._secondary_rgb = rgb
            self._update_studio_color_buttons()
            self._emit_studio_color()

    def _apply_quick_swatch(self, hex_c: str):
        c = QColor(hex_c)
        self._primary_rgb = (c.red(), c.green(), c.blue())
        self._update_studio_color_buttons()
        self._emit_studio_color()

    def _update_studio_color_buttons(self):
        p_hex = f"#{self._primary_rgb[0]:02x}{self._primary_rgb[1]:02x}{self._primary_rgb[2]:02x}"
        s_hex = f"#{self._secondary_rgb[0]:02x}{self._secondary_rgb[1]:02x}{self._secondary_rgb[2]:02x}"
        self.primary_pick_btn.setText(f"Primary {p_hex.upper()}")
        self.primary_pick_btn.setStyleSheet(f"border-left: 8px solid {p_hex};")
        self.secondary_pick_btn.setText(f"Secondary {s_hex.upper()}")
        self.secondary_pick_btn.setStyleSheet(f"border-left: 8px solid {s_hex};")

    def _emit_studio_color(self):
        mode = self.studio_mode_combo.currentText()
        r, g, b = self._primary_rgb
        self.custom_color_applied.emit(r, g, b, mode, self._secondary_rgb)

    # -----------------------------------------------------------------------
    # Tab 2: Devices & Overrides
    # -----------------------------------------------------------------------
    def _build_devices_overrides_tab(self):
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(6, 4, 6, 4)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter)

        # Left list
        left_panel = QWidget()
        l_lay = QVBoxLayout(left_panel)
        l_lay.setContentsMargins(0, 0, 4, 0)
        l_lay.setSpacing(4)
        self.dev_list = QListWidget()
        self.dev_list.currentItemChanged.connect(self._on_dev_selected)
        l_lay.addWidget(self.dev_list, 1)

        reset_all_btn = QPushButton("Reset All Device Overrides")
        reset_all_btn.clicked.connect(self.device_overrides_reset.emit)
        l_lay.addWidget(reset_all_btn)
        splitter.addWidget(left_panel)

        # Right override scroll form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_host = QWidget()
        grid = QGridLayout(form_host)
        grid.setContentsMargins(8, 4, 8, 4)
        grid.setSpacing(6)

        self.dev_header_lbl = QLabel("Select a detected device on the left")
        self.dev_header_lbl.setObjectName("sectionTitle")
        grid.addWidget(self.dev_header_lbl, 0, 0, 1, 4)

        self.dev_enabled_chk = QCheckBox("Enabled (Include in RGB)")
        self.dev_enabled_chk.stateChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_enabled_chk, 1, 0, 1, 2)

        self.dev_follow_chk = QCheckBox("Follow Global Preset")
        self.dev_follow_chk.stateChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_follow_chk, 1, 2, 1, 2)

        grid.addWidget(QLabel("Custom Alias:"), 2, 0)
        self.dev_alias_edit = QLineEdit()
        self.dev_alias_edit.setPlaceholderText("e.g. Case Fans, AIO Pump, RAM...")
        self.dev_alias_edit.editingFinished.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_alias_edit, 2, 1)

        grid.addWidget(QLabel("Zone:"), 2, 2)
        self.dev_zone_combo = QComboBox()
        for z in ALLOWED_ZONES:
            self.dev_zone_combo.addItem(z)
        self.dev_zone_combo.currentTextChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_zone_combo, 2, 3)

        grid.addWidget(QLabel("Channel Order:"), 3, 0)
        self.dev_order_combo = QComboBox()
        for o in CHANNEL_ORDERS:
            self.dev_order_combo.addItem(o)
        self.dev_order_combo.currentTextChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_order_combo, 3, 1)

        grid.addWidget(QLabel("Brightness Cap %:"), 3, 2)
        self.dev_cap_spin = QSpinBox()
        self.dev_cap_spin.setRange(0, 100)
        self.dev_cap_spin.valueChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_cap_spin, 3, 3)

        grid.addWidget(QLabel("OpenRGB Mode:"), 4, 0)
        self.dev_orgb_mode_combo = QComboBox()
        self.dev_orgb_mode_combo.setEditable(True)
        for m in ("auto", "Direct", "Static", "Breathing"):
            self.dev_orgb_mode_combo.addItem(m)
        self.dev_orgb_mode_combo.currentTextChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_orgb_mode_combo, 4, 1)

        grid.addWidget(QLabel("Standalone Mode:"), 4, 2)
        self.dev_custom_mode_combo = QComboBox()
        for m in ALLOWED_DEVICE_MODES:
            self.dev_custom_mode_combo.addItem(m)
        self.dev_custom_mode_combo.currentTextChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_custom_mode_combo, 4, 3)

        self.dev_c1_btn = QPushButton("Standalone Primary")
        self.dev_c1_btn.clicked.connect(lambda: self._pick_dev_color(True))
        grid.addWidget(self.dev_c1_btn, 5, 0, 1, 2)

        self.dev_c2_btn = QPushButton("Standalone Secondary")
        self.dev_c2_btn.clicked.connect(lambda: self._pick_dev_color(False))
        grid.addWidget(self.dev_c2_btn, 5, 2, 1, 2)

        grid.addWidget(QLabel("Standalone Bright %:"), 6, 0)
        self.dev_bright_spin = QSpinBox()
        self.dev_bright_spin.setRange(0, 100)
        self.dev_bright_spin.valueChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_bright_spin, 6, 1)

        grid.addWidget(QLabel("Standalone Speed:"), 6, 2)
        self.dev_speed_spin = QSpinBox()
        self.dev_speed_spin.setRange(1, 100)
        self.dev_speed_spin.valueChanged.connect(self._on_dev_form_changed)
        grid.addWidget(self.dev_speed_spin, 6, 3)

        flash_btn = QPushButton("⚡ Flash Test Device")
        flash_btn.setProperty("accent", "true")
        flash_btn.clicked.connect(self._flash_selected_device)
        grid.addWidget(flash_btn, 7, 0, 1, 4)

        scroll.setWidget(form_host)
        splitter.addWidget(scroll)
        splitter.setSizes([260, 620])

        self.tabs.addTab(tab, "🎛️ Device Overrides")

    def select_device(self, device_id: str):
        self.tabs.setCurrentIndex(1)
        for i in range(self.dev_list.count()):
            it = self.dev_list.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == device_id:
                self.dev_list.setCurrentRow(i)
                break

    def _on_dev_selected(self, cur: Optional[QListWidgetItem], _prev: Optional[QListWidgetItem]):
        if cur is None:
            return
        self._selected_device_id = str(cur.data(Qt.ItemDataRole.UserRole))
        self._populate_device_form()

    def _populate_device_form(self):
        dev = next((d for d in self._devices if d.id == self._selected_device_id), None)
        if dev is None:
            return
        ov = normalize_device_override(self._overrides.get(dev.id), dev.default_zone)
        self._loading_dev_form = True
        try:
            self.dev_header_lbl.setText(f"{dev.icon} {dev.name} ({dev.vendor} · {dev.backend} · {dev.led_count} LEDs)")
            self.dev_enabled_chk.setChecked(bool(ov["enabled"]))
            self.dev_follow_chk.setChecked(bool(ov["follow_preset"]))
            self.dev_alias_edit.setText(ov["alias"])
            self.dev_zone_combo.setCurrentText(ov["zone"])
            self.dev_order_combo.setCurrentText(ov["channel_order"])
            self.dev_cap_spin.setValue(int(ov["brightness_scale"]))
            self.dev_orgb_mode_combo.setCurrentText(ov["openrgb_mode"])
            self.dev_custom_mode_combo.setCurrentText(ov["mode"])
            self.dev_bright_spin.setValue(int(ov["brightness"]))
            self.dev_speed_spin.setValue(int(ov["speed"]))
            self._dev_c1 = (ov["color"]["r"], ov["color"]["g"], ov["color"]["b"])
            self._dev_c2 = (ov["secondary_color"]["r"], ov["secondary_color"]["g"], ov["secondary_color"]["b"])
            self._update_dev_color_buttons()
            standalone = not ov["follow_preset"]
            for w in (self.dev_custom_mode_combo, self.dev_c1_btn, self.dev_c2_btn, self.dev_bright_spin, self.dev_speed_spin):
                w.setEnabled(standalone)
        finally:
            self._loading_dev_form = False

    def _update_dev_color_buttons(self):
        h1 = f"#{self._dev_c1[0]:02x}{self._dev_c1[1]:02x}{self._dev_c1[2]:02x}"
        h2 = f"#{self._dev_c2[0]:02x}{self._dev_c2[1]:02x}{self._dev_c2[2]:02x}"
        self.dev_c1_btn.setStyleSheet(f"border-left: 8px solid {h1};")
        self.dev_c2_btn.setStyleSheet(f"border-left: 8px solid {h2};")

    def _pick_dev_color(self, is_primary: bool):
        if not self._selected_device_id:
            return
        init = QColor(*(self._dev_c1 if is_primary else self._dev_c2))
        chosen = QColorDialog.getColor(init, self, "Select Device Custom Color")
        if chosen.isValid():
            rgb = (chosen.red(), chosen.green(), chosen.blue())
            if is_primary:
                self._dev_c1 = rgb
            else:
                self._dev_c2 = rgb
            self._update_dev_color_buttons()
            self._on_dev_form_changed()

    def _on_dev_form_changed(self, *_args):
        if self._loading_dev_form or not self._selected_device_id:
            return
        patch = {
            "enabled": self.dev_enabled_chk.isChecked(),
            "follow_preset": self.dev_follow_chk.isChecked(),
            "alias": self.dev_alias_edit.text().strip(),
            "zone": self.dev_zone_combo.currentText(),
            "channel_order": self.dev_order_combo.currentText(),
            "brightness_scale": self.dev_cap_spin.value(),
            "openrgb_mode": self.dev_orgb_mode_combo.currentText().strip() or "auto",
            "mode": self.dev_custom_mode_combo.currentText(),
            "brightness": self.dev_bright_spin.value(),
            "speed": self.dev_speed_spin.value(),
            "color": {"r": self._dev_c1[0], "g": self._dev_c1[1], "b": self._dev_c1[2]},
            "secondary_color": {"r": self._dev_c2[0], "g": self._dev_c2[1], "b": self._dev_c2[2]},
        }
        standalone = not patch["follow_preset"]
        for w in (self.dev_custom_mode_combo, self.dev_c1_btn, self.dev_c2_btn, self.dev_bright_spin, self.dev_speed_spin):
            w.setEnabled(standalone)
        self.device_override_changed.emit(self._selected_device_id, patch)

    def _flash_selected_device(self):
        if self._selected_device_id:
            self.device_flash_requested.emit(self._selected_device_id, *self._primary_rgb)

    # -----------------------------------------------------------------------
    # Tab 3: Cursed Dojo (In-Window Typing Arena)
    # -----------------------------------------------------------------------
    def _build_dojo_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        top = QHBoxLayout()
        hdr = QLabel("🥋 Cursed Dojo — In-App Black Flash Typing Arena")
        hdr.setObjectName("sectionTitle")
        top.addWidget(hdr)
        top.addStretch()

        self.dojo_wpm_lbl = QLabel("0.0 WPM")
        self.dojo_wpm_lbl.setStyleSheet("font-size:14px;font-weight:800;color:#38BDF8;")
        self.dojo_apm_lbl = QLabel("0 APM")
        self.dojo_apm_lbl.setObjectName("mutedLabel")
        self.dojo_zone_badge = QLabel("WARMING UP")
        self.dojo_zone_badge.setStyleSheet(
            "padding:2px 8px;border-radius:5px;font-size:11px;font-weight:700;background:#181D2C;color:#94A3B8;"
        )
        top.addWidget(self.dojo_wpm_lbl)
        top.addWidget(self.dojo_apm_lbl)
        top.addWidget(self.dojo_zone_badge)
        lay.addLayout(top)

        prompt_lbl = QLabel(
            "Focus here and type rapidly to build Black Flash momentum (>= 90 WPM flashes your keyboard crimson!). "
            "Measured strictly while focused here — zero global key hooks."
        )
        prompt_lbl.setObjectName("mutedLabel")
        prompt_lbl.setWordWrap(True)
        lay.addWidget(prompt_lbl)

        self.dojo_input = QPlainTextEdit()
        self.dojo_input.setPlaceholderText(
            "Throughout Heaven and Earth, I alone am the Honored One... "
            "By the Blood of Sanguinius, unleash the Ninth Legion..."
        )
        self.dojo_input.textChanged.connect(self.dojo_keystroke.emit)
        lay.addWidget(self.dojo_input, 1)

        self.tabs.addTab(tab, "🥋 Cursed Dojo")

    def update_dojo_stats(self, wpm: float, apm: float, in_the_zone: bool):
        self.dojo_wpm_lbl.setText(f"{wpm:.1f} WPM")
        self.dojo_apm_lbl.setText(f"{apm:.0f} APM")
        if in_the_zone:
            self.dojo_zone_badge.setText("⚡ BLACK FLASH ZONE!")
            self.dojo_zone_badge.setStyleSheet(
                "padding:2px 8px;border-radius:5px;font-size:11px;font-weight:800;background:#7F1D1D;color:#FECACA;border:1px solid #EF4444;"
            )
        else:
            self.dojo_zone_badge.setText("FOCUSED")
            self.dojo_zone_badge.setStyleSheet(
                "padding:2px 8px;border-radius:5px;font-size:11px;font-weight:700;background:#181D2C;color:#94A3B8;"
            )

    # -----------------------------------------------------------------------
    # Tab 4: AI Forge
    # -----------------------------------------------------------------------
    def _build_ai_forge_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)

        top = QHBoxLayout()
        hdr = QLabel("✨ AI Technique Forge (Gemini 2.5 Flash + Offline Synthesizer)")
        hdr.setObjectName("sectionTitle")
        top.addWidget(hdr)
        top.addStretch()
        key_btn = QPushButton("🔑 Gemini API Key")
        key_btn.clicked.connect(self._open_api_key_dialog)
        top.addWidget(key_btn)
        lay.addLayout(top)

        inp_row = QHBoxLayout()
        self.ai_prompt_edit = QLineEdit()
        self.ai_prompt_edit.setPlaceholderText("Describe a domain, relic, or vibe (e.g. 'Baal Void Crimson Angel', 'Cyberpunk Neon Rain')...")
        self.ai_prompt_edit.returnPressed.connect(self._start_ai_forge)
        self.ai_forge_btn = QPushButton("✨ Forge Technique")
        self.ai_forge_btn.setProperty("accent", "true")
        self.ai_forge_btn.clicked.connect(self._start_ai_forge)
        inp_row.addWidget(self.ai_prompt_edit, 1)
        inp_row.addWidget(self.ai_forge_btn)
        lay.addLayout(inp_row)

        seeds = QHBoxLayout()
        seeds.addWidget(QLabel("Seeds:"))
        for seed in (
            "Sanguine Golden Halo",
            "Starlight Singularity",
            "Phantom Vermilion Flame",
            "Aurora Sanctuary",
            "Tempest Raijin",
        ):
            sb = QPushButton(seed)
            sb.setStyleSheet("padding:3px 8px;font-size:11px;")
            sb.clicked.connect(lambda _=False, s=seed: self._forge_with_seed(s))
            seeds.addWidget(sb)
        seeds.addStretch()
        lay.addLayout(seeds)

        self.ai_status_lbl = QLabel("Ready to forge custom presets into your active library.")
        self.ai_status_lbl.setObjectName("mutedLabel")
        lay.addWidget(self.ai_status_lbl)
        lay.addStretch()

        self.tabs.addTab(tab, "✨ AI Forge")

    def _open_api_key_dialog(self):
        dlg = ApiKeyDialog(current_key=gemini_generator.get_api_key(), parent=self)
        if dlg.exec() and dlg.saved_key is not None:
            gemini_generator.save_api_key(dlg.saved_key)
            self.ai_status_lbl.setText("Saved Gemini API key cleanly to your local user config directory.")

    def _forge_with_seed(self, seed: str):
        self.ai_prompt_edit.setText(seed)
        self._start_ai_forge()

    def _start_ai_forge(self):
        prompt = self.ai_prompt_edit.text().strip() or "Sanguine Golden Halo"
        self.ai_forge_btn.setEnabled(False)
        self.ai_status_lbl.setText(f"Forging '{prompt}'...")

        def _worker():
            try:
                res = gemini_generator.generate_technique(prompt)
                self._ai_forge_finished.emit(True, res, f"Forged '{res.get('name', prompt)}' cleanly!")
            except Exception as exc:
                self._ai_forge_finished.emit(False, {}, f"Forge error: {exc}")

        threading.Thread(target=_worker, daemon=True, name="AIForgeWorker").start()

    def _on_ai_forge_done(self, ok: bool, data: Any, msg: str):
        self.ai_forge_btn.setEnabled(True)
        self.ai_status_lbl.setText(msg)
        if ok and isinstance(data, dict):
            self.ai_technique_forged.emit(data)

    # -----------------------------------------------------------------------
    # Tab 5: Portable Settings & Bundle Share
    # -----------------------------------------------------------------------
    def _build_portable_settings_tab(self):
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(6, 4, 6, 4)
        outer.setSpacing(6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setSpacing(6)

        # OpenRGB section
        grid.addWidget(QLabel("OpenRGB Host:"), 0, 0)
        self.orgb_host_edit = QLineEdit()
        grid.addWidget(self.orgb_host_edit, 0, 1)

        grid.addWidget(QLabel("Port:"), 0, 2)
        self.orgb_port_spin = QSpinBox()
        self.orgb_port_spin.setRange(1, 65535)
        grid.addWidget(self.orgb_port_spin, 0, 3)

        grid.addWidget(QLabel("OpenRGB.exe Path:"), 1, 0)
        self.orgb_exe_edit = QLineEdit()
        self.orgb_exe_edit.setPlaceholderText("Auto-discover")
        grid.addWidget(self.orgb_exe_edit, 1, 1, 1, 2)
        browse_orgb = QPushButton("Browse…")
        browse_orgb.clicked.connect(lambda: self._browse_file(self.orgb_exe_edit, "Select OpenRGB Executable"))
        grid.addWidget(browse_orgb, 1, 3)

        self.orgb_enabled_chk = QCheckBox("Enable OpenRGB")
        self.orgb_autolaunch_chk = QCheckBox("Auto-launch OpenRGB Server")
        grid.addWidget(self.orgb_enabled_chk, 2, 0, 1, 2)
        grid.addWidget(self.orgb_autolaunch_chk, 2, 2, 1, 2)

        # SteelSeries section
        grid.addWidget(QLabel("GameSense Addr:"), 3, 0)
        self.ss_addr_edit = QLineEdit()
        self.ss_addr_edit.setPlaceholderText("Auto (coreProps.json)")
        grid.addWidget(self.ss_addr_edit, 3, 1)

        grid.addWidget(QLabel("OLED Output:"), 3, 2)
        self.ss_oled_combo = QComboBox()
        for opt in ALLOWED_OLED_PREFS:
            self.ss_oled_combo.addItem(opt)
        grid.addWidget(self.ss_oled_combo, 3, 3)

        grid.addWidget(QLabel("coreProps.json:"), 4, 0)
        self.ss_props_edit = QLineEdit()
        self.ss_props_edit.setPlaceholderText("Auto-discover")
        grid.addWidget(self.ss_props_edit, 4, 1, 1, 2)
        browse_props = QPushButton("Browse…")
        browse_props.clicked.connect(lambda: self._browse_file(self.ss_props_edit, "Select SteelSeries coreProps.json", "JSON (*.json)"))
        grid.addWidget(browse_props, 4, 3)

        self.ss_enabled_chk = QCheckBox("Enable SteelSeries")
        self.ss_kb_chk = QCheckBox("SteelSeries Keyboard")
        self.ss_mouse_chk = QCheckBox("SteelSeries Mouse")
        ss_chk_row = QHBoxLayout()
        ss_chk_row.addWidget(self.ss_enabled_chk)
        ss_chk_row.addWidget(self.ss_kb_chk)
        ss_chk_row.addWidget(self.ss_mouse_chk)
        ss_chk_row.addStretch()
        grid.addLayout(ss_chk_row, 5, 0, 1, 4)

        # Telemetry & Audio Loopback section
        grid.addWidget(QLabel("LHM DLL Path:"), 6, 0)
        self.tel_dll_edit = QLineEdit()
        self.tel_dll_edit.setPlaceholderText("Auto-discover LibreHardwareMonitorLib.dll")
        grid.addWidget(self.tel_dll_edit, 6, 1, 1, 2)
        browse_lhm = QPushButton("Browse…")
        browse_lhm.clicked.connect(lambda: self._browse_file(self.tel_dll_edit, "Select LibreHardwareMonitorLib.dll", "DLL (*.dll)"))
        grid.addWidget(browse_lhm, 6, 3)

        grid.addWidget(QLabel("Sensor Source:"), 7, 0)
        self.tel_src_combo = QComboBox()
        for src in ALLOWED_SENSOR_SOURCES:
            self.tel_src_combo.addItem(src)
        grid.addWidget(self.tel_src_combo, 7, 1)

        grid.addWidget(QLabel("Thermal °C (Low/Mid/High):"), 7, 2)
        th_row = QHBoxLayout()
        self.th_low = QDoubleSpinBox()
        self.th_mid = QDoubleSpinBox()
        self.th_high = QDoubleSpinBox()
        for sp in (self.th_low, self.th_mid, self.th_high):
            sp.setRange(20, 115)
            sp.setDecimals(0)
            th_row.addWidget(sp)
        grid.addLayout(th_row, 7, 3)

        grid.addWidget(QLabel("Audio Loopback:"), 8, 0)
        self.audio_dev_combo = QComboBox()
        grid.addWidget(self.audio_dev_combo, 8, 1, 1, 2)
        self.refresh_audio_btn = QPushButton("↻ Audio Devices")
        grid.addWidget(self.refresh_audio_btn, 8, 3)

        grid.addWidget(QLabel("Audio Sensitivity:"), 9, 0)
        self.audio_sens_spin = QDoubleSpinBox()
        self.audio_sens_spin.setRange(0.2, 5.0)
        self.audio_sens_spin.setSingleStep(0.1)
        grid.addWidget(self.audio_sens_spin, 9, 1)

        grid.addWidget(QLabel("Audio Decay:"), 9, 2)
        self.audio_decay_spin = QDoubleSpinBox()
        self.audio_decay_spin.setRange(0.50, 0.98)
        self.audio_decay_spin.setSingleStep(0.02)
        grid.addWidget(self.audio_decay_spin, 9, 3)

        scroll.setWidget(host)
        outer.addWidget(scroll, 1)

        # Action bar: Apply + Sanitized Bundle Share + Import + Reset
        act = QHBoxLayout()
        apply_btn = QPushButton("Apply Portable Settings")
        apply_btn.setProperty("accent", "true")
        apply_btn.clicked.connect(self._emit_portable_config)
        act.addWidget(apply_btn)

        export_btn = QPushButton("📦 Export Shareable Bundle")
        export_btn.setToolTip("Exports presets, overrides & safe settings (strips local paths & API keys)")
        export_btn.clicked.connect(lambda: self.bundle_export_requested.emit(True))
        act.addWidget(export_btn)

        import_btn = QPushButton("📥 Import Bundle")
        import_btn.clicked.connect(self._import_bundle_dialog)
        act.addWidget(import_btn)

        reset_btn = QPushButton("Reset Defaults")
        reset_btn.clicked.connect(self.defaults_reset_requested.emit)
        act.addWidget(reset_btn)
        outer.addLayout(act)

        self.tabs.addTab(tab, "⚙️ Portable Settings")

    def _browse_file(self, target_edit: QLineEdit, caption: str, file_filter: str = "All Files (*)"):
        path, _ = QFileDialog.getOpenFileName(self, caption, "", file_filter)
        if path:
            target_edit.setText(path)

    def _emit_portable_config(self):
        patch = {
            "backends": {
                "openrgb": {
                    "enabled": self.orgb_enabled_chk.isChecked(),
                    "host": self.orgb_host_edit.text().strip() or "127.0.0.1",
                    "port": self.orgb_port_spin.value(),
                    "auto_launch": self.orgb_autolaunch_chk.isChecked(),
                    "exe_path": self.orgb_exe_edit.text().strip(),
                },
                "steelseries": {
                    "enabled": self.ss_enabled_chk.isChecked(),
                    "core_props_path": self.ss_props_edit.text().strip(),
                    "address": self.ss_addr_edit.text().strip(),
                    "keyboard_enabled": self.ss_kb_chk.isChecked(),
                    "mouse_enabled": self.ss_mouse_chk.isChecked(),
                    "oled_enabled": self.ss_oled_combo.currentText(),
                },
            },
            "telemetry": {
                "lhm_dll_path": self.tel_dll_edit.text().strip(),
                "sensor_source": self.tel_src_combo.currentText(),
                "thermal_low": self.th_low.value(),
                "thermal_mid": self.th_mid.value(),
                "thermal_high": self.th_high.value(),
            },
            "audio_reactive": {
                "device_id": str(self.audio_dev_combo.currentData() or "default"),
                "sensitivity": float(self.audio_sens_spin.value()),
                "decay": float(self.audio_decay_spin.value()),
            },
        }
        self.portable_config_applied.emit(patch)

    def _import_bundle_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import CursedChroma Bundle", "", "JSON Files (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                bundle = json.load(f)
            if isinstance(bundle, dict):
                self.bundle_import_requested.emit(bundle)
        except Exception as exc:
            QMessageBox.warning(self, "Import Error", f"Could not load bundle:\n{exc}")

    # -----------------------------------------------------------------------
    # State Synchronization
    # -----------------------------------------------------------------------
    def sync_devices(self, devices: List[HardwareDevice], overrides: Dict[str, Any]):
        self._devices = list(devices)
        self._overrides = dict(overrides or {})
        cur_sig = [self.dev_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.dev_list.count())]
        new_sig = [d.id for d in self._devices]
        if cur_sig != new_sig:
            self.dev_list.clear()
            for dev in self._devices:
                ov = normalize_device_override(self._overrides.get(dev.id), dev.default_zone)
                it = QListWidgetItem(f"{dev.icon} {ov['alias'] or dev.name}")
                it.setData(Qt.ItemDataRole.UserRole, dev.id)
                self.dev_list.addItem(it)
            if self._devices and not self._selected_device_id:
                self._selected_device_id = self._devices[0].id
                self.dev_list.setCurrentRow(0)
        else:
            for i in range(self.dev_list.count()):
                it = self.dev_list.item(i)
                did = str(it.data(Qt.ItemDataRole.UserRole))
                dev = next((d for d in self._devices if d.id == did), None)
                if dev:
                    ov = normalize_device_override(self._overrides.get(did), dev.default_zone)
                    tag = " [EXCL]" if (not ov["enabled"] or ov["zone"] == "excluded") else f" [{ov['zone']}]"
                    it.setText(f"{dev.icon} {ov['alias'] or dev.name}{tag}")

        if not self._loading_dev_form and self._selected_device_id:
            # Keep line edits untouched if user is actively typing
            if not self.dev_alias_edit.hasFocus():
                self._populate_device_form()

    def sync_telemetry(self, stats: Dict[str, Any]):
        cpu = stats.get("cpu") or {}
        gpu = stats.get("gpu") or {}
        ram = stats.get("ram") or {}
        cpu_t = f"{cpu['temp']:.0f}°C" if cpu.get("temp") is not None else "--°C"
        gpu_t = f"{gpu['temp_core']:.0f}°C" if gpu.get("temp_core") is not None else "--°C"
        self.tel_cpu_lbl.setText(f"CPU Load: {float(cpu.get('load', 0)):.0f}%  ({cpu_t})")
        self.tel_gpu_lbl.setText(f"GPU Load: {float(gpu.get('load_core', 0)):.0f}%  ({gpu_t})")
        self.tel_ram_lbl.setText(f"System RAM: {float(ram.get('percent', 0)):.0f}%")
        self.tel_primary_lbl.setText(f"Thermal Control Sensor: {float(stats.get('primary_temp', 45)):.1f}°C")

    def populate_portable_config(self, cfg: Dict[str, Any], audio_devices: List[Dict[str, Any]]):
        orgb = (cfg.get("backends") or {}).get("openrgb") or {}
        ss = (cfg.get("backends") or {}).get("steelseries") or {}
        tel = cfg.get("telemetry") or {}
        aud = cfg.get("audio_reactive") or {}

        self.orgb_host_edit.setText(str(orgb.get("host") or "127.0.0.1"))
        self.orgb_port_spin.setValue(int(orgb.get("port") or 6742))
        self.orgb_exe_edit.setText(str(orgb.get("exe_path") or ""))
        self.orgb_enabled_chk.setChecked(bool(orgb.get("enabled", True)))
        self.orgb_autolaunch_chk.setChecked(bool(orgb.get("auto_launch", True)))

        self.ss_enabled_chk.setChecked(bool(ss.get("enabled", True)))
        self.ss_addr_edit.setText(str(ss.get("address") or ""))
        self.ss_props_edit.setText(str(ss.get("core_props_path") or ""))
        self.ss_oled_combo.setCurrentText(str(ss.get("oled_enabled") or "auto"))
        self.ss_kb_chk.setChecked(bool(ss.get("keyboard_enabled", True)))
        self.ss_mouse_chk.setChecked(bool(ss.get("mouse_enabled", True)))

        self.tel_dll_edit.setText(str(tel.get("lhm_dll_path") or ""))
        self.tel_src_combo.setCurrentText(str(tel.get("sensor_source") or "auto"))
        self.th_low.setValue(float(tel.get("thermal_low", 40.0)))
        self.th_mid.setValue(float(tel.get("thermal_mid", 65.0)))
        self.th_high.setValue(float(tel.get("thermal_high", 80.0)))

        self.audio_sens_spin.setValue(float(aud.get("sensitivity", 1.0)))
        self.audio_decay_spin.setValue(float(aud.get("decay", 0.86)))
        self.refresh_audio_devices(audio_devices, str(aud.get("device_id") or "default"))
        self._update_studio_color_buttons()

    def refresh_audio_devices(self, audio_devices: List[Dict[str, Any]], selected_id: str = "default"):
        self.audio_dev_combo.clear()
        self.audio_dev_combo.addItem("Default Output Loopback", "default")
        for d in audio_devices:
            did = str(d.get("id", "default"))
            if did == "default":
                continue
            self.audio_dev_combo.addItem(str(d.get("name", did)), did)
        idx = self.audio_dev_combo.findData(selected_id)
        self.audio_dev_combo.setCurrentIndex(max(0, idx))

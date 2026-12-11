"""CursedChroma v2 Main Desktop Window (PySide6 Edition), System Tray & In-Window Shortcuts."""

from __future__ import annotations

import os
import re
import time
from typing import Optional, Tuple

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
    QDoubleSpinBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from app.backend.audio_effects import audio_engine
from app.backend.config import atomic_write_json
from app.backend.paths import get_assets_dir
from app.jjk_standalone.engine import JJKHardwareEngine
from app.jjk_standalone.presets import JJK_PRESETS, UNIVERSES, resolve_preset_image_path
from app.ui_qt.bottom_dock import BottomDockWidget
from app.ui_qt.hardware_strip import HardwareStripWidget
from app.ui_qt.modals import ShortcutsDialog
from app.ui_qt.oled_mirror import OledMirrorPanel
from app.ui_qt.preset_grid import PresetBrowserWidget
from app.ui_qt.studio_drawer import StudioDrawer
from app.ui_qt.theme import (
    apply_dark_palette,
    apply_win32_dark_titlebar,
    build_qss,
    load_circle_pixmap,
    load_rounded_pixmap,
)


class CursedChromaWindow(QMainWindow):
    """Main dark obsidian CursedChroma window with OLED mirror, 4 universes, Studio drawer & Tray."""

    _gg_restart_done = Signal(bool, str)

    def __init__(self, engine: JJKHardwareEngine, start_minimized: bool = False):
        super().__init__()
        apply_dark_palette(QApplication.instance())
        self.engine = engine
        self._force_quit_requested = False
        self._last_accent_pair: Tuple[str, str] = ("", "")
        self._last_mini_portrait_key: Tuple[str, str] = ("", "")
        self._last_tel_sync = 0.0
        self._tray: Optional[QSystemTrayIcon] = None

        self.setWindowTitle("CursedChroma — Domain Expansion Studio")
        self.setMinimumSize(980, 680)
        self._restore_geometry()

        icon_png = os.path.join(get_assets_dir(), "jjk_icon.png")
        icon_ico = os.path.join(get_assets_dir(), "jjk_icon.ico")
        if os.path.exists(icon_png):
            self.setWindowIcon(QIcon(icon_png))
        elif os.path.exists(icon_ico):
            self.setWindowIcon(QIcon(icon_ico))

        self._build_ui()
        self._connect_signals()
        self._init_shortcuts()
        self._init_tray()

        self.studio_drawer.populate_portable_config(
            self.engine.get_portable_config(),
            self.engine.list_audio_loopback_devices(),
        )
        self.sync_now(force_grid=True)

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(33)
        self._sync_timer.timeout.connect(self._on_tick)
        self._sync_timer.start()

        self._gg_restart_done.connect(self._show_gg_restart_result)

        if not start_minimized:
            self.show()
            apply_win32_dark_titlebar(self)

    # -----------------------------------------------------------------------
    # UI Assembly
    # -----------------------------------------------------------------------
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # 1. Top Bar + Brand + Active Domain Mini Portrait + 2x Live OLED Mirror
        top_bar = QFrame()
        top_bar.setObjectName("topBar")
        top_lay = QHBoxLayout(top_bar)
        top_lay.setContentsMargins(12, 8, 10, 8)
        top_lay.setSpacing(12)

        brand_icon = QLabel()
        brand_icon.setFixedSize(40, 40)
        png_path = os.path.join(get_assets_dir(), "jjk_icon.png")
        brand_icon.setPixmap(load_rounded_pixmap(png_path, size=40, radius=10, border_hex="#A855F7", border_w=2))
        top_lay.addWidget(brand_icon)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.app_title_lbl = QLabel("CURSED CHROMA")
        self.app_title_lbl.setStyleSheet("font-size:16px;font-weight:900;letter-spacing:1.2px;color:#F8FAFC;")
        self.app_sub_lbl = QLabel("Multi-Universe RGB & OLED Studio · PySide6")
        self.app_sub_lbl.setObjectName("mutedLabel")
        title_col.addWidget(self.app_title_lbl)
        title_col.addWidget(self.app_sub_lbl)
        top_lay.addLayout(title_col)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color:#232A3E;")
        top_lay.addWidget(sep)

        self.active_mini_lbl = QLabel()
        self.active_mini_lbl.setFixedSize(40, 40)
        top_lay.addWidget(self.active_mini_lbl)

        active_col = QVBoxLayout()
        active_col.setSpacing(1)
        self.active_name_lbl = QLabel("Unlimited Void")
        self.active_name_lbl.setStyleSheet("font-size:14px;font-weight:800;color:#F8FAFC;")
        self.active_meta_lbl = QLabel("Gojo Satoru · SPECIAL GRADE")
        self.active_meta_lbl.setStyleSheet("font-size:11px;font-weight:600;color:#00F0FF;")
        active_col.addWidget(self.active_name_lbl)
        active_col.addWidget(self.active_meta_lbl)
        top_lay.addLayout(active_col)

        top_lay.addStretch()

        self.oled_mirror = OledMirrorPanel()
        top_lay.addWidget(self.oled_mirror)
        root.addWidget(top_bar)

        # 2. Live Hardware Strip
        self.hardware_strip = HardwareStripWidget()
        root.addWidget(self.hardware_strip)

        # 3. 4-Universe Switcher + Character Portrait Preset Grid
        self.preset_browser = PresetBrowserWidget()
        root.addWidget(self.preset_browser, 1)

        # 4. Expandable 5-Tab Studio Drawer (collapsed by default)
        self.studio_drawer = StudioDrawer()
        self.studio_drawer.setVisible(False)
        root.addWidget(self.studio_drawer)

        # 5. Persistent Bottom Dock
        self.bottom_dock = BottomDockWidget()
        root.addWidget(self.bottom_dock)

    def _connect_signals(self):
        # OLED Mirror
        self.oled_mirror.mode_changed.connect(self._on_oled_mode_changed)
        self.oled_mirror.replay_clicked.connect(self._on_oled_replay)
        self.oled_mirror.spin_clicked.connect(self._on_oled_spin)

        # Hardware Strip
        self.hardware_strip.device_clicked.connect(self._on_device_chip_clicked)
        self.hardware_strip.rescan_clicked.connect(lambda: self.engine.rescan_hardware_async())
        self.hardware_strip.restart_gg_clicked.connect(self._on_restart_gg)

        # Preset Browser
        self.preset_browser.preset_activated.connect(self._on_preset_clicked)
        self.preset_browser.universe_changed.connect(self.engine.set_active_universe)
        self.preset_browser.favorite_toggled.connect(self._on_favorite_toggled)
        self.preset_browser.sound_requested.connect(self._on_preset_sound)
        self.preset_browser.oled_action_requested.connect(self._on_preset_oled_action)
        self.preset_browser.delete_requested.connect(self._on_preset_delete)

        # Studio Drawer
        self.studio_drawer.custom_color_applied.connect(self._on_studio_color_applied)
        self.studio_drawer.device_override_changed.connect(self._on_device_override_changed)
        self.studio_drawer.device_flash_requested.connect(self._on_device_flash)
        self.studio_drawer.device_overrides_reset.connect(self._on_device_overrides_reset)
        self.studio_drawer.portable_config_applied.connect(self._on_portable_config_applied)
        self.studio_drawer.refresh_audio_btn.clicked.connect(self._on_refresh_audio_devices)
        self.studio_drawer.bundle_export_requested.connect(self._on_export_bundle)
        self.studio_drawer.bundle_import_requested.connect(self._on_import_bundle)
        self.studio_drawer.defaults_reset_requested.connect(self._on_reset_defaults)
        self.studio_drawer.ai_technique_forged.connect(self._on_ai_forged)
        self.studio_drawer.dojo_keystroke.connect(self._on_dojo_keystroke)

        # Bottom Dock
        self.bottom_dock.brightness_changed.connect(self.engine.set_brightness)
        self.bottom_dock.speed_changed.connect(self.engine.set_speed)
        self.bottom_dock.volume_changed.connect(self.engine.set_audio_volume)
        self.bottom_dock.audio_toggled.connect(self._on_audio_toggled)
        self.bottom_dock.audio_reactive_toggled.connect(self._on_music_sync_toggled)
        self.bottom_dock.studio_toggled.connect(self._toggle_studio_drawer)
        self.bottom_dock.tray_toggled.connect(self._on_tray_toggled)
        self.bottom_dock.shortcuts_clicked.connect(self._open_shortcuts)
        self.bottom_dock.power_toggled.connect(self._on_power_toggled)

    # -----------------------------------------------------------------------
    # Strictly In-Window Qt Shortcuts (Zero Global Key Hooks)
    # -----------------------------------------------------------------------
    def _init_shortcuts(self):
        def _bind(seq: str, fn):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(fn)
            return sc

        self._shortcuts = []
        for idx in range(1, 10):
            self._shortcuts.append(_bind(str(idx), lambda i=idx: self._hotkey_preset_num(i)))
        self._shortcuts.append(_bind("Space", lambda: self._hotkey_if_idle(self._on_power_toggled)))
        self._shortcuts.append(_bind("M", lambda: self._hotkey_if_idle(self._on_audio_toggled)))
        self._shortcuts.append(_bind("D", lambda: self._hotkey_if_idle(self._toggle_studio_drawer)))
        self._shortcuts.append(_bind("F", lambda: self._hotkey_if_idle(self.preset_browser.focus_search)))
        self._shortcuts.append(_bind("F1", self._open_shortcuts))
        self._shortcuts.append(_bind("Escape", self._on_escape_pressed))

    def _is_typing_focused(self) -> bool:
        fw = QApplication.focusWidget()
        return isinstance(fw, (QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox))

    def _hotkey_if_idle(self, fn):
        if not self._is_typing_focused():
            fn()

    def _hotkey_preset_num(self, num: int):
        if self._is_typing_focused():
            return
        vis = self.preset_browser.get_visible_presets()
        if 1 <= num <= len(vis):
            self._on_preset_clicked(vis[num - 1]["id"])

    def _on_escape_pressed(self):
        if self.studio_drawer.isVisible():
            self.studio_drawer.setVisible(False)
            self.sync_now()

    # -----------------------------------------------------------------------
    # System Tray Icon
    # -----------------------------------------------------------------------
    def _init_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = None
            return
        tray = QSystemTrayIcon(self.windowIcon(), self)
        tray.setToolTip("CursedChroma RGB")
        tray.activated.connect(self._on_tray_activated)

        menu = QMenu()
        self._tray_active_action = menu.addAction("Active: Unlimited Void")
        self._tray_active_action.setEnabled(False)
        menu.addSeparator()

        show_act = menu.addAction("Open CursedChroma")
        show_act.triggered.connect(self._restore_from_tray)
        menu.addSeparator()

        for uid in sorted(UNIVERSES.keys(), key=lambda k: UNIVERSES[k]["order"]):
            u = UNIVERSES[uid]
            sub = menu.addMenu(u["name"])
            for p in JJK_PRESETS.values():
                if p.get("universe") == uid:
                    act = sub.addAction(f"{p['name']} ({p.get('character', '')})")
                    act.triggered.connect(lambda _=False, pid=p["id"]: self._on_preset_clicked(pid))

        menu.addSeparator()
        pwr_act = menu.addAction("Toggle RGB Power")
        pwr_act.triggered.connect(self._on_power_toggled)
        sfx_act = menu.addAction("Toggle Sound Effects")
        sfx_act.triggered.connect(self._on_audio_toggled)
        menu.addSeparator()
        quit_act = menu.addAction("Quit CursedChroma (Keep LEDs Lit)")
        quit_act.triggered.connect(self._force_quit)

        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
            if self.isVisible():
                self.hide()
            else:
                self._restore_from_tray()

    def _restore_from_tray(self):
        self.showNormal()
        self.activateWindow()
        self.raise_()
        apply_win32_dark_titlebar(self)
        self.sync_now()

    def _force_quit(self):
        self._force_quit_requested = True
        self._save_geometry()
        if self._tray is not None:
            self._tray.hide()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent):  # type: ignore[override]
        self._save_geometry()
        if (
            not self._force_quit_requested
            and self.engine.close_to_tray
            and self._tray is not None
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            event.ignore()
            self.hide()
            self._tray.showMessage(
                "CursedChroma Minimized",
                "Still running in background tray. Right-click tray icon to switch domains or Quit.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            return
        self._sync_timer.stop()
        if self._tray is not None:
            self._tray.hide()
        event.accept()

    def _restore_geometry(self):
        geom = self.engine.window_geometry
        if isinstance(geom, str):
            m = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", geom.strip())
            if m:
                w, h, x, y = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
                self.resize(max(980, w), max(680, h))
                self.move(max(0, x), max(0, y))
                return
        self.resize(1180, 760)

    def _save_geometry(self):
        g = self.geometry()
        self.engine.set_window_geometry(f"{g.width()}x{g.height()}+{g.x()}+{g.y()}")

    # -----------------------------------------------------------------------
    # Event Handlers
    # -----------------------------------------------------------------------
    def _on_preset_clicked(self, pid: str):
        self.engine.activate_preset(pid, play_sound=True)
        self.sync_now()

    def _on_favorite_toggled(self, pid: str):
        self.engine.toggle_favorite(pid)
        self.sync_now(force_grid=True)

    def _on_preset_sound(self, pid: str):
        p = JJK_PRESETS.get(pid)
        if p and p.get("sound"):
            audio_engine.play(p["sound"], max_ms=int(p.get("max_sound_ms", 6500)), force=True)

    def _on_preset_oled_action(self, pid: str):
        self.engine.activate_preset(pid, play_sound=False)
        self.engine.trigger_preset_action_anim(pid, persistent=True)
        self.sync_now()

    def _on_preset_delete(self, pid: str):
        self.engine.delete_technique(pid)
        self.sync_now(force_grid=True)

    def _on_oled_mode_changed(self, mode: str):
        self.engine.set_oled_mode(mode)
        self.sync_now()

    def _on_oled_replay(self):
        pid = self.engine.active_preset if self.engine.active_preset in JJK_PRESETS else self.engine.last_named_preset
        self.engine.trigger_preset_action_anim(pid, persistent=True)
        self.sync_now()

    def _on_oled_spin(self):
        self.engine.trigger_hakari_slot_roll()
        self.sync_now()

    def _on_device_chip_clicked(self, dev_id: str):
        if not self.studio_drawer.isVisible():
            self.studio_drawer.setVisible(True)
        self.studio_drawer.select_device(dev_id)
        self.sync_now()

    def _on_restart_gg(self):
        self.hardware_strip.restart_gg_btn.setEnabled(False)
        self.engine.restart_steelseries_gg_async(
            on_complete=lambda ok, msg: self._gg_restart_done.emit(ok, msg)
        )

    def _show_gg_restart_result(self, ok: bool, msg: str):
        self.hardware_strip.restart_gg_btn.setEnabled(True)
        QMessageBox.information(self, "SteelSeries GG", msg)

    def _on_studio_color_applied(self, r: int, g: int, b: int, mode: str, secondary):
        self.engine.set_custom_color(r, g, b, mode=mode, secondary=secondary)
        self.sync_now()

    def _on_device_override_changed(self, dev_id: str, patch: dict):
        dev = next((d for d in self.engine.get_all_devices() if d.id == dev_id), None)
        def_zone = dev.default_zone if dev else "zone_a"
        self.engine.update_device_override(dev_id, patch, default_zone=def_zone)
        self.sync_now()

    def _on_device_flash(self, dev_id: str, r: int, g: int, b: int):
        self.engine.test_flash_target(dev_id, r, g, b)

    def _on_device_overrides_reset(self):
        self.engine.reset_device_overrides()
        self.sync_now()

    def _on_portable_config_applied(self, patch: dict):
        self.engine.update_portable_config(patch)
        self.engine.rescan_hardware_async()
        self.sync_now()
        QMessageBox.information(self, "Portable Settings", "Settings saved and applied cleanly.")

    def _on_refresh_audio_devices(self):
        aud_cfg = self.engine.get_portable_config().get("audio_reactive") or {}
        self.studio_drawer.refresh_audio_devices(
            self.engine.list_audio_loopback_devices(),
            str(aud_cfg.get("device_id") or "default"),
        )

    def _on_export_bundle(self, sanitize: bool):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Shareable CursedChroma Bundle",
            "cursed_chroma_bundle.json",
            "JSON Files (*.json)",
        )
        if not path:
            return
        bundle = self.engine.export_portable_bundle(sanitize=sanitize)
        atomic_write_json(path, bundle)
        QMessageBox.information(
            self,
            "Bundle Exported",
            f"Exported sanitized shareable bundle to:\n{path}\n\n"
            "Local machine paths and Gemini API keys were automatically stripped.",
        )

    def _on_import_bundle(self, bundle: dict):
        self.engine.import_portable_bundle(bundle)
        self.studio_drawer.populate_portable_config(
            self.engine.get_portable_config(),
            self.engine.list_audio_loopback_devices(),
        )
        self.sync_now(force_grid=True)
        QMessageBox.information(self, "Bundle Imported", "Imported profile bundle and presets cleanly.")

    def _on_reset_defaults(self):
        cfg = self.engine.config_manager.reset_defaults()
        self.engine.update_portable_config(cfg)
        self.studio_drawer.populate_portable_config(cfg, self.engine.list_audio_loopback_devices())
        self.sync_now()

    def _on_ai_forged(self, data: dict):
        pid = self.engine.register_technique(data)
        self.engine.activate_preset(pid, play_sound=True)
        self.sync_now(force_grid=True)

    def _on_dojo_keystroke(self):
        wpm, apm, in_zone = self.engine.record_keystroke()
        self.studio_drawer.update_dojo_stats(wpm, apm, in_zone)

    def _on_audio_toggled(self):
        self.engine.toggle_audio()
        self.sync_now()

    def _on_music_sync_toggled(self):
        self.engine.toggle_audio_reactive()
        self.sync_now()

    def _toggle_studio_drawer(self):
        self.studio_drawer.setVisible(not self.studio_drawer.isVisible())
        self.sync_now()

    def _on_tray_toggled(self):
        self.engine.set_close_to_tray(not self.engine.close_to_tray)
        self.sync_now()

    def _open_shortcuts(self):
        ShortcutsDialog(self).exec()

    def _on_power_toggled(self):
        self.engine.set_power(not self.engine.power)
        self.sync_now()

    # -----------------------------------------------------------------------
    # 30 FPS Synchronization
    # -----------------------------------------------------------------------
    def _on_tick(self):
        if not self.isVisible():
            return
        self.sync_now(force_grid=False)

    def _current_accent_pair(self) -> Tuple[str, str]:
        p = JJK_PRESETS.get(self.engine.active_preset)
        if p:
            return (
                str(p.get("accent_hex") or "#A855F7"),
                str(p.get("secondary_hex") or "#00F0FF"),
            )
        c1 = self.engine.current_color
        c2 = self.engine.secondary_color
        h1 = f"#{int(c1['r']):02x}{int(c1['g']):02x}{int(c1['b']):02x}"
        h2 = f"#{int(c2['r']):02x}{int(c2['g']):02x}{int(c2['b']):02x}"
        return (h1, h2)

    def sync_now(self, force_grid: bool = False):
        accent, secondary = self._current_accent_pair()
        if (accent, secondary) != self._last_accent_pair:
            self._last_accent_pair = (accent, secondary)
            self.setStyleSheet(build_qss(accent, secondary))

        preset = JJK_PRESETS.get(self.engine.active_preset)
        if preset:
            self.active_name_lbl.setText(str(preset["name"]))
            self.active_meta_lbl.setText(f"{preset.get('character', '')} · {preset.get('badge', '')}")
            self.active_meta_lbl.setStyleSheet(f"font-size:11px;font-weight:700;color:{accent};")
            img_path = resolve_preset_image_path(preset)
            if (img_path, accent) != self._last_mini_portrait_key:
                self._last_mini_portrait_key = (img_path, accent)
                self.active_mini_lbl.setPixmap(load_circle_pixmap(img_path, size=40, border_hex=accent))
            if self._tray is not None and hasattr(self, "_tray_active_action"):
                self._tray_active_action.setText(f"Active: {preset['name']}")
        else:
            self.active_name_lbl.setText(f"Custom Studio ({self.engine.mode})")
            self.active_meta_lbl.setText(f"{accent.upper()} / {secondary.upper()}")
            self.active_meta_lbl.setStyleSheet(f"font-size:11px;font-weight:700;color:{accent};")

        cfg = self.engine.get_portable_config()
        oled_pref = str((cfg.get("backends") or {}).get("steelseries", {}).get("oled_enabled") or "auto")
        self.oled_mirror.sync_state(
            bitmap=self.engine.last_oled_bitmap,
            mode=self.engine.oled_mode,
            fps=self.engine.oled_live_fps,
            hw_active=self.engine.oled_hardware_active,
            oled_pref=oled_pref,
            idle_throttled=self.engine.oled_idle_throttled,
            accent_hex=accent,
        )

        devices = self.engine.get_all_devices()
        overrides = cfg.get("device_overrides") or {}
        live_colors = self.engine.device_live_colors
        zone_colors = self.engine.live_zone_colors

        self.hardware_strip.sync_devices(devices, overrides, live_colors, zone_colors)
        self.preset_browser.sync_state(
            self.engine.active_universe,
            self.engine.active_preset,
            self.engine.favorites,
            force_rebuild=force_grid,
        )

        if self.studio_drawer.isVisible():
            self.studio_drawer.sync_devices(devices, overrides)
            now = time.perf_counter()
            if (now - self._last_tel_sync) >= 0.6:
                self._last_tel_sync = now
                self.studio_drawer.sync_telemetry(self.engine.get_telemetry_stats(min_interval=0.5))

        aud_status = self.engine.get_audio_reactive_status()
        aud_active = bool(self.engine.audio_reactive_enabled or self.engine.mode == "audio_reactive")
        aud_levels = (
            float(aud_status.get("bass", 0.0)),
            float(aud_status.get("mid", 0.0)),
            float(aud_status.get("high", 0.0)),
        )
        aud_beat = float(aud_status.get("beat_pulse", 0.0))
        if aud_status.get("last_error"):
            aud_tip = f"Music Sync ({aud_status.get('device_name', 'Fallback')}: {aud_status['last_error']})"
        elif aud_active:
            sig = "Signal Active" if aud_status.get("signal_active") else "Waiting for audio..."
            aud_tip = f"Music Sync: {aud_status.get('device_name', 'Loopback')} — {sig}"
        else:
            aud_tip = "Enable real-time WASAPI Music Sync (Keyboard 22x6 EQ + Beat Surge + OLED Bars)"

        self.bottom_dock.sync_state(
            brightness=self.engine.brightness,
            speed=self.engine.speed,
            audio_enabled=self.engine.audio_enabled,
            audio_volume=self.engine.audio_volume,
            audio_reactive_on=aud_active,
            studio_open=self.studio_drawer.isVisible(),
            close_to_tray=self.engine.close_to_tray,
            power=self.engine.power,
            accent_hex=accent,
            secondary_hex=secondary,
            audio_levels=aud_levels,
            audio_beat=aud_beat,
            audio_tooltip=aud_tip,
        )

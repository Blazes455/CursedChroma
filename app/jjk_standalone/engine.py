"""Unified JJKHardwareEngine orchestrator for CursedChroma v2 (PySide6 Edition).

Combines ConfigManager, OpenRGBAdapter, SteelSeriesAdapter (or MockHardwareAdapter),
EffectsWorker, OledService, AudioEngine, AudioReactiveEngine, and HardwareMonitor
while preserving a clean, thread-safe API for the UI and automated tests.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.backend.audio_effects import audio_engine
from app.backend.audio_reactive import audio_reactive
from app.backend.config import ConfigManager, normalize_device_override
from app.backend.hardware.base import HardwareDevice
from app.backend.hardware.mock_adapter import MockHardwareAdapter
from app.backend.hardware.openrgb_adapter import OpenRGBAdapter
from app.backend.hardware.steelseries_adapter import SteelSeriesAdapter
from app.backend.hardware_monitor import HardwareMonitor
from app.backend.paths import get_legacy_data_dir
from app.backend.per_key_matrix import SteelSeriesMatrixMapper
from app.jjk_standalone.effects_engine import EffectsWorker
from app.jjk_standalone.oled_service import OledService, VALID_OLED_MODES
from app.jjk_standalone.presets import JJK_PRESETS, UNIVERSES


class JJKHardwareEngine:
    VALID_OLED_MODES = VALID_OLED_MODES

    def __init__(
        self,
        async_hardware_init: bool = True,
        mock_mode: Optional[bool] = None,
        data_dir: Optional[str] = None,
        config_path: Optional[str] = None,
        cli_overrides: Optional[Dict[str, Any]] = None,
    ):
        self.lock = threading.RLock()
        self._save_lock = threading.Lock()
        self._save_timer: Optional[threading.Timer] = None

        self.config_manager = ConfigManager(
            data_dir=data_dir,
            config_path=config_path,
            cli_overrides=cli_overrides,
            mock_mode=mock_mode,
        )
        self.mock_mode: bool = self.config_manager.is_mock()
        self.user_data_dir: str = self.config_manager.data_dir
        self.settings_path: str = os.path.join(self.user_data_dir, "jjk_settings.json")

        audio_engine.set_user_data_dir(self.user_data_dir)
        from app.jjk_standalone.gemini_generator import gemini_generator
        gemini_generator.set_user_data_dir(self.user_data_dir)

        cfg = self.config_manager.get()

        # Core state
        self.active_universe: str = "jujutsu_kaisen"
        self.active_preset: str = "unlimited_void"
        self.last_named_preset: str = "unlimited_void"
        self.mode: str = "unlimited_void"
        self.current_color: Dict[str, int] = dict(JJK_PRESETS["unlimited_void"]["color"])
        self.secondary_color: Dict[str, int] = dict(JJK_PRESETS["unlimited_void"]["secondary_color"])
        self.power: bool = True
        self.brightness: int = 100
        self.speed: int = 52
        self.target_device: str = "all"
        self.oled_mode: str = "domain_seal"
        self.simple_view: bool = True
        self.audio_enabled: bool = True
        self.audio_volume: int = 85
        self.close_to_tray: bool = bool(cfg.get("ui", {}).get("close_to_tray", True))
        self.window_geometry: Optional[str] = cfg.get("ui", {}).get("window_geometry")
        self.favorites: List[str] = ["unlimited_void", "ba_radiance"]
        self.audio_reactive_enabled: bool = False

        # Cursed Dojo metrics
        self.typing_history: List[float] = []
        self.apm: float = 0.0
        self.wpm: float = 0.0
        self.current_apm: float = 0.0
        self.current_wpm: float = 0.0
        self.in_the_zone: bool = False

        # Hardware & telemetry subsystems
        self._telemetry_monitor = HardwareMonitor(
            enable_motherboard=False,
            enable_controllers=False,
            cfg=cfg.get("telemetry"),
            mock_mode=self.mock_mode,
        )
        audio_cfg = cfg.get("audio_reactive") or {}
        audio_reactive.mock_mode = self.mock_mode
        audio_reactive.configure(
            device_id=str(audio_cfg.get("device_id") or "default"),
            sensitivity=float(audio_cfg.get("sensitivity", 1.0)),
            decay=float(audio_cfg.get("decay", 0.86)),
        )

        self.mock_adapter: Optional[MockHardwareAdapter] = MockHardwareAdapter(cfg) if self.mock_mode else None
        self.openrgb_adapter = OpenRGBAdapter(cfg.get("backends", {}).get("openrgb"))
        self.steelseries_adapter = SteelSeriesAdapter(cfg.get("backends", {}).get("steelseries"))
        self.steelseries_adapter._get_user_idle_seconds = lambda: self._get_user_idle_seconds()

        # Load persisted presets & user settings before launching workers
        self._load_custom_techniques()
        self._load_settings()
        audio_engine.enabled = self.audio_enabled
        audio_engine.set_volume(self.audio_volume)

        self._effects = EffectsWorker(
            get_state_fn=self._get_effects_state,
            get_devices_fn=self.get_all_devices,
            apply_device_color_fn=self._apply_adapter_device_color,
            dispatch_keyboard_fn=self._dispatch_kb_bitmap,
            dispatch_mouse_fn=self._dispatch_mouse_color,
            get_thermal_temp_fn=lambda src: self._telemetry_monitor.get_thermal_temp(src),
            get_audio_multipliers_fn=lambda: audio_reactive.get_hardware_multipliers(),
            get_audio_spectrum_fn=lambda: (audio_reactive.get_peaks(), audio_reactive.bass, audio_reactive.get_beat_pulse()),
        )
        self._oled = OledService(
            get_state_fn=self._get_oled_state,
            stream_bitmap_fn=lambda bmp, force, now: self.stream_oled_bitmap(bmp, force=force, now=now),
            get_telemetry_fn=lambda min_int: self.get_telemetry_stats(min_interval=min_int),
            get_idle_seconds_fn=lambda: self._get_user_idle_seconds(),
            on_jackpot_fn=lambda: self.activate_preset("idle_death_gamble", play_sound=True),
        )
        self._oled.oled_mode = self.oled_mode
        self._wake_event = self._effects._wake_event
        self._oled_wake = self._oled._wake
        self._stop_effects = False

        if self.mock_mode and self.mock_adapter is not None:
            self.mock_adapter.connect()
        elif async_hardware_init:
            self.rescan_hardware_async()
        else:
            self.init_steelseries()
            self.init_openrgb()

        self._effects.start()
        self._start_oled_worker()
        if not self.mock_mode:
            self._start_memory_leak_sentinel()

    # -----------------------------------------------------------------------
    # Backward-compatible SteelSeries & OLED Properties
    # -----------------------------------------------------------------------
    @property
    def http_session(self) -> Any:
        return self.steelseries_adapter.http_session

    @http_session.setter
    def http_session(self, val: Any):
        self.steelseries_adapter.http_session = val

    @property
    def oled_http_session(self) -> Any:
        return self.steelseries_adapter.http_session

    @property
    def steelseries_connected(self) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.is_connected()
        return self.steelseries_adapter.connected

    @steelseries_connected.setter
    def steelseries_connected(self, val: bool):
        self.steelseries_adapter.connected = bool(val)

    @property
    def steelseries_address(self) -> Optional[str]:
        return self.steelseries_adapter.address

    @steelseries_address.setter
    def steelseries_address(self, val: Optional[str]):
        self.steelseries_adapter.address = val

    @property
    def ss_game(self) -> str:
        return self.steelseries_adapter.GAME_ID

    @ss_game.setter
    def ss_game(self, val: str):
        self.steelseries_adapter.GAME_ID = str(val)

    @property
    def ss_circuit_open(self) -> bool:
        return self.steelseries_adapter.circuit_open

    @ss_circuit_open.setter
    def ss_circuit_open(self, val: bool):
        self.steelseries_adapter.circuit_open = bool(val)

    @property
    def oled_hardware_active(self) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.oled_hardware_active
        return self.steelseries_adapter.oled_hardware_active

    @oled_hardware_active.setter
    def oled_hardware_active(self, val: bool):
        if self.mock_mode and self.mock_adapter is not None:
            self.mock_adapter.oled_hardware_active = bool(val)
        self.steelseries_adapter.oled_hardware_active = bool(val)

    @property
    def mouse_sleep_backoff_active(self) -> bool:
        return self.steelseries_adapter.mouse_sleep_backoff_active

    @mouse_sleep_backoff_active.setter
    def mouse_sleep_backoff_active(self, val: bool):
        self.steelseries_adapter.mouse_sleep_backoff_active = bool(val)

    @property
    def _ss_bound(self) -> bool:
        return self.steelseries_adapter._kb_bound

    @_ss_bound.setter
    def _ss_bound(self, val: bool):
        self.steelseries_adapter._kb_bound = bool(val)

    @property
    def _ss_mouse_bound(self) -> bool:
        return self.steelseries_adapter._mouse_bound

    @_ss_mouse_bound.setter
    def _ss_mouse_bound(self, val: bool):
        self.steelseries_adapter._mouse_bound = bool(val)

    @property
    def _ss_oled_bound(self) -> bool:
        return self.steelseries_adapter._oled_bound

    @_ss_oled_bound.setter
    def _ss_oled_bound(self, val: bool):
        self.steelseries_adapter._oled_bound = bool(val)

    @property
    def _last_sent_ss_bitmap(self):
        return self.steelseries_adapter._last_sent_bitmap

    @_last_sent_ss_bitmap.setter
    def _last_sent_ss_bitmap(self, val):
        self.steelseries_adapter._last_sent_bitmap = val

    @property
    def _last_sent_ss_rgb(self):
        return self.steelseries_adapter._last_sent_kb_rgb

    @_last_sent_ss_rgb.setter
    def _last_sent_ss_rgb(self, val):
        self.steelseries_adapter._last_sent_kb_rgb = val

    @property
    def ss_frames_sent(self) -> int:
        return self.steelseries_adapter.ss_frames_sent

    @ss_frames_sent.setter
    def ss_frames_sent(self, val: int):
        self.steelseries_adapter.ss_frames_sent = int(val)

    @property
    def ss_frames_skipped(self) -> int:
        return self.steelseries_adapter.ss_frames_skipped

    @ss_frames_skipped.setter
    def ss_frames_skipped(self, val: int):
        self.steelseries_adapter.ss_frames_skipped = int(val)

    @property
    def last_oled_bitmap(self) -> Optional[List[int]]:
        return self._oled.last_oled_bitmap

    @last_oled_bitmap.setter
    def last_oled_bitmap(self, val: Optional[List[int]]):
        self._oled.last_oled_bitmap = val

    @property
    def oled_live_fps(self) -> float:
        return self._oled.oled_live_fps

    @property
    def oled_idle_throttled(self) -> bool:
        return self._oled.oled_idle_throttled

    @property
    def live_zone_colors(self) -> Dict[str, Tuple[int, int, int]]:
        return dict(self._effects.live_zone_colors)

    @property
    def device_live_colors(self) -> Dict[str, Tuple[int, int, int]]:
        return dict(self._effects.device_live_colors)

    @property
    def openrgb_client(self) -> Any:
        return self.openrgb_adapter._client

    @openrgb_client.setter
    def openrgb_client(self, val: Any):
        self.openrgb_adapter._client = val

    @property
    def openrgb_connected(self) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.is_connected()
        return self.openrgb_adapter.is_connected()

    @property
    def hardware_devices(self) -> List[HardwareDevice]:
        return self.get_all_devices()

    @property
    def openrgb_devices(self) -> List[HardwareDevice]:
        return [d for d in self.get_all_devices() if d.backend == "openrgb"]

    # -----------------------------------------------------------------------
    # Internal State Providers & Hardware Dispatch Bridges
    # -----------------------------------------------------------------------
    def _get_effects_state(self) -> Dict[str, Any]:
        cfg = self.config_manager.get()
        with self.lock:
            return {
                "power": self.power,
                "mode": self.mode,
                "current_color": dict(self.current_color),
                "secondary_color": dict(self.secondary_color),
                "brightness": self.brightness,
                "speed": self.speed,
                "target_device": self.target_device,
                "audio_reactive_enabled": self.audio_reactive_enabled,
                "device_overrides": dict(cfg.get("device_overrides") or {}),
                "telemetry_cfg": dict(cfg.get("telemetry") or {}),
            }

    def _get_oled_state(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "power": self.power,
                "active_preset": self.active_preset,
                "last_named_preset": self.last_named_preset,
                "speed": self.speed,
                "oled_mode": self.oled_mode,
            }

    def _apply_adapter_device_color(
        self, dev: HardwareDevice, rgb: Tuple[int, int, int], openrgb_mode: str
    ) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.apply_device_color(dev.id, rgb, openrgb_mode=openrgb_mode)
        return self.openrgb_adapter.apply_device_color(dev.id, rgb, openrgb_mode=openrgb_mode)

    def _dispatch_kb_bitmap(self, rgb: Tuple[int, int, int], bitmap: List[List[int]]) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.dispatch_keyboard_bitmap(rgb, bitmap)
        self.steelseries_adapter.enqueue_keyboard(rgb, bitmap)
        return True

    def _dispatch_mouse_color(self, rgb: Tuple[int, int, int]) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.apply_device_color("steelseries_mouse", rgb)
        self.steelseries_adapter.enqueue_mouse(rgb)
        return True

    def get_all_devices(self) -> List[HardwareDevice]:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.get_devices()
        devices: List[HardwareDevice] = []
        devices.extend(self.openrgb_adapter.get_devices())
        devices.extend(self.steelseries_adapter.get_devices())
        return devices

    def init_steelseries(self) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.connect()
        return self.steelseries_adapter.connect()

    def init_openrgb(self) -> bool:
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.connect()
        return self.openrgb_adapter.connect()

    def _start_steelseries_worker(self):
        return None

    def _start_oled_worker(self):
        self._oled.start()

    def rescan_hardware_async(self, on_complete: Optional[Callable[[List[HardwareDevice]], None]] = None):
        def _scan():
            if self.mock_mode and self.mock_adapter is not None:
                devs = self.mock_adapter.rescan()
            else:
                self.steelseries_adapter.rescan()
                self.openrgb_adapter.rescan()
                devs = self.get_all_devices()
            self._effects.wake()
            if on_complete:
                try:
                    on_complete(devs)
                except Exception:
                    pass

        threading.Thread(target=_scan, daemon=True, name="JJKHardwareRescan").start()

    # -----------------------------------------------------------------------
    # Backward-Compatible Direct SteelSeries Hooks (used by tests)
    # -----------------------------------------------------------------------
    @staticmethod
    def _get_user_idle_seconds() -> float:
        return SteelSeriesAdapter._get_user_idle_seconds()

    def _dispatch_steelseries_rgb(
        self,
        base_url: str,
        rgb: Tuple[int, int, int],
        now: Optional[float] = None,
    ) -> bool:
        if base_url and not self.steelseries_adapter.address:
            self.steelseries_adapter.address = base_url.removeprefix("http://").removeprefix("https://").rstrip("/")
        if self.steelseries_adapter.address and not self.steelseries_adapter.connected:
            self.steelseries_adapter.connected = True
        bmp = SteelSeriesMatrixMapper.build_spatial_bitmap(
            rgb[0], rgb[1], rgb[2],
            mode=self.mode,
            phase=time.perf_counter(),
            brightness_scale=max(0.0, min(1.0, self.brightness / 100.0)),
        )
        return self.steelseries_adapter.dispatch_keyboard_bitmap(rgb, bmp, now=now)

    def _dispatch_steelseries_mouse(
        self,
        base_url: str,
        rgb: Tuple[int, int, int],
        now: Optional[float] = None,
    ) -> bool:
        if base_url and not self.steelseries_adapter.address:
            self.steelseries_adapter.address = base_url.removeprefix("http://").removeprefix("https://").rstrip("/")
        if self.steelseries_adapter.address and not self.steelseries_adapter.connected:
            self.steelseries_adapter.connected = True
        return self.steelseries_adapter.dispatch_mouse_rgb(rgb, now=now)

    def stream_oled_bitmap(
        self,
        packed_640: List[int],
        force: bool = False,
        now: Optional[float] = None,
    ) -> bool:
        self._oled.last_oled_bitmap = list(packed_640[:640])
        ss_cfg = (self.config_manager.get().get("backends") or {}).get("steelseries") or {}
        if str(ss_cfg.get("oled_enabled") or "auto").lower() == "off" or not ss_cfg.get("enabled", True):
            self.oled_hardware_active = False
            return False
        if self.mock_mode and self.mock_adapter is not None:
            return self.mock_adapter.stream_oled_bitmap(packed_640, force=force)
        return self.steelseries_adapter.stream_oled_bitmap(packed_640, force=force, now=now)

    def stream_current_preset_oled(self, pulse_on: bool = True):
        packed = self._oled.render_seal_bitmap(self.active_preset, self.last_named_preset, pulse_on=pulse_on)
        if packed:
            self.stream_oled_bitmap(packed)

    def restart_steelseries_gg_async(
        self, on_complete: Optional[Callable[[bool, str], None]] = None
    ):
        self.steelseries_adapter.restart_steelseries_gg_async(on_complete=on_complete)

    # -----------------------------------------------------------------------
    # Settings Load / Save & Legacy Import
    # -----------------------------------------------------------------------
    def _load_custom_techniques(self):
        try:
            from app.jjk_standalone.gemini_generator import gemini_generator
            custom = gemini_generator.load_custom_techniques(self.user_data_dir)
            for pid, p_data in custom.items():
                p_data["is_custom"] = True
                JJK_PRESETS[pid] = p_data
        except Exception as e:
            print(f"[CursedChroma] Custom techniques load warning: {e}")

    def register_technique(self, technique_data: Dict[str, Any]) -> str:
        from app.jjk_standalone.gemini_generator import gemini_generator

        name = technique_data.get("name", "Custom Domain")
        slug = re.sub(r"[^a-zA-Z0-9_]+", "_", name.lower()).strip("_") or "custom_tech"
        pid = f"ai_{slug}"

        def _hex_to_dict(h: str) -> Dict[str, int]:
            hx = str(h or "").lstrip("#")
            if len(hx) == 6:
                return {"r": int(hx[0:2], 16), "g": int(hx[2:4], 16), "b": int(hx[4:6], 16)}
            return {"r": 168, "g": 85, "b": 247}

        preset_entry = dict(technique_data)
        preset_entry["id"] = pid
        preset_entry["is_custom"] = True
        preset_entry["universe"] = preset_entry.get("universe", "jujutsu_kaisen")
        preset_entry["kanji"] = preset_entry.get("kanji", "呪術")
        preset_entry["color"] = _hex_to_dict(preset_entry.get("primary_hex", "#A855F7"))
        preset_entry["secondary_color"] = _hex_to_dict(
            preset_entry.get("secondary_hex", preset_entry.get("primary_hex", "#00F0FF"))
        )
        preset_entry["accent_hex"] = preset_entry.get("primary_hex", "#A855F7")
        preset_entry["secondary_hex"] = preset_entry.get("secondary_hex", "#00F0FF")
        preset_entry["speed"] = int(preset_entry.get("speed", 50))

        JJK_PRESETS[pid] = preset_entry
        custom = gemini_generator.load_custom_techniques(self.user_data_dir)
        custom[pid] = preset_entry
        gemini_generator.save_custom_techniques(custom, self.user_data_dir)
        return pid

    def delete_technique(self, pid: str) -> bool:
        from app.jjk_standalone.gemini_generator import gemini_generator

        if pid not in JJK_PRESETS or not JJK_PRESETS[pid].get("is_custom"):
            return False
        del JJK_PRESETS[pid]
        custom = gemini_generator.load_custom_techniques(self.user_data_dir)
        if pid in custom:
            del custom[pid]
            gemini_generator.save_custom_techniques(custom, self.user_data_dir)
        if self.active_preset == pid:
            self.activate_preset("unlimited_void")
        return True

    def _load_settings(self):
        src_path = self.settings_path
        if not os.path.exists(src_path):
            legacy_path = os.path.join(get_legacy_data_dir(), "jjk_settings.json")
            if os.path.exists(legacy_path):
                src_path = legacy_path
            else:
                return
        try:
            with open(src_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            preset_id = data.get("active_preset", "unlimited_void")
            if preset_id in JJK_PRESETS:
                self.active_preset = preset_id
                self.last_named_preset = preset_id
                p = JJK_PRESETS[preset_id]
                self.mode = p["mode"]
                self.current_color = dict(p["color"])
                self.secondary_color = dict(p.get("secondary_color", p["color"]))
            elif preset_id == "custom":
                self.active_preset = "custom"
                custom_col = data.get("custom_color")
                if isinstance(custom_col, dict) and all(k in custom_col for k in ("r", "g", "b")):
                    self.current_color = {
                        "r": max(0, min(255, int(custom_col["r"]))),
                        "g": max(0, min(255, int(custom_col["g"]))),
                        "b": max(0, min(255, int(custom_col["b"]))),
                    }
                self.mode = str(data.get("custom_mode") or "static")
                last_named = str(data.get("last_named_preset") or "unlimited_void")
                if last_named in JJK_PRESETS:
                    self.last_named_preset = last_named

            self.active_universe = str(data.get("active_universe", "jujutsu_kaisen"))
            if self.active_universe not in UNIVERSES and self.active_universe not in ("all", "favorites"):
                self.active_universe = "jujutsu_kaisen"
            loaded_oled = str(data.get("oled_mode", "domain_seal"))
            self.oled_mode = loaded_oled if loaded_oled in self.VALID_OLED_MODES else "domain_seal"
            self.power = bool(data.get("power", True))
            loaded_bright = int(data.get("brightness", 100))
            self.brightness = max(15, min(100, loaded_bright)) if loaded_bright > 0 else 100
            self.speed = max(1, min(100, int(data.get("speed", 52))))
            self.target_device = "all"
            self.simple_view = bool(data.get("simple_view", True))
            self.audio_enabled = bool(data.get("audio_enabled", True))
            self.audio_volume = max(0, min(100, int(data.get("audio_volume", 85))))
            self.close_to_tray = bool(data.get("close_to_tray", True))
            geom = data.get("window_geometry")
            if isinstance(geom, str) and geom.strip():
                self.window_geometry = geom
            if isinstance(data.get("favorites"), list):
                self.favorites = [str(x) for x in data["favorites"]]
        except Exception as e:
            print(f"[CursedChroma] Settings load warning: {e}")

    def _build_settings_payload(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "active_universe": self.active_universe,
                "active_preset": self.active_preset,
                "last_named_preset": self.last_named_preset,
                "custom_color": dict(self.current_color),
                "custom_mode": self.mode,
                "oled_mode": self.oled_mode,
                "power": self.power,
                "brightness": self.brightness,
                "speed": self.speed,
                "target_device": self.target_device,
                "simple_view": self.simple_view,
                "audio_enabled": self.audio_enabled,
                "audio_volume": self.audio_volume,
                "close_to_tray": self.close_to_tray,
                "window_geometry": self.window_geometry,
                "favorites": list(self.favorites),
            }

    def _flush_settings(self):
        with self._save_lock:
            self._save_timer = None
            try:
                os.makedirs(self.user_data_dir, exist_ok=True)
                payload = self._build_settings_payload()
                tmp_path = f"{self.settings_path}.tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2)
                os.replace(tmp_path, self.settings_path)
            except Exception:
                pass

    def save_settings(self, immediate: bool = False):
        if immediate:
            with self._save_lock:
                if self._save_timer is not None:
                    self._save_timer.cancel()
                    self._save_timer = None
            self._flush_settings()
            return
        with self._save_lock:
            if self._save_timer is not None:
                self._save_timer.cancel()
            timer = threading.Timer(0.35, self._flush_settings)
            timer.daemon = True
            self._save_timer = timer
            timer.start()

    # -----------------------------------------------------------------------
    # Per-Device Overrides & Portable Config API
    # -----------------------------------------------------------------------
    def get_device_override(self, device_id: str, default_zone: str = "zone_a") -> Dict[str, Any]:
        cfg = self.config_manager.get()
        raw = (cfg.get("device_overrides") or {}).get(device_id)
        return normalize_device_override(raw, default_zone=default_zone)

    def update_device_override(self, device_id: str, patch: Dict[str, Any], default_zone: str = "zone_a") -> Dict[str, Any]:
        cur = self.get_device_override(device_id, default_zone=default_zone)
        merged = dict(cur)
        merged.update(patch or {})
        norm = normalize_device_override(merged, default_zone=default_zone)
        self.config_manager.update({"device_overrides": {device_id: norm}})
        self._effects.wake()
        return norm

    def reset_device_overrides(self):
        with self.config_manager._lock:
            self.config_manager._file_config["device_overrides"] = {}
            self.config_manager.save_now()
        self._effects.wake()

    def get_portable_config(self) -> Dict[str, Any]:
        return self.config_manager.get()

    def update_portable_config(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        updated = self.config_manager.update(patch, save=True)
        self.openrgb_adapter.update_config(updated.get("backends", {}).get("openrgb", {}))
        self.steelseries_adapter.update_config(updated.get("backends", {}).get("steelseries", {}))
        self._telemetry_monitor.update_config(updated.get("telemetry", {}))
        a_cfg = updated.get("audio_reactive") or {}
        audio_reactive.configure(
            device_id=a_cfg.get("device_id"),
            sensitivity=a_cfg.get("sensitivity"),
            decay=a_cfg.get("decay"),
        )
        self._effects.wake()
        self._oled.wake()
        return updated

    def set_audio_reactive_device(
        self,
        device_id: str,
        sensitivity: Optional[float] = None,
        decay: Optional[float] = None,
    ) -> Dict[str, Any]:
        patch: Dict[str, Any] = {"audio_reactive": {"device_id": device_id or "default"}}
        if sensitivity is not None:
            patch["audio_reactive"]["sensitivity"] = float(sensitivity)
        if decay is not None:
            patch["audio_reactive"]["decay"] = float(decay)
        updated = self.update_portable_config(patch)
        return dict(updated.get("audio_reactive") or {})

    @staticmethod
    def list_audio_loopback_devices() -> List[Dict[str, Any]]:
        return audio_reactive.list_loopback_devices()

    def export_portable_bundle(self, sanitize: bool = True) -> Dict[str, Any]:
        from app.jjk_standalone.gemini_generator import gemini_generator
        return self.config_manager.export_bundle(
            sanitize=sanitize,
            state=self._build_settings_payload(),
            custom_techniques=gemini_generator.load_custom_techniques(self.user_data_dir),
        )

    def import_portable_bundle(self, bundle: Dict[str, Any]) -> Dict[str, Any]:
        imported_res = self.config_manager.import_bundle(bundle)
        imported_cfg = imported_res.get("config") or self.config_manager.get()
        self.update_portable_config(imported_cfg)

        from app.jjk_standalone.gemini_generator import gemini_generator
        custom_techs = imported_res.get("custom_techniques")
        if isinstance(custom_techs, dict):
            existing = gemini_generator.load_custom_techniques(self.user_data_dir)
            for pid, p_data in custom_techs.items():
                if isinstance(p_data, dict):
                    p_copy = dict(p_data)
                    p_copy["is_custom"] = True
                    existing[pid] = p_copy
                    JJK_PRESETS[pid] = p_copy
            gemini_generator.save_custom_techniques(existing, self.user_data_dir)

        st = imported_res.get("state")
        if isinstance(st, dict):
            if "active_universe" in st:
                self.set_active_universe(str(st["active_universe"]))
            if isinstance(st.get("favorites"), list):
                with self.lock:
                    self.favorites = [str(x) for x in st["favorites"]]
            if st.get("active_preset") in JJK_PRESETS:
                self.activate_preset(str(st["active_preset"]), play_sound=False)
            elif "brightness" in st:
                self.set_brightness(int(st["brightness"]))
            if "oled_mode" in st:
                self.set_oled_mode(str(st["oled_mode"]))
        return imported_cfg

    # -----------------------------------------------------------------------
    # Presets, Colors, Audio, Telemetry, Dojo, Lifecycle
    # -----------------------------------------------------------------------
    def activate_preset(self, preset_id: str, play_sound: bool = True) -> Dict[str, Any]:
        if preset_id not in JJK_PRESETS:
            return {"status": "error", "message": f"Unknown preset: {preset_id}"}
        preset = JJK_PRESETS[preset_id]
        with self.lock:
            self.power = True
            self.target_device = "all"
            self.active_preset = preset_id
            self.last_named_preset = preset_id
            self.mode = preset["mode"]
            self.current_color = dict(preset["color"])
            self.secondary_color = dict(preset.get("secondary_color", preset["color"]))
            self.speed = int(preset.get("speed", self.speed))

        self._effects.wake()
        self.save_settings()

        if play_sound and self.audio_enabled and preset.get("sound"):
            max_ms = int(preset.get("max_sound_ms", 8000))
            audio_engine.play(preset["sound"], max_ms=max_ms)

        try:
            if self.oled_mode == "action_anim":
                self._oled._oled_anim_start = time.perf_counter()
                self._oled._oled_cutin_active = True
                self._oled.push_current_oled_once()
            elif self.oled_mode == "domain_seal":
                self.trigger_preset_action_anim(preset_id, duration=4.5, persistent=False)
            else:
                self._oled.push_current_oled_once()
        except Exception:
            pass
        return {"status": "ok", "preset": preset}

    def set_active_universe(self, universe: str):
        if universe in UNIVERSES or universe in ("all", "favorites"):
            with self.lock:
                self.active_universe = universe
            self.save_settings()

    def toggle_favorite(self, preset_id: str) -> bool:
        with self.lock:
            if preset_id in self.favorites:
                self.favorites.remove(preset_id)
                is_fav = False
            else:
                self.favorites.append(preset_id)
                is_fav = True
        self.save_settings()
        return is_fav

    def _dispatch_audio_reactive_state(self, should_run: bool):
        def _worker():
            try:
                if should_run:
                    audio_reactive.start()
                else:
                    audio_reactive.stop()
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True, name="JJKAudioReactiveToggle").start()

    def toggle_audio_reactive(self) -> bool:
        with self.lock:
            self.audio_reactive_enabled = not self.audio_reactive_enabled
            state = self.audio_reactive_enabled
        if state:
            self.set_oled_mode("graphic_eq")
        else:
            if self.oled_mode == "graphic_eq":
                self.set_oled_mode("domain_seal")
            else:
                self._dispatch_audio_reactive_state(False)
        return state

    def get_audio_reactive_status(self) -> Dict[str, Any]:
        """Returns live FFT levels, beat pulse, active capture endpoint, and diagnostics."""
        return audio_reactive.get_status()

    def set_oled_mode(self, mode: str):
        if mode not in self.VALID_OLED_MODES:
            return
        with self.lock:
            self.oled_mode = mode
            self._oled.oled_mode = mode
            self._oled._temp_anim_until = 0.0
            self._oled._temp_anim_preset = ""
            if mode == "action_anim":
                self._oled._oled_anim_start = time.perf_counter()
                self._oled._oled_cutin_active = True
            keep_wasapi = (mode == "graphic_eq") or self.audio_reactive_enabled

        if mode == "graphic_eq":
            self._dispatch_audio_reactive_state(True)
        if not keep_wasapi:
            self._dispatch_audio_reactive_state(False)

        try:
            self._oled.push_current_oled_once()
        except Exception:
            pass
        self.save_settings()

    def trigger_preset_action_anim(self, preset_id: str, duration: float = 4.5, persistent: bool = False):
        self._oled.trigger_preset_action_anim(
            preset_id,
            last_named_preset=self.last_named_preset,
            duration=duration,
            persistent=persistent,
        )
        if persistent:
            with self.lock:
                self.oled_mode = "action_anim"
            self.save_settings()

    def trigger_hakari_slot_roll(self, on_jackpot=None):
        self._oled.trigger_hakari_slot_roll(on_jackpot=on_jackpot)

    def set_custom_color(
        self,
        r: int,
        g: int,
        b: int,
        mode: str = "static",
        secondary: Optional[Tuple[int, int, int]] = None,
    ):
        with self.lock:
            self.power = True
            self.active_preset = "custom"
            self.mode = mode
            self.current_color = {"r": max(0, min(255, int(r))), "g": max(0, min(255, int(g))), "b": max(0, min(255, int(b)))}
            if secondary is not None:
                self.secondary_color = {
                    "r": max(0, min(255, int(secondary[0]))),
                    "g": max(0, min(255, int(secondary[1]))),
                    "b": max(0, min(255, int(secondary[2]))),
                }
        if mode == "audio_reactive":
            self._dispatch_audio_reactive_state(True)
        elif not self.audio_reactive_enabled and self.oled_mode != "graphic_eq":
            self._dispatch_audio_reactive_state(False)
        self._effects.wake()
        self.save_settings()

    def set_close_to_tray(self, enabled: bool):
        with self.lock:
            self.close_to_tray = bool(enabled)
        self.config_manager.update({"ui": {"close_to_tray": bool(enabled)}})
        self.save_settings()

    def set_window_geometry(self, geometry: str):
        if isinstance(geometry, str) and geometry.strip():
            with self.lock:
                self.window_geometry = geometry
            self.config_manager.update({"ui": {"window_geometry": geometry}})
            self.save_settings()

    def stop_steelseries(self):
        if self.steelseries_connected and self.steelseries_address and not self.ss_circuit_open:
            try:
                with self.steelseries_adapter._http_lock:
                    self.http_session.post(
                        f"http://{self.steelseries_address}/stop_game",
                        json={"game": self.ss_game},
                        timeout=(0.4, 0.8),
                    )
            except Exception:
                pass
            self._ss_bound = False
            self._ss_mouse_bound = False
            self._ss_oled_bound = False

    def set_power(self, enabled: bool):
        with self.lock:
            self.power = bool(enabled)
        if not self.power:
            self._effects.push_uniform(0, 0, 0, extra_scale=0.0)
            self.stop_steelseries()
        else:
            try:
                self._oled.push_current_oled_once()
            except Exception:
                pass
        self._effects.wake()
        self.save_settings()

    def set_brightness(self, val: int):
        with self.lock:
            self.brightness = max(0, min(100, int(val)))
        self._effects.wake()
        self.save_settings()

    def set_speed(self, val: int):
        with self.lock:
            self.speed = max(1, min(100, int(val)))
        self._effects.wake()
        self.save_settings()

    def set_target_device(self, target: str):
        with self.lock:
            self.target_device = (target or "all").lower()
        self._effects.wake()
        self.save_settings()

    def toggle_audio(self) -> bool:
        self.audio_enabled = not self.audio_enabled
        audio_engine.enabled = self.audio_enabled
        if self.audio_enabled:
            audio_engine.play("jjk_divergent_fist")
        else:
            audio_engine.stop_all()
        self.save_settings()
        return self.audio_enabled

    def set_audio_volume(self, val: int):
        with self.lock:
            self.audio_volume = max(0, min(100, int(val)))
            audio_engine.set_volume(self.audio_volume)
        self.save_settings()

    def test_flash_target(self, target: str, r: int = 168, g: int = 85, b: int = 247) -> str:
        with self.lock:
            self._effects.push_uniform(r, g, b, extra_scale=1.0, override_target=(target or "all").lower())
        return f"Flashed {target.upper()} ({r}, {g}, {b})"

    def record_keystroke(self) -> Tuple[float, float, bool]:
        now = time.perf_counter()
        with self.lock:
            self.typing_history.append(now)
            self.typing_history = [t for t in self.typing_history if (now - t) <= 5.0]
            count = len(self.typing_history)
            if count > 1:
                window_sec = max(0.5, now - self.typing_history[0])
                self.apm = round((count / window_sec) * 60.0, 1)
                self.wpm = round(self.apm / 5.0, 1)
            else:
                self.apm = 12.0
                self.wpm = 2.4
            self.current_apm = self.apm
            self.current_wpm = self.wpm
            self.in_the_zone = (self.wpm >= 90.0)

        if self.in_the_zone:
            self.test_flash_target("steelseries", 255, 0, 43)
        return (self.wpm, self.apm, self.in_the_zone)

    def get_telemetry_stats(self, min_interval: float = 1.0) -> Dict[str, Any]:
        try:
            return self._telemetry_monitor.get_stats_nonblocking(min_interval=min_interval)
        except Exception:
            return {
                "primary_temp": 45.0,
                "cpu": {"load": 0.0, "temp": None},
                "gpu": {"temp_core": None, "load_core": 0.0},
                "ram": {"percent": 0.0},
            }

    def purge_memory_leaks(self, threshold_mb: int = 400) -> List[Dict[str, Any]]:
        purged = []
        try:
            import psutil
            for proc in psutil.process_iter(["pid", "name", "memory_info"]):
                try:
                    pname = (proc.info["name"] or "").lower()
                    if "steelseriescapturesvc" in pname:
                        rss_mb = proc.info["memory_info"].rss / (1024 * 1024)
                        if rss_mb >= threshold_mb:
                            proc.kill()
                            purged.append({"pid": proc.info["pid"], "name": proc.info["name"], "rss_mb": round(rss_mb, 1)})
                except Exception:
                    continue
        except Exception:
            pass
        return purged

    def _start_memory_leak_sentinel(self):
        def _sentinel():
            while not self._stop_effects:
                time.sleep(900)
                if self._stop_effects:
                    break
                self.purge_memory_leaks(threshold_mb=450)

        threading.Thread(target=_sentinel, daemon=True, name="JJKMemoryLeakSentinel").start()

    def shutdown(self):
        """Stops background threads and sockets cleanly WITHOUT turning off LEDs."""
        self._stop_effects = True
        self._effects.stop()
        self._oled.stop()
        audio_engine.stop_all()
        try:
            if getattr(audio_reactive, "running", False):
                audio_reactive.stop()
        except Exception:
            pass
        try:
            self._telemetry_monitor.close()
        except Exception:
            pass
        try:
            if self.mock_adapter is not None:
                self.mock_adapter.shutdown()
            self.openrgb_adapter.shutdown()
            self.steelseries_adapter.shutdown()
        except Exception:
            pass
        self.save_settings(immediate=True)

import copy
import json
import os
import threading
from typing import Any, Dict, List, Optional

from app.backend.color_math import CHANNEL_ORDERS
from app.backend.paths import get_user_data_dir

ALLOWED_ZONES = ("zone_a", "zone_b", "peripheral", "excluded")
ALLOWED_OLED_PREFS = ("auto", "on", "off")
ALLOWED_SENSOR_SOURCES = ("auto", "gpu_core", "gpu_hotspot", "cpu_package")
ALLOWED_DEVICE_MODES = ("static", "breathing", "rainbow", "thermal_reactive", "off")

DEFAULT_CONFIG: Dict[str, Any] = {
    "backends": {
        "openrgb": {
            "enabled": True,
            "host": "127.0.0.1",
            "port": 6742,
            "auto_launch": True,
            "exe_path": "",
            "default_mode": "auto",
            "reconnect_interval_sec": 5.0,
        },
        "steelseries": {
            "enabled": True,
            "core_props_path": "",
            "address": "",
            "keyboard_enabled": True,
            "mouse_enabled": True,
            "oled_enabled": "auto",
            "heartbeat_interval_sec": 15.0,
        },
    },
    "telemetry": {
        "enabled": True,
        "lhm_dll_path": "",
        "poll_interval_ms": 500,
        "sensor_source": "auto",
        "thermal_low": 40.0,
        "thermal_mid": 65.0,
        "thermal_high": 80.0,
        "hardware_labels": {
            "cpu_name": "",
            "gpu_name": "",
            "motherboard_name": "",
            "cooler_name": "",
        },
    },
    "audio_reactive": {
        "device_id": "default",
        "sensitivity": 1.0,
        "decay": 0.86,
    },
    "device_overrides": {},
    "ui": {
        "close_to_tray": True,
        "window_geometry": None,
        "accent_sync": True,
    },
}


def deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    if not isinstance(patch, dict):
        return out
    for key, val in patch.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], val)
        else:
            out[key] = copy.deepcopy(val)
    return out


def clamp_rgb_dict(color: Any, fallback: Optional[Dict[str, int]] = None) -> Dict[str, int]:
    fb = fallback or {"r": 123, "g": 44, "b": 191}
    if not isinstance(color, dict):
        return dict(fb)
    out: Dict[str, int] = {}
    for ch in ("r", "g", "b"):
        try:
            out[ch] = max(0, min(255, int(color.get(ch, fb[ch]))))
        except (TypeError, ValueError):
            out[ch] = fb[ch]
    return out


def normalize_device_override(
    raw: Optional[Dict[str, Any]],
    default_zone: str = "zone_a",
) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    dz = default_zone if default_zone in ALLOWED_ZONES else "zone_a"
    zone = str(raw.get("zone") or dz).strip().lower()
    if zone not in ALLOWED_ZONES:
        zone = dz

    enabled = bool(raw.get("enabled", zone != "excluded"))
    if zone == "excluded":
        enabled = False

    order = str(raw.get("channel_order") or "RGB").strip().upper()
    if order not in CHANNEL_ORDERS:
        order = "RGB"

    mode = str(raw.get("mode") or "static").strip().lower()
    if mode not in ALLOWED_DEVICE_MODES:
        mode = "static"

    try:
        brightness = max(0, min(100, int(raw.get("brightness", 100))))
    except (TypeError, ValueError):
        brightness = 100

    try:
        brightness_scale = max(0, min(100, int(raw.get("brightness_scale", 100))))
    except (TypeError, ValueError):
        brightness_scale = 100

    try:
        speed = max(1, min(100, int(raw.get("speed", 50))))
    except (TypeError, ValueError):
        speed = 50

    return {
        "enabled": enabled,
        "alias": str(raw.get("alias") or "").strip(),
        "zone": zone,
        "follow_preset": bool(raw.get("follow_preset", True)),
        "mode": mode,
        "color": clamp_rgb_dict(raw.get("color"), {"r": 168, "g": 85, "b": 247}),
        "secondary_color": clamp_rgb_dict(raw.get("secondary_color"), {"r": 0, "g": 240, "b": 255}),
        "brightness": brightness,
        "brightness_scale": brightness_scale,
        "speed": speed,
        "channel_order": order,
        "openrgb_mode": str(raw.get("openrgb_mode") or "auto").strip() or "auto",
    }


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in ("1", "true", "yes", "on", "y"):
        return True
    if s in ("0", "false", "no", "off", "n"):
        return False
    raise ValueError(f"Invalid boolean: {val!r}")


def _set_nested(target: Dict[str, Any], path: List[str], value: Any) -> None:
    cur = target
    for p in path[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[path[-1]] = value


def _validate_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = deep_merge(DEFAULT_CONFIG, cfg)

    orgb = out["backends"]["openrgb"]
    orgb["enabled"] = bool(orgb.get("enabled", True))
    orgb["host"] = str(orgb.get("host") or "127.0.0.1").strip() or "127.0.0.1"
    try:
        orgb["port"] = max(1, min(65535, int(orgb.get("port", 6742))))
    except (TypeError, ValueError):
        orgb["port"] = 6742
    orgb["auto_launch"] = bool(orgb.get("auto_launch", True))
    orgb["exe_path"] = str(orgb.get("exe_path") or "").strip()
    orgb["default_mode"] = str(orgb.get("default_mode") or "auto").strip() or "auto"
    try:
        orgb["reconnect_interval_sec"] = max(0.5, float(orgb.get("reconnect_interval_sec", 5.0)))
    except (TypeError, ValueError):
        orgb["reconnect_interval_sec"] = 5.0

    ss = out["backends"]["steelseries"]
    ss["enabled"] = bool(ss.get("enabled", True))
    ss["core_props_path"] = str(ss.get("core_props_path") or "").strip()
    ss["address"] = str(ss.get("address") or "").strip()
    ss["keyboard_enabled"] = bool(ss.get("keyboard_enabled", True))
    ss["mouse_enabled"] = bool(ss.get("mouse_enabled", True))
    oled_pref = str(ss.get("oled_enabled") or "auto").strip().lower()
    ss["oled_enabled"] = oled_pref if oled_pref in ALLOWED_OLED_PREFS else "auto"
    try:
        ss["heartbeat_interval_sec"] = max(2.0, float(ss.get("heartbeat_interval_sec", 15.0)))
    except (TypeError, ValueError):
        ss["heartbeat_interval_sec"] = 15.0

    tel = out["telemetry"]
    tel["enabled"] = bool(tel.get("enabled", True))
    tel["lhm_dll_path"] = str(tel.get("lhm_dll_path") or "").strip()
    try:
        tel["poll_interval_ms"] = max(100, min(10000, int(tel.get("poll_interval_ms", 500))))
    except (TypeError, ValueError):
        tel["poll_interval_ms"] = 500
    src = str(tel.get("sensor_source") or "auto").strip().lower()
    tel["sensor_source"] = src if src in ALLOWED_SENSOR_SOURCES else "auto"
    try:
        low = max(10.0, min(85.0, float(tel.get("thermal_low", 40.0))))
        mid = max(low + 2.0, min(95.0, float(tel.get("thermal_mid", 65.0))))
        high = max(mid + 1.0, min(115.0, float(tel.get("thermal_high", 80.0))))
        tel["thermal_low"] = low
        tel["thermal_mid"] = mid
        tel["thermal_high"] = high
    except (TypeError, ValueError):
        tel["thermal_low"], tel["thermal_mid"], tel["thermal_high"] = 40.0, 65.0, 80.0

    labels = tel.get("hardware_labels") or {}
    tel["hardware_labels"] = {
        "cpu_name": str(labels.get("cpu_name") or "").strip(),
        "gpu_name": str(labels.get("gpu_name") or "").strip(),
        "motherboard_name": str(labels.get("motherboard_name") or "").strip(),
        "cooler_name": str(labels.get("cooler_name") or "").strip(),
    }

    ar = out["audio_reactive"]
    ar["device_id"] = str(ar.get("device_id") or "default").strip() or "default"
    try:
        ar["sensitivity"] = max(0.2, min(4.0, float(ar.get("sensitivity", 1.0))))
    except (TypeError, ValueError):
        ar["sensitivity"] = 1.0
    try:
        ar["decay"] = max(0.5, min(0.96, float(ar.get("decay", 0.86))))
    except (TypeError, ValueError):
        ar["decay"] = 0.86

    cleaned_ov = {}
    if isinstance(out.get("device_overrides"), dict):
        for dev_id, ov in out["device_overrides"].items():
            if isinstance(dev_id, str) and dev_id.strip():
                cleaned_ov[dev_id.strip()] = normalize_device_override(ov)
    out["device_overrides"] = cleaned_ov

    ui = out["ui"]
    ui["close_to_tray"] = bool(ui.get("close_to_tray", True))
    geom = ui.get("window_geometry")
    ui["window_geometry"] = str(geom).strip() if isinstance(geom, str) and geom.strip() else None
    ui["accent_sync"] = bool(ui.get("accent_sync", True))

    return out


def atomic_write_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def sanitize_config_for_sharing(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = _validate_config(cfg)
    out["backends"]["openrgb"]["exe_path"] = ""
    out["backends"]["steelseries"]["core_props_path"] = ""
    out["backends"]["steelseries"]["address"] = ""
    out["telemetry"]["lhm_dll_path"] = ""
    out["telemetry"]["hardware_labels"] = {
        "cpu_name": "",
        "gpu_name": "",
        "motherboard_name": "",
        "cooler_name": "",
    }
    out["audio_reactive"]["device_id"] = "default"
    out["device_overrides"] = {}
    out["ui"]["window_geometry"] = None
    return out


class ConfigManager:
    """Layered config: DEFAULT_CONFIG <- config.json <- CURSEDCHROMA_* env <- CLI overrides."""

    def __init__(
        self,
        data_dir: Optional[str] = None,
        config_path: Optional[str] = None,
        cli_overrides: Optional[Dict[str, Any]] = None,
        mock_mode: Optional[bool] = None,
    ):
        self._lock = threading.RLock()
        self.data_dir = get_user_data_dir(data_dir)
        self.config_path = (
            os.path.abspath(os.path.expanduser(config_path))
            if config_path
            else os.path.join(self.data_dir, "config.json")
        )
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        self._cli_overrides: Dict[str, Any] = copy.deepcopy(cli_overrides or {})
        self._cli_mock: Optional[bool] = mock_mode
        self._file_config: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.reload()

    def _read_env_overrides(self) -> Dict[str, Any]:
        env_patch: Dict[str, Any] = {}
        mapping = [
            ("CURSEDCHROMA_OPENRGB_ENABLED", ["backends", "openrgb", "enabled"], _parse_bool),
            ("CURSEDCHROMA_OPENRGB_HOST", ["backends", "openrgb", "host"], str),
            ("CURSEDCHROMA_OPENRGB_PORT", ["backends", "openrgb", "port"], int),
            ("CURSEDCHROMA_OPENRGB_EXE", ["backends", "openrgb", "exe_path"], str),
            ("CURSEDCHROMA_OPENRGB_AUTO_LAUNCH", ["backends", "openrgb", "auto_launch"], _parse_bool),
            ("CURSEDCHROMA_STEELSERIES_ENABLED", ["backends", "steelseries", "enabled"], _parse_bool),
            ("CURSEDCHROMA_STEELSERIES_PROPS", ["backends", "steelseries", "core_props_path"], str),
            ("CURSEDCHROMA_STEELSERIES_ADDRESS", ["backends", "steelseries", "address"], str),
            ("CURSEDCHROMA_STEELSERIES_OLED", ["backends", "steelseries", "oled_enabled"], str),
            ("CURSEDCHROMA_LHM_DLL", ["telemetry", "lhm_dll_path"], str),
            ("CURSEDCHROMA_TELEMETRY_ENABLED", ["telemetry", "enabled"], _parse_bool),
            ("CURSEDCHROMA_SENSOR_SOURCE", ["telemetry", "sensor_source"], str),
            ("CURSEDCHROMA_AUDIO_DEVICE", ["audio_reactive", "device_id"], str),
            ("CURSEDCHROMA_CLOSE_TO_TRAY", ["ui", "close_to_tray"], _parse_bool),
        ]
        for env_key, path, caster in mapping:
            raw = os.environ.get(env_key)
            if raw is None or not raw.strip():
                continue
            try:
                _set_nested(env_patch, path, caster(raw.strip()))
            except (ValueError, TypeError):
                continue
        return env_patch

    def is_mock(self) -> bool:
        with self._lock:
            if self._cli_mock is not None:
                return bool(self._cli_mock)
            raw = os.environ.get("CURSEDCHROMA_MOCK", "").strip()
            if raw:
                try:
                    return _parse_bool(raw)
                except ValueError:
                    return False
            return False

    def reload(self) -> Dict[str, Any]:
        with self._lock:
            loaded: Dict[str, Any] = {}
            if os.path.isfile(self.config_path):
                try:
                    with open(self.config_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        loaded = data
                except Exception as exc:
                    print(f"[Config] Warning reading {self.config_path}: {exc}")
            self._file_config = _validate_config(loaded)
            return self.get()

    def get(self) -> Dict[str, Any]:
        with self._lock:
            merged = deep_merge(self._file_config, self._read_env_overrides())
            merged = deep_merge(merged, self._cli_overrides)
            return _validate_config(merged)

    def update(self, patch: Dict[str, Any], save: bool = True) -> Dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("Config update must be a JSON object.")
        with self._lock:
            self._file_config = _validate_config(deep_merge(self._file_config, patch))
            if save:
                atomic_write_json(self.config_path, self._file_config)
            return self.get()

    def save_now(self) -> None:
        with self._lock:
            atomic_write_json(self.config_path, self._file_config)

    def reset_defaults(self) -> Dict[str, Any]:
        with self._lock:
            self._file_config = copy.deepcopy(DEFAULT_CONFIG)
            atomic_write_json(self.config_path, self._file_config)
            return self.get()

    def export_bundle(
        self,
        sanitize: bool = True,
        state: Optional[Dict[str, Any]] = None,
        custom_techniques: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        cfg = self.get()
        cfg_out = sanitize_config_for_sharing(cfg) if sanitize else cfg
        bundle: Dict[str, Any] = {
            "cursedchroma_bundle": 2,
            "sanitized": bool(sanitize),
            "config": cfg_out,
        }
        if isinstance(state, dict):
            st = copy.deepcopy(state)
            if sanitize:
                st.pop("window_geometry", None)
            bundle["state"] = st
        if isinstance(custom_techniques, dict):
            bundle["custom_techniques"] = copy.deepcopy(custom_techniques)
        return bundle

    def import_bundle(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Imported bundle must be a JSON object.")
        cfg_patch = data.get("config") if isinstance(data.get("config"), dict) else data
        updated_cfg = self.update(cfg_patch, save=True)
        return {
            "config": updated_cfg,
            "state": data.get("state") if isinstance(data.get("state"), dict) else None,
            "custom_techniques": (
                data.get("custom_techniques") if isinstance(data.get("custom_techniques"), dict) else None
            ),
        }

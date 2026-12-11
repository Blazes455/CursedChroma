import re
import socket
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from app.backend.hardware.base import HardwareAdapter, HardwareDevice
from app.backend.paths import find_openrgb_exe

try:
    from openrgb import OpenRGBClient
    from openrgb.utils import RGBColor
    OPENRGB_AVAILABLE = True
except ImportError:
    OpenRGBClient = None
    RGBColor = None
    OPENRGB_AVAILABLE = False


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "device").lower()).strip("_")
    return slug or "device"


def _infer_vendor(name: str, dev_obj: Any) -> str:
    try:
        md = getattr(dev_obj, "metadata", None)
        if md and getattr(md, "vendor", None):
            v = str(md.vendor).strip()
            if v:
                return v
    except Exception:
        pass
    low = (name or "").lower()
    for token, label in (
        ("asus", "ASUS"),
        ("rog", "ASUS"),
        ("prime", "ASUS"),
        ("aura", "ASUS"),
        ("corsair", "Corsair"),
        ("commander", "Corsair"),
        ("msi", "MSI"),
        ("mystic", "MSI"),
        ("gigabyte", "Gigabyte"),
        ("aorus", "Gigabyte"),
        ("asrock", "ASRock"),
        ("g.skill", "G.Skill"),
        ("trident", "G.Skill"),
        ("kingston", "Kingston"),
        ("hyperx", "HyperX"),
        ("crucial", "Crucial"),
        ("razer", "Razer"),
        ("logitech", "Logitech"),
        ("nzxt", "NZXT"),
        ("lian li", "Lian Li"),
        ("cooler master", "Cooler Master"),
        ("sapphire", "Sapphire"),
        ("evga", "EVGA"),
        ("amd", "AMD"),
        ("nvidia", "NVIDIA"),
    ):
        if token in low:
            return label
    return "OpenRGB"


def _infer_default_zone_and_icon(dev_type: str, vendor: str) -> Tuple[str, str]:
    low = f"{dev_type} {vendor}".lower()
    if any(k in low for k in ("motherboard", "asus", "msi", "gigabyte", "asrock", "gpu", "dram", "ram", "memory")):
        icon = "⚡" if "motherboard" in low else ("🎮" if "gpu" in low else "💎")
        return "zone_a", icon
    if any(k in low for k in ("keyboard", "mouse", "headset", "mousemat")):
        return "peripheral", "⌨️" if "keyboard" in low else "🖱️"
    return "zone_b", "❄️"


class OpenRGBAdapter(HardwareAdapter):
    name = "openrgb"

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        self._lock = threading.RLock()
        self._cfg: Dict[str, Any] = dict(cfg or {})
        self._client: Any = None
        self._connected: bool = False
        self._devices: List[HardwareDevice] = []
        self._dev_map: Dict[str, Any] = {}
        self._applied_modes: Dict[str, str] = {}
        self._fail_count: int = 0
        self._next_reconnect: float = 0.0

    def update_config(self, cfg: Dict[str, Any]) -> None:
        with self._lock:
            old_hp = (self._cfg.get("host"), self._cfg.get("port"), self._cfg.get("enabled", True))
            self._cfg = dict(cfg or {})
            new_hp = (self._cfg.get("host"), self._cfg.get("port"), self._cfg.get("enabled", True))
            if old_hp != new_hp:
                self._disconnect_locked()

    def _disconnect_locked(self) -> None:
        if self._client is not None:
            try:
                self._client.disconnect()
            except Exception:
                pass
        self._client = None
        self._connected = False
        self._devices = []
        self._dev_map = {}
        self._applied_modes = {}

    @staticmethod
    def _is_port_open(host: str, port: int, timeout: float = 0.2) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except Exception:
            return False

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected and self._client is not None

    def connect(self) -> bool:
        with self._lock:
            if not self._cfg.get("enabled", True) or not OPENRGB_AVAILABLE:
                self._disconnect_locked()
                return False

            host = str(self._cfg.get("host") or "127.0.0.1")
            port = int(self._cfg.get("port") or 6742)

            if self._is_port_open(host, port) and self._try_connect_locked(host, port):
                return True

            if self._cfg.get("auto_launch", True):
                exe = find_openrgb_exe(str(self._cfg.get("exe_path") or ""))
                if exe:
                    try:
                        subprocess.Popen(
                            [exe, "--server", "--startminimized"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        for _ in range(10):
                            time.sleep(0.6)
                            if not self._is_port_open(host, port):
                                continue
                            if self._try_connect_locked(host, port):
                                if len(self._devices) < 2:
                                    time.sleep(0.8)
                                    self._try_connect_locked(host, port)
                                return True
                    except Exception:
                        pass

            self._connected = False
            return False

    def _try_connect_locked(self, host: str, port: int) -> bool:
        try:
            client = OpenRGBClient(address=host, port=port, name="CursedChroma")
            self._client = client
            self._connected = True
            self._fail_count = 0
            self._refresh_devices_locked()
            return True
        except Exception:
            self._client = None
            self._connected = False
            return False

    def _refresh_devices_locked(self) -> None:
        if not self._client:
            self._devices = []
            self._dev_map = {}
            return

        slug_counts: Dict[str, int] = {}
        devices: List[HardwareDevice] = []
        dev_map: Dict[str, Any] = {}

        for raw_dev in self._client.devices:
            dev_name = str(getattr(raw_dev, "name", "OpenRGB Device") or "OpenRGB Device")
            slug = _slugify(dev_name)
            idx = slug_counts.get(slug, 0)
            slug_counts[slug] = idx + 1
            dev_id = f"openrgb_{slug}_{idx}"

            dtype_obj = getattr(raw_dev, "type", "Unknown")
            dtype_str = str(getattr(dtype_obj, "name", dtype_obj) or "Unknown")
            vendor = _infer_vendor(dev_name, raw_dev)
            def_zone, icon = _infer_default_zone_and_icon(dtype_str, vendor)

            zones = []
            led_count = 0
            try:
                for z in getattr(raw_dev, "zones", []) or []:
                    zones.append(str(getattr(z, "name", "Zone")))
                    led_count += len(getattr(z, "leds", []) or [])
            except Exception:
                pass
            if led_count == 0:
                try:
                    led_count = len(getattr(raw_dev, "leds", []) or [])
                except Exception:
                    led_count = 0

            modes = []
            try:
                for m in getattr(raw_dev, "modes", []) or []:
                    mname = str(getattr(m, "name", m) or "").strip()
                    if mname:
                        modes.append(mname)
            except Exception:
                pass
            if not modes:
                modes = ["Direct", "Static"]

            devices.append(
                HardwareDevice(
                    id=dev_id,
                    name=dev_name,
                    vendor=vendor,
                    category=dtype_str,
                    device_type=dtype_str,
                    backend="openrgb",
                    led_count=led_count,
                    zones=zones or ["Default Zone"],
                    available_modes=modes,
                    default_zone=def_zone,
                    icon=icon,
                    connected=True,
                )
            )
            dev_map[dev_id] = raw_dev

        # Ensure multi-device rigs split nicely between Zone A and Zone B if all fell into Zone A/B alone
        zone_ab = [d for d in devices if d.default_zone in ("zone_a", "zone_b")]
        if len(zone_ab) >= 2 and len({d.default_zone for d in zone_ab}) == 1:
            for i, d in enumerate(zone_ab):
                d.default_zone = "zone_a" if i % 2 == 0 else "zone_b"

        self._devices = devices
        self._dev_map = dev_map

    def rescan(self) -> List[HardwareDevice]:
        with self._lock:
            if not self._cfg.get("enabled", True):
                return []
            if not self.is_connected():
                self.connect()
                return list(self._devices)
            try:
                self._client.update()
                self._refresh_devices_locked()
            except Exception:
                self._disconnect_locked()
            return list(self._devices)

    def get_devices(self) -> List[HardwareDevice]:
        with self._lock:
            return list(self._devices)

    def _ensure_mode_locked(self, device_id: str, raw_dev: Any, openrgb_mode: str) -> None:
        effective = (openrgb_mode or "auto").strip()
        if effective.lower() == "auto":
            effective = str(self._cfg.get("default_mode") or "auto").strip()
        if self._applied_modes.get(device_id) == effective:
            return
        candidates = ["Direct", "Static", "Custom"] if effective.lower() == "auto" else [effective]
        for cand in candidates:
            try:
                raw_dev.set_mode(cand)
                self._applied_modes[device_id] = effective
                return
            except Exception:
                continue
        self._applied_modes[device_id] = effective

    def apply_device_color(
        self,
        device_id: str,
        rgb: Tuple[int, int, int],
        openrgb_mode: str = "auto",
    ) -> bool:
        with self._lock:
            if not self._cfg.get("enabled", True) or not OPENRGB_AVAILABLE:
                return False

            if not self.is_connected():
                now = time.perf_counter()
                if now >= self._next_reconnect:
                    base_int = float(self._cfg.get("reconnect_interval_sec") or 5.0)
                    backoff = min(30.0, max(2.0, base_int) * (2 ** min(3, self._fail_count)))
                    self._next_reconnect = now + backoff
                    host = str(self._cfg.get("host") or "127.0.0.1")
                    port = int(self._cfg.get("port") or 6742)
                    if self._is_port_open(host, port):
                        self._try_connect_locked(host, port)
                if not self.is_connected():
                    return False

            raw_dev = self._dev_map.get(device_id)
            if raw_dev is None:
                return False

            try:
                self._ensure_mode_locked(device_id, raw_dev, openrgb_mode)
                raw_dev.set_color(RGBColor(rgb[0], rgb[1], rgb[2]), fast=True)
                self._fail_count = 0
                return True
            except Exception:
                self._fail_count += 1
                if self._fail_count >= 3:
                    self._disconnect_locked()
                return False

    def shutdown(self) -> None:
        with self._lock:
            # Close socket cleanly without altering physical LED state.
            self._disconnect_locked()

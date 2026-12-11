import threading
from typing import Any, Dict, List, Optional, Tuple

from app.backend.hardware.base import HardwareAdapter, HardwareDevice
from app.backend.per_key_matrix import MATRIX_SIZE


class MockHardwareAdapter(HardwareAdapter):
    """Simulated multi-vendor RGB & Apex OLED hardware adapter for --mock and automated testing."""

    name = "mock"

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        self._lock = threading.RLock()
        self._cfg: Dict[str, Any] = dict(cfg or {})
        self._connected: bool = False
        self.oled_hardware_active: bool = False
        self._devices: List[HardwareDevice] = self._build_devices()

        self.last_colors: Dict[str, Tuple[int, int, int]] = {}
        self.last_modes: Dict[str, str] = {}
        self.last_bitmap: Optional[List[List[int]]] = None
        self.last_oled_bitmap: Optional[List[int]] = None
        self.apply_counts: Dict[str, int] = {}
        self.shutdown_called: bool = False

    def _build_devices(self) -> List[HardwareDevice]:
        return [
            HardwareDevice(
                id="openrgb_asus_aura_motherboard_0",
                name="ASUS Aura Motherboard",
                vendor="ASUS",
                category="Motherboard",
                device_type="Motherboard",
                backend="openrgb",
                led_count=128,
                zones=["Onboard", "ARGB Header 1", "ARGB Header 2"],
                available_modes=["Direct", "Static", "Breathing"],
                default_zone="zone_a",
                icon="⚡",
                connected=True,
            ),
            HardwareDevice(
                id="openrgb_corsair_commander_core_0",
                name="Corsair Commander Core XT",
                vendor="Corsair",
                category="Cooler",
                device_type="Cooler",
                backend="openrgb",
                led_count=125,
                zones=["Pump Head", "Fan 1", "Fan 2", "Fan 3", "Fan 4", "Fan 5", "Fan 6"],
                available_modes=["Direct", "Static", "Breathing"],
                default_zone="zone_b",
                icon="❄️",
                connected=True,
            ),
            HardwareDevice(
                id="openrgb_gskill_trident_z_0",
                name="G.Skill Trident Z RGB",
                vendor="G.Skill",
                category="DRAM",
                device_type="DRAM",
                backend="openrgb",
                led_count=16,
                zones=["DIMM A2", "DIMM B2"],
                available_modes=["Direct", "Static", "Rainbow"],
                default_zone="zone_a",
                icon="💎",
                connected=True,
            ),
            HardwareDevice(
                id="steelseries_keyboard",
                name="SteelSeries Apex Pro TKL",
                vendor="SteelSeries",
                category="Keyboard (22x6 + OLED)",
                device_type="Keyboard",
                backend="steelseries",
                led_count=MATRIX_SIZE,
                zones=["Per-Key 22x6 Matrix", "128x40 OLED"],
                available_modes=["GameSense Bitmap"],
                default_zone="peripheral",
                icon="⌨️",
                connected=True,
            ),
            HardwareDevice(
                id="steelseries_mouse",
                name="SteelSeries Aerox 3 Wireless",
                vendor="SteelSeries",
                category="Mouse RGB",
                device_type="Mouse",
                backend="steelseries",
                led_count=3,
                zones=["All Mouse Zones"],
                available_modes=["GameSense"],
                default_zone="peripheral",
                icon="🖱️",
                connected=True,
            ),
        ]

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def connect(self) -> bool:
        with self._lock:
            self._connected = True
            self.oled_hardware_active = True
            return True

    def rescan(self) -> List[HardwareDevice]:
        with self._lock:
            self._connected = True
            self.oled_hardware_active = True
            return list(self._devices)

    def get_devices(self) -> List[HardwareDevice]:
        with self._lock:
            if not self._connected:
                return []
            return list(self._devices)

    def apply_device_color(
        self,
        device_id: str,
        rgb: Tuple[int, int, int],
        openrgb_mode: str = "auto",
    ) -> bool:
        with self._lock:
            if not self._connected or not any(d.id == device_id for d in self._devices):
                return False
            self.last_colors[device_id] = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
            self.last_modes[device_id] = openrgb_mode or "auto"
            self.apply_counts[device_id] = self.apply_counts.get(device_id, 0) + 1
            return True

    def dispatch_keyboard_bitmap(
        self,
        rgb: Tuple[int, int, int],
        bitmap: List[List[int]],
    ) -> bool:
        with self._lock:
            if not self._connected:
                return False
            self.last_colors["steelseries_keyboard"] = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
            self.last_bitmap = [list(c) for c in bitmap]
            self.apply_counts["steelseries_keyboard"] = self.apply_counts.get("steelseries_keyboard", 0) + 1
            return True

    def stream_oled_bitmap(self, packed_640: List[int], force: bool = False) -> bool:
        with self._lock:
            if not self._connected:
                return False
            self.last_oled_bitmap = list(packed_640[:640])
            self.oled_hardware_active = True
            return True

    def shutdown(self) -> None:
        with self._lock:
            # Never clear last_colors on exit so physical/mock LEDs stay lit.
            self.shutdown_called = True
            self._connected = False
            self.oled_hardware_active = False

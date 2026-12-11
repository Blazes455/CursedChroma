from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple


@dataclass
class HardwareDevice:
    id: str
    name: str
    vendor: str
    category: str
    device_type: str
    backend: str
    led_count: int = 0
    zones: List[str] = field(default_factory=list)
    available_modes: List[str] = field(default_factory=lambda: ["auto"])
    default_zone: str = "zone_a"
    icon: str = "💡"
    connected: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class HardwareAdapter(ABC):
    name: str = "base"

    @abstractmethod
    def is_connected(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def connect(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def rescan(self) -> List[HardwareDevice]:
        raise NotImplementedError

    @abstractmethod
    def get_devices(self) -> List[HardwareDevice]:
        raise NotImplementedError

    @abstractmethod
    def apply_device_color(
        self,
        device_id: str,
        rgb: Tuple[int, int, int],
        openrgb_mode: str = "auto",
    ) -> bool:
        raise NotImplementedError

    @abstractmethod
    def shutdown(self) -> None:
        """Stop connections/threads cleanly WITHOUT turning off LEDs."""
        raise NotImplementedError

    def update_config(self, cfg: Dict[str, Any]) -> None:
        return None

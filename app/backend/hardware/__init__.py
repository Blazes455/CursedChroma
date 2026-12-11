"""CursedChroma hardware backend adapters."""

from app.backend.hardware.base import HardwareAdapter, HardwareDevice
from app.backend.hardware.mock_adapter import MockHardwareAdapter
from app.backend.hardware.openrgb_adapter import OpenRGBAdapter
from app.backend.hardware.steelseries_adapter import SteelSeriesAdapter

__all__ = [
    "HardwareAdapter",
    "HardwareDevice",
    "OpenRGBAdapter",
    "SteelSeriesAdapter",
    "MockHardwareAdapter",
]

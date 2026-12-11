import os
import shutil
import sys
from typing import Optional


def get_base_dir() -> str:
    """Return application root across source and frozen (PyInstaller) runs."""
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            return sys._MEIPASS
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def get_writable_root_dir() -> str:
    """Return writable directory next to the executable (frozen) or project root (source)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return get_base_dir()


def get_app_dir() -> str:
    return os.path.join(get_base_dir(), "app")


def get_assets_dir() -> str:
    return os.path.join(get_app_dir(), "assets")


def get_sounds_dir() -> str:
    return os.path.join(get_assets_dir(), "sounds")


def get_chars_dir() -> str:
    return os.path.join(get_assets_dir(), "jjk_chars")


def get_tools_dir() -> str:
    """Return tools directory, checking next to exe first when frozen."""
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        external_tools = os.path.join(exe_dir, "tools")
        if os.path.exists(external_tools):
            return external_tools
    return os.path.join(get_base_dir(), "tools")


def get_legacy_data_dir() -> str:
    """Legacy CursedChroma settings folder for transparent first-run migration."""
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "LightingForDevices")
    return os.path.join(os.path.expanduser("~"), ".local", "share", "LightingForDevices")


def get_user_data_dir(override: Optional[str] = None) -> str:
    """Resolve user data directory: override -> CURSEDCHROMA_DATA_DIR -> portable ./data -> AppData/XDG."""
    explicit = (override or "").strip() or os.environ.get("CURSEDCHROMA_DATA_DIR", "").strip()
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        os.makedirs(path, exist_ok=True)
        return path

    root_dir = get_writable_root_dir()
    portable_flag = os.path.join(root_dir, "portable.flag")
    portable_data = os.path.join(root_dir, "data")
    if os.path.isfile(portable_flag) or os.path.isdir(portable_data):
        os.makedirs(portable_data, exist_ok=True)
        return portable_data

    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
        path = os.path.join(base, "CursedChroma")
    else:
        xdg = os.environ.get("XDG_DATA_HOME", os.path.join(os.path.expanduser("~"), ".local", "share"))
        path = os.path.join(xdg, "CursedChroma")
    os.makedirs(path, exist_ok=True)
    return path


def find_openrgb_exe(override_path: str = "") -> Optional[str]:
    """Discover OpenRGB executable from override, bundled tools, system installs, or PATH."""
    candidates = []
    if override_path and override_path.strip():
        expanded = os.path.abspath(os.path.expanduser(override_path.strip()))
        candidates.append(expanded)
        if os.path.isdir(expanded):
            candidates.extend([
                os.path.join(expanded, "OpenRGB.exe"),
                os.path.join(expanded, "openrgb"),
            ])

    tools_dir = get_tools_dir()
    candidates.extend([
        os.path.join(tools_dir, "OpenRGB", "OpenRGB Windows 64-bit", "OpenRGB.exe"),
        os.path.join(tools_dir, "OpenRGB", "OpenRGB.exe"),
        r"C:\Program Files\OpenRGB\OpenRGB.exe",
        r"C:\Program Files (x86)\OpenRGB\OpenRGB.exe",
    ])
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        candidates.append(os.path.join(local_app, "OpenRGB", "OpenRGB.exe"))

    for bin_name in ("openrgb", "OpenRGB", "OpenRGB.exe"):
        found = shutil.which(bin_name)
        if found:
            candidates.append(found)

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return None


def find_lhm_dll(override_path: str = "") -> Optional[str]:
    """Discover LibreHardwareMonitorLib.dll from override, bundled tools, or Program Files."""
    candidates = []
    if override_path and override_path.strip():
        expanded = os.path.abspath(os.path.expanduser(override_path.strip()))
        if os.path.isdir(expanded):
            candidates.append(os.path.join(expanded, "LibreHardwareMonitorLib.dll"))
        else:
            candidates.append(expanded)

    tools_dir = get_tools_dir()
    candidates.extend([
        os.path.join(tools_dir, "LibreHardwareMonitor", "LibreHardwareMonitorLib.dll"),
        r"C:\Program Files\LibreHardwareMonitor\LibreHardwareMonitorLib.dll",
    ])

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return None


def find_steelseries_core_props(override_path: str = "") -> Optional[str]:
    """Discover SteelSeries GameSense coreProps.json from override or standard GG/SSE3 folders."""
    candidates = []
    if override_path and override_path.strip():
        expanded = os.path.abspath(os.path.expanduser(override_path.strip()))
        if os.path.isdir(expanded):
            candidates.append(os.path.join(expanded, "coreProps.json"))
        else:
            candidates.append(expanded)

    program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData").strip() or r"C:\ProgramData"
    candidates.extend([
        os.path.join(program_data, "SteelSeries", "GG", "coreProps.json"),
        os.path.join(program_data, "SteelSeries", "SteelSeries Engine 3", "coreProps.json"),
        r"C:\ProgramData\SteelSeries\GG\coreProps.json",
        r"C:\ProgramData\SteelSeries\SteelSeries Engine 3\coreProps.json",
    ])

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.abspath(candidate)
    return None


def get_openrgb_exe() -> str:
    return find_openrgb_exe() or os.path.join(get_tools_dir(), "OpenRGB", "OpenRGB Windows 64-bit", "OpenRGB.exe")


def get_lhm_dll_dir() -> str:
    found = find_lhm_dll()
    if found:
        return os.path.dirname(found)
    return os.path.join(get_tools_dir(), "LibreHardwareMonitor")

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.backend.hardware.base import HardwareAdapter, HardwareDevice
from app.backend.paths import find_steelseries_core_props
from app.backend.per_key_matrix import MATRIX_SIZE

try:
    import requests
    from requests.adapters import HTTPAdapter
    REQUESTS_AVAILABLE = True
except ImportError:
    requests = None
    HTTPAdapter = None
    REQUESTS_AVAILABLE = False


class _UrllibResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _UrllibSessionFallback:
    """Minimal stdlib POST/close shim matching requests.Session interface when requests is missing."""

    def post(self, url: str, json: Optional[Dict[str, Any]] = None, timeout: Any = 2.0):
        to = timeout[1] if isinstance(timeout, tuple) and len(timeout) > 1 else float(timeout or 2.0)
        import json as _json
        data = _json.dumps(json or {}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json", "Connection": "close"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=to) as resp:
            return _UrllibResponse(getattr(resp, "status", 200))

    def close(self) -> None:
        pass


class SteelSeriesAdapter(HardwareAdapter):
    """Serialized SteelSeries GameSense SDK client with circuit breaker, 22x6 per-key bitmap, mouse sleep backoff, and 128x40 OLED."""

    name = "steelseries"
    GAME_ID = "CURSED_CHROMA_RGB"
    KB_EVENT = "JJK_AURA"
    MOUSE_EVENT = "JJK_MOUSE_AURA"
    OLED_EVENT = "OLED_DOMAIN"

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        self._lock = threading.RLock()
        self._http_lock = threading.RLock()
        self._oled_lock = threading.Lock()
        self._cfg: Dict[str, Any] = dict(cfg or {})

        self.address: Optional[str] = None
        self.connected: bool = False
        self.oled_hardware_active: bool = False
        self.circuit_open: bool = False
        self.last_error: str = ""
        self.mouse_sleep_backoff_active: bool = False

        self._consecutive_failures: int = 0
        self._circuit_open_until: float = 0.0
        self._next_reconnect: float = 0.0
        self._restarting: bool = False

        self._kb_bound: bool = False
        self._mouse_bound: bool = False
        self._oled_bound: bool = False

        self._last_sent_bitmap: Optional[List[List[int]]] = None
        self._last_sent_kb_rgb: Optional[Tuple[int, int, int]] = None
        self._last_sent_mouse_rgb: Optional[Tuple[int, int, int]] = None
        self._last_sent_oled_bitmap: Optional[List[int]] = None

        self._last_kb_post_time: float = 0.0
        self._last_mouse_post_time: float = 0.0
        self._last_oled_post_time: float = 0.0
        self._mouse_backoff_until: float = 0.0

        self._kb_tick: int = 0
        self._oled_tick: int = 0
        self.ss_frames_sent: int = 0
        self.ss_frames_skipped: int = 0
        self.oled_frames_sent: int = 0
        self.oled_frames_skipped: int = 0

        self.http_session = self._create_http_session()
        self._kb_queue: "queue.Queue[Tuple[Tuple[int, int, int], List[List[int]]]]" = queue.Queue(maxsize=2)
        self._mouse_queue: "queue.Queue[Tuple[int, int, int]]" = queue.Queue(maxsize=2)
        self._stop_event = threading.Event()
        self._worker_thread = threading.Thread(target=self._dispatch_loop, daemon=True, name="SteelSeriesWorker")
        self._worker_thread.start()

    @staticmethod
    def _create_http_session():
        if REQUESTS_AVAILABLE and requests is not None and HTTPAdapter is not None:
            sess = requests.Session()
            sess.headers.update({"Connection": "close"})
            adapter = HTTPAdapter(pool_connections=1, pool_maxsize=1, max_retries=0)
            sess.mount("http://", adapter)
            sess.mount("https://", adapter)
            return sess
        return _UrllibSessionFallback()

    def _reset_http_session(self) -> None:
        with self._http_lock:
            if self.http_session is not None:
                try:
                    self.http_session.close()
                except Exception:
                    pass
            self.http_session = self._create_http_session()

    def update_config(self, cfg: Dict[str, Any]) -> None:
        with self._lock:
            old_key = (
                self._cfg.get("enabled", True),
                self._cfg.get("address"),
                self._cfg.get("core_props_path"),
                self._cfg.get("oled_enabled", "auto"),
            )
            self._cfg = dict(cfg or {})
            new_key = (
                self._cfg.get("enabled", True),
                self._cfg.get("address"),
                self._cfg.get("core_props_path"),
                self._cfg.get("oled_enabled", "auto"),
            )
            if old_key != new_key:
                self.connected = False
                self._kb_bound = False
                self._mouse_bound = False
                self._oled_bound = False
                self.oled_hardware_active = False

    def _heartbeat_interval(self) -> float:
        return max(2.0, float(self._cfg.get("heartbeat_interval_sec") or 15.0))

    def is_circuit_open(self, now: Optional[float] = None) -> bool:
        ts = time.perf_counter() if now is None else now
        return ts < self._circuit_open_until

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0
        self.circuit_open = False
        self.last_error = ""

    def _record_failure(self, err: str = "", now: Optional[float] = None) -> None:
        ts = time.perf_counter() if now is None else now
        self._consecutive_failures += 1
        if err:
            self.last_error = err[:120]
        if self._consecutive_failures >= 2:
            exp = min(4, self._consecutive_failures - 2)
            backoff = min(30.0, 3.0 * (2 ** exp))
            self._circuit_open_until = ts + backoff
            self._next_reconnect = self._circuit_open_until
            self.circuit_open = True
            self._kb_bound = False
            self._mouse_bound = False
            self._oled_bound = False
            self._last_sent_bitmap = None
            self._last_sent_kb_rgb = None
            self._last_sent_mouse_rgb = None
            self._last_sent_oled_bitmap = None
            self.oled_hardware_active = False
            self._reset_http_session()

    def _resolve_address(self) -> Optional[str]:
        explicit = str(self._cfg.get("address") or "").strip()
        if explicit:
            cleaned = explicit.removeprefix("http://").removeprefix("https://").rstrip("/")
            return cleaned or None
        props_path = find_steelseries_core_props(str(self._cfg.get("core_props_path") or ""))
        if not props_path:
            return None
        try:
            with open(props_path, "r", encoding="utf-8") as f:
                props = json.load(f)
            addr = str(props.get("address") or "").strip()
            return addr or None
        except Exception:
            return None

    def is_connected(self) -> bool:
        return self.connected and bool(self.address) and not self.circuit_open

    def connect(self) -> bool:
        if not self._cfg.get("enabled", True):
            self.connected = False
            self.oled_hardware_active = False
            return False

        addr = self._resolve_address()
        if not addr:
            self.connected = False
            self.oled_hardware_active = False
            return False

        with self._http_lock:
            self.address = addr
            self._kb_bound = False
            self._mouse_bound = False
            self._oled_bound = False
            self._last_sent_bitmap = None
            self._last_sent_kb_rgb = None
            self._last_sent_mouse_rgb = None
            self._last_sent_oled_bitmap = None
            try:
                resp = self.http_session.post(
                    f"http://{addr}/game_metadata",
                    json={
                        "game": self.GAME_ID,
                        "game_display_name": "CursedChroma RGB",
                        "developer": "CursedChroma",
                        "deinitialize_timer_length_ms": 60000,
                    },
                    timeout=(0.5, 2.0),
                )
                status = getattr(resp, "status_code", 200)
                if status == 200:
                    self.connected = True
                    self._record_success()
                    return True
                self.connected = False
                self._record_failure(f"HTTP {status}")
            except Exception as exc:
                self.connected = False
                self._record_failure(type(exc).__name__)
        return False

    def _maybe_reconnect(self, now: float) -> None:
        if self._restarting or now < self._next_reconnect or self.is_circuit_open(now):
            return
        exp = min(4, max(0, self._consecutive_failures))
        self._next_reconnect = now + min(30.0, 3.0 * (2 ** exp))
        self.connect()

    def rescan(self) -> List[HardwareDevice]:
        self.connect()
        return self.get_devices()

    def get_devices(self) -> List[HardwareDevice]:
        if not self._cfg.get("enabled", True) or not self.connected:
            return []
        devices: List[HardwareDevice] = []
        if self._cfg.get("keyboard_enabled", True):
            devices.append(
                HardwareDevice(
                    id="steelseries_keyboard",
                    name="SteelSeries Per-Key Keyboard",
                    vendor="SteelSeries",
                    category="Keyboard (22x6 Matrix)",
                    device_type="Keyboard",
                    backend="steelseries",
                    led_count=MATRIX_SIZE,
                    zones=["Per-Key 22x6 Matrix", "128x40 OLED"],
                    available_modes=["GameSense Bitmap"],
                    default_zone="peripheral",
                    icon="⌨️",
                    connected=True,
                )
            )
        if self._cfg.get("mouse_enabled", True):
            devices.append(
                HardwareDevice(
                    id="steelseries_mouse",
                    name="SteelSeries Mouse",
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
                )
            )
        return devices

    def _bind_keyboard(self, base: str) -> bool:
        try:
            with self._http_lock:
                resp = self.http_session.post(
                    f"{base}/bind_game_event",
                    json={
                        "game": self.GAME_ID,
                        "event": self.KB_EVENT,
                        "min_value": 0,
                        "max_value": 100,
                        "value_optional": True,
                        "handlers": [{"device-type": "rgb-per-key-zones", "zone": "all", "mode": "bitmap"}],
                    },
                    timeout=(0.5, 2.5),
                )
            status = getattr(resp, "status_code", 200)
            if isinstance(status, int) and status != 200:
                self._record_failure(f"bind KB HTTP {status}")
                return False
            return True
        except Exception as exc:
            self._record_failure(type(exc).__name__)
            return False

    def _bind_mouse(self, base: str) -> bool:
        try:
            with self._http_lock:
                resp = self.http_session.post(
                    f"{base}/bind_game_event",
                    json={
                        "game": self.GAME_ID,
                        "event": self.MOUSE_EVENT,
                        "min_value": 0,
                        "max_value": 100,
                        "value_optional": True,
                        "handlers": [
                            {"device-type": "mouse", "zone": "all", "mode": "context-color", "context-frame-key": "zone-color"}
                        ],
                    },
                    timeout=(0.5, 2.5),
                )
            status = getattr(resp, "status_code", 200)
            return not (isinstance(status, int) and status != 200)
        except Exception:
            return False

    @staticmethod
    def _get_user_idle_seconds() -> float:
        if sys.platform != "win32":
            return 0.0
        try:
            class _LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

            lii = _LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
                tick_now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
                elapsed_ms = (tick_now - (lii.dwTime & 0xFFFFFFFF)) & 0xFFFFFFFF
                return elapsed_ms / 1000.0
        except Exception:
            pass
        return 0.0

    def dispatch_keyboard_bitmap(
        self,
        rgb: Tuple[int, int, int],
        bitmap: List[List[int]],
        now: Optional[float] = None,
    ) -> bool:
        ts = time.perf_counter() if now is None else now
        if self._restarting or self.is_circuit_open(ts) or not self.address or not self.connected:
            return False
        if not self._cfg.get("keyboard_enabled", True):
            return False

        base = f"http://{self.address}"
        if not self._kb_bound:
            if not self._bind_keyboard(base):
                return False
            self._kb_bound = True
            self._last_sent_bitmap = None
            self._last_sent_kb_rgb = None

        if self._last_sent_bitmap == bitmap and self._last_sent_kb_rgb == rgb:
            self.ss_frames_skipped += 1
            if (ts - self._last_kb_post_time) >= self._heartbeat_interval():
                try:
                    with self._http_lock:
                        resp = self.http_session.post(
                            f"{base}/game_heartbeat",
                            json={"game": self.GAME_ID},
                            timeout=(0.4, 0.7),
                        )
                    status = getattr(resp, "status_code", 200)
                    if isinstance(status, int) and status != 200:
                        self._record_failure(f"heartbeat HTTP {status}", now=ts)
                    else:
                        self._last_kb_post_time = ts
                        self._record_success()
                except Exception as exc:
                    self._record_failure(type(exc).__name__, now=ts)
            return False

        self._kb_tick = (self._kb_tick + 1) % 2
        payload = {
            "game": self.GAME_ID,
            "event": self.KB_EVENT,
            "data": {
                "value": 50 + self._kb_tick,
                "frame": {
                    "bitmap": bitmap,
                    "zone-color": {"red": int(rgb[0]), "green": int(rgb[1]), "blue": int(rgb[2])},
                },
            },
        }
        with self._http_lock:
            resp = self.http_session.post(f"{base}/game_event", json=payload, timeout=(0.5, 2.5))
        status = getattr(resp, "status_code", 200)
        if isinstance(status, int) and status != 200:
            raise RuntimeError(f"GameSense RGB HTTP {status}")
        self._last_sent_bitmap = [list(c) for c in bitmap]
        self._last_sent_kb_rgb = rgb
        self._last_kb_post_time = ts
        self._record_success()
        self.ss_frames_sent += 1
        return True

    def dispatch_mouse_rgb(
        self,
        rgb: Tuple[int, int, int],
        now: Optional[float] = None,
    ) -> bool:
        ts = time.perf_counter() if now is None else now
        if self._restarting or self.is_circuit_open(ts) or not self.address or not self.connected:
            return False
        if not self._cfg.get("mouse_enabled", True):
            return False
        if ts < self._mouse_backoff_until:
            self.mouse_sleep_backoff_active = True
            return False
        self.mouse_sleep_backoff_active = False

        if self._get_user_idle_seconds() >= 45.0:
            return False
        if (ts - self._last_mouse_post_time) < 0.50:
            return False
        if self._last_sent_mouse_rgb is not None:
            diff = (
                abs(rgb[0] - self._last_sent_mouse_rgb[0])
                + abs(rgb[1] - self._last_sent_mouse_rgb[1])
                + abs(rgb[2] - self._last_sent_mouse_rgb[2])
            )
            if diff < 12:
                return False

        base = f"http://{self.address}"
        if not self._mouse_bound:
            if not self._bind_mouse(base):
                self._mouse_backoff_until = ts + 60.0
                self.mouse_sleep_backoff_active = True
                return False
            self._mouse_bound = True

        payload = {
            "game": self.GAME_ID,
            "event": self.MOUSE_EVENT,
            "data": {
                "value": 50 + self._kb_tick,
                "frame": {"zone-color": {"red": int(rgb[0]), "green": int(rgb[1]), "blue": int(rgb[2])}},
            },
        }
        t0 = time.perf_counter()
        try:
            with self._http_lock:
                resp = self.http_session.post(f"{base}/game_event", json=payload, timeout=(0.5, 2.5))
            elapsed = time.perf_counter() - t0
            status = getattr(resp, "status_code", 200)
            if elapsed >= 0.35 or (isinstance(status, int) and status != 200):
                self._mouse_backoff_until = ts + 60.0
                self.mouse_sleep_backoff_active = True
                return False
            self._last_sent_mouse_rgb = rgb
            self._last_mouse_post_time = ts
            return True
        except Exception:
            self._mouse_backoff_until = ts + 60.0
            self.mouse_sleep_backoff_active = True
            return False

    def enqueue_keyboard(self, rgb: Tuple[int, int, int], bitmap: List[List[int]]) -> None:
        if self._kb_queue.full():
            try:
                self._kb_queue.get_nowait()
            except queue.Empty:
                pass
        try:
            self._kb_queue.put_nowait((rgb, bitmap))
        except Exception:
            pass

    def enqueue_mouse(self, rgb: Tuple[int, int, int]) -> None:
        if self._mouse_queue.full():
            try:
                self._mouse_queue.get_nowait()
            except queue.Empty:
                pass
        try:
            self._mouse_queue.put_nowait(rgb)
        except Exception:
            pass

    def apply_device_color(
        self,
        device_id: str,
        rgb: Tuple[int, int, int],
        openrgb_mode: str = "auto",
    ) -> bool:
        if device_id == "steelseries_mouse":
            self.enqueue_mouse(rgb)
            return True
        if device_id == "steelseries_keyboard":
            from app.backend.per_key_matrix import SteelSeriesMatrixMapper
            self.enqueue_keyboard(rgb, SteelSeriesMatrixMapper.build_uniform_bitmap(*rgb))
            return True
        return False

    def _dispatch_loop(self) -> None:
        while not self._stop_event.is_set():
            did_work = False
            now = time.perf_counter()

            kb_item = None
            try:
                while True:
                    kb_item = self._kb_queue.get_nowait()
            except queue.Empty:
                pass

            mouse_item = None
            try:
                while True:
                    mouse_item = self._mouse_queue.get_nowait()
            except queue.Empty:
                pass

            if kb_item is not None or mouse_item is not None:
                did_work = True
                if not self._restarting and not self.is_circuit_open(now):
                    if not self.connected or not self.address or self.circuit_open:
                        self._maybe_reconnect(now)
                    if self.connected and self.address:
                        try:
                            if kb_item is not None:
                                self.dispatch_keyboard_bitmap(kb_item[0], kb_item[1], now=now)
                            if mouse_item is not None:
                                self.dispatch_mouse_rgb(mouse_item, now=time.perf_counter())
                        except Exception as exc:
                            self._record_failure(type(exc).__name__, now=time.perf_counter())
                            self._stop_event.wait(0.2)

            if not did_work:
                if (
                    self.connected
                    and self.address
                    and not self._restarting
                    and not self.is_circuit_open(now)
                    and (now - self._last_kb_post_time) >= self._heartbeat_interval()
                ):
                    try:
                        with self._http_lock:
                            resp = self.http_session.post(
                                f"http://{self.address}/game_heartbeat",
                                json={"game": self.GAME_ID},
                                timeout=(0.4, 0.7),
                            )
                        status = getattr(resp, "status_code", 200)
                        if isinstance(status, int) and status != 200:
                            self._record_failure(f"heartbeat HTTP {status}", now=now)
                        else:
                            self._last_kb_post_time = now
                            self._record_success()
                    except Exception as exc:
                        self._record_failure(type(exc).__name__, now=now)
                self._stop_event.wait(0.05)

    def _bind_oled(self, now: Optional[float] = None) -> bool:
        ts = time.perf_counter() if now is None else now
        if not self.address or self._restarting or self.is_circuit_open(ts):
            return False
        base = f"http://{self.address}"
        try:
            with self._http_lock:
                meta_resp = self.http_session.post(
                    f"{base}/game_metadata",
                    json={
                        "game": self.GAME_ID,
                        "game_display_name": "CursedChroma RGB",
                        "developer": "CursedChroma",
                        "deinitialize_timer_length_ms": 60000,
                    },
                    timeout=(0.5, 2.5),
                )
                if getattr(meta_resp, "status_code", 200) != 200:
                    self._record_failure(f"OLED metadata HTTP {meta_resp.status_code}", now=ts)
                    self._oled_bound = False
                    self._last_sent_oled_bitmap = None
                    return False

                resp = self.http_session.post(
                    f"{base}/bind_game_event",
                    json={
                        "game": self.GAME_ID,
                        "event": self.OLED_EVENT,
                        "min_value": 0,
                        "max_value": 100,
                        "value_optional": True,
                        "handlers": [
                            {
                                "device-type": "screened-128x40",
                                "zone": "one",
                                "mode": "screen",
                                "datas": [{"has-text": False, "image-data": [0] * 640, "length-millis": 0}],
                            }
                        ],
                    },
                    timeout=(0.5, 2.5),
                )
            if getattr(resp, "status_code", 200) == 200:
                self._oled_bound = True
                self._last_sent_oled_bitmap = None
                self._record_success()
                return True
            self._record_failure(f"OLED bind HTTP {resp.status_code}", now=ts)
        except Exception as exc:
            self._record_failure(type(exc).__name__, now=ts)
        self._oled_bound = False
        self._last_sent_oled_bitmap = None
        return False

    def stream_oled_bitmap(
        self,
        packed_640: List[int],
        force: bool = False,
        now: Optional[float] = None,
    ) -> bool:
        oled_pref = str(self._cfg.get("oled_enabled") or "auto").lower()
        if oled_pref == "off" or not self._cfg.get("enabled", True):
            self.oled_hardware_active = False
            return False

        ts = time.perf_counter() if now is None else now
        if self._restarting or self.is_circuit_open(ts):
            self.oled_hardware_active = False
            return False
        if not self.connected or not self.address or self.circuit_open:
            self._maybe_reconnect(ts)
            if not self.connected or not self.address:
                self.oled_hardware_active = False
                return False

        bmp = list(packed_640[:640])
        with self._oled_lock:
            if not self._oled_bound:
                if not self._bind_oled(now=ts):
                    self.oled_hardware_active = False
                    return False

            if not force and self._last_sent_oled_bitmap == bmp:
                self.oled_frames_skipped += 1
                if (ts - self._last_oled_post_time) >= self._heartbeat_interval():
                    try:
                        with self._http_lock:
                            resp = self.http_session.post(
                                f"http://{self.address}/game_heartbeat",
                                json={"game": self.GAME_ID},
                                timeout=(0.4, 0.7),
                            )
                        if getattr(resp, "status_code", 200) == 200:
                            self._last_oled_post_time = ts
                            self._record_success()
                        else:
                            self._record_failure(f"OLED heartbeat HTTP {resp.status_code}", now=ts)
                    except Exception as exc:
                        self._record_failure(type(exc).__name__, now=ts)
                self.oled_hardware_active = not self.circuit_open
                return not self.circuit_open

            self._oled_tick = (self._oled_tick + 1) % 99
            try:
                payload = {
                    "game": self.GAME_ID,
                    "event": self.OLED_EVENT,
                    "data": {"value": 1 + self._oled_tick, "frame": {"image-data-128x40": bmp}},
                }
                with self._http_lock:
                    resp = self.http_session.post(
                        f"http://{self.address}/game_event",
                        json=payload,
                        timeout=(0.5, 2.5),
                    )
                if getattr(resp, "status_code", 200) == 200:
                    self._record_success()
                    self.oled_frames_sent += 1
                    self._last_sent_oled_bitmap = list(bmp)
                    self._last_oled_post_time = ts
                    self.oled_hardware_active = True
                    return True
                self._record_failure(f"OLED HTTP {resp.status_code}", now=ts)
            except Exception as exc:
                self._record_failure(type(exc).__name__, now=ts)
            if self.circuit_open:
                self.oled_hardware_active = False
            return False

    def restart_steelseries_gg_async(
        self,
        on_complete: Optional[Callable[[bool, str], None]] = None,
    ) -> None:
        if self._restarting:
            return
        self._restarting = True

        def _worker():
            success = False
            msg = "SteelSeries GG restart failed."
            try:
                self.oled_hardware_active = False
                self.connected = False
                self._kb_bound = False
                self._mouse_bound = False
                self._oled_bound = False
                self._reset_http_session()

                if sys.platform != "win32":
                    msg = "SteelSeries GG process restart is only supported on Windows."
                else:
                    try:
                        import psutil
                        for proc in psutil.process_iter(["pid", "name"]):
                            if (proc.info.get("name") or "").lower().startswith("steelseries"):
                                try:
                                    proc.kill()
                                except Exception:
                                    pass
                    except Exception:
                        pass
                    time.sleep(1.5)
                    gg_ez = r"C:\Program Files\SteelSeries\GG\SteelSeriesGGEZ.exe"
                    gg_main = r"C:\Program Files\SteelSeries\GG\SteelSeriesGG.exe"
                    target = gg_ez if os.path.exists(gg_ez) else gg_main
                    if not os.path.exists(target):
                        msg = "SteelSeries GG executable not found."
                    else:
                        flags = (
                            getattr(subprocess, "DETACHED_PROCESS", 0)
                            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
                        )
                        subprocess.Popen(
                            [target, "-dataPath=C:\\ProgramData\\SteelSeries\\GG", "-dbEnv=production", "-auto=true"],
                            cwd=r"C:\Program Files\SteelSeries\GG",
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=flags,
                        )
                        for _ in range(20):
                            time.sleep(1.0)
                            self._circuit_open_until = 0.0
                            self._consecutive_failures = 0
                            if self.connect():
                                success = True
                                msg = f"SteelSeries GG restored ({self.address})"
                                break
                        if not success:
                            msg = "SteelSeries GG restarted, but GameSense did not respond within 20s."
            except Exception as exc:
                msg = f"SteelSeries GG recovery error: {exc}"
            finally:
                self._restarting = False
                if on_complete:
                    try:
                        on_complete(success, msg)
                    except Exception:
                        pass

        threading.Thread(target=_worker, daemon=True, name="RestartSteelSeriesGG").start()

    def shutdown(self) -> None:
        # Stop background thread without removing or zeroing active lighting.
        self._stop_event.set()
        self._reset_http_session()

"""36 FPS OKLab multi-zone effects engine with full per-device override routing."""

from __future__ import annotations

import colorsys
import math
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.backend.color_math import lerp_rgb_oklab_int, remap_rgb
from app.backend.config import normalize_device_override
from app.backend.hardware.base import HardwareDevice
from app.backend.per_key_matrix import SteelSeriesMatrixMapper
from app.jjk_standalone.presets import JJK_PRESETS


def clamp_u8(v: float) -> int:
    return max(0, min(255, int(round(v))))


def compute_thermal_rgb(
    temp_c: float,
    low: float = 40.0,
    mid: float = 65.0,
    high: float = 80.0,
) -> Tuple[int, int, int]:
    """Maps temperature onto Cool Blue -> Amber -> Crimson in perceptual OKLab."""
    cool = (0, 200, 255)
    warm = (255, 165, 0)
    hot = (255, 20, 35)
    span_low = max(1.0, mid - low)
    span_high = max(1.0, high - mid)
    if temp_c <= low:
        return cool
    if temp_c <= mid:
        t = (temp_c - low) / span_low
        return lerp_rgb_oklab_int(cool, warm, t)
    if temp_c <= high:
        t = (temp_c - mid) / span_high
        return lerp_rgb_oklab_int(warm, hot, t)
    return hot


def compute_mode_zone_colors(
    mode: str,
    phase: float,
    c1: Tuple[int, int, int],
    c2: Tuple[int, int, int],
    temp_c: float = 45.0,
    thermal_bounds: Tuple[float, float, float] = (40.0, 65.0, 80.0),
) -> Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
    """Computes unscaled (Zone A, Zone B, Peripheral) RGB tuples via OKLab math."""
    m = (mode or "static").strip().lower()

    if m == "off":
        return ((0, 0, 0), (0, 0, 0), (0, 0, 0))

    if m == "static":
        return (c1, c1, c1)

    if m == "breathing":
        w = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(phase * 1.8))
        za = lerp_rgb_oklab_int((int(c1[0] * 0.15), int(c1[1] * 0.15), int(c1[2] * 0.15)), c1, w)
        zb = lerp_rgb_oklab_int((int(c2[0] * 0.15), int(c2[1] * 0.15), int(c2[2] * 0.15)), c2, w)
        return (za, zb, za)

    if m == "rainbow":
        def _hsv(h_off: float) -> Tuple[int, int, int]:
            rf, gf, bf = colorsys.hsv_to_rgb((phase * 0.12 + h_off) % 1.0, 0.95, 1.0)
            return (clamp_u8(rf * 255), clamp_u8(gf * 255), clamp_u8(bf * 255))

        return (_hsv(0.0), _hsv(0.33), _hsv(0.66))

    if m in ("thermal", "thermal_reactive"):
        rgb = compute_thermal_rgb(temp_c, *thermal_bounds)
        pulse = 0.88 + 0.12 * math.sin(phase * 3.0)
        z_main = (clamp_u8(rgb[0] * pulse), clamp_u8(rgb[1] * pulse), clamp_u8(rgb[2] * pulse))
        return (z_main, rgb, z_main)

    if m == "audio_reactive":
        blend = 0.5 + 0.5 * math.sin(phase * 2.2)
        za = lerp_rgb_oklab_int(c1, c2, blend)
        zb = lerp_rgb_oklab_int(c2, c1, blend)
        return (za, zb, za)

    # -------------------------------------------------------------------------
    # JJK / Frieren / Demon Slayer Signature Modes
    # -------------------------------------------------------------------------
    if m == "unlimited_void":
        t_a = 0.5 + 0.5 * math.sin(phase * 1.4)
        t_b = 0.5 + 0.5 * math.cos(phase * 1.1)
        za = lerp_rgb_oklab_int(c1, c2, t_a * 0.85)
        zb = lerp_rgb_oklab_int(c2, (168, 85, 247), t_b * 0.45)
        zp = lerp_rgb_oklab_int(za, (224, 248, 255), 0.18 + 0.18 * math.sin(phase * 2.3))
        return (za, zb, zp)

    if m == "malevolent_shrine":
        slash = max(0.0, math.sin(phase * 5.2)) ** 3
        za = lerp_rgb_oklab_int((120, 0, 12), c1, 0.55 + 0.45 * slash)
        zb = lerp_rgb_oklab_int(c1, c2, 0.5 + 0.5 * math.sin(phase * 3.8 + 1.1))
        zp = (255, 45, 10) if (math.sin(phase * 13.0) > 0.86) else za
        return (za, zb, zp)

    if m == "hollow_purple":
        blue = (0, 210, 255)
        red = (255, 25, 55)
        purp = c1
        cycle = (phase * 0.35) % 1.0
        if cycle < 0.55:
            w = 0.5 + 0.5 * math.sin(phase * 3.5)
            za = lerp_rgb_oklab_int(blue, purp, w * 0.45)
            zb = lerp_rgb_oklab_int(red, purp, (1.0 - w) * 0.45)
            zp = lerp_rgb_oklab_int(blue, red, w)
        else:
            burst = 0.5 + 0.5 * math.sin(phase * 6.0)
            za = lerp_rgb_oklab_int(purp, (230, 160, 255), burst)
            zb = za
            zp = lerp_rgb_oklab_int(purp, (255, 255, 255), burst * 0.55)
        return (za, zb, zp)

    if m == "black_flash":
        hit = 1.0 if ((phase * 0.9) % 1.0) > 0.84 else max(0.0, math.sin(phase * 4.5)) ** 6
        za = lerp_rgb_oklab_int((18, 2, 8), (255, 0, 42), hit)
        zb = lerp_rgb_oklab_int((10, 1, 5), (220, 0, 35), 0.25 + 0.75 * hit)
        zp = (255, 220, 225) if hit > 0.92 else za
        return (za, zb, zp)

    if m == "domain_clash":
        swing = 0.15 * math.sin(phase * 3.1)
        za = lerp_rgb_oklab_int((0, 229, 255), (37, 99, 235), 0.3 + swing)
        zb = lerp_rgb_oklab_int((220, 0, 40), (255, 70, 0), 0.3 - swing)
        zp = lerp_rgb_oklab_int(za, zb, 0.5 + 0.5 * math.sin(phase * 4.2))
        return (za, zb, zp)

    if m == "divergent_fist":
        beat = (phase * 0.95) % 1.0
        p1 = math.exp(-((beat - 0.15) * 10.0) ** 2)
        p2 = math.exp(-((beat - 0.48) * 8.0) ** 2)
        za = lerp_rgb_oklab_int((8, 30, 75), c1, min(1.0, 0.25 + p1 * 0.85))
        zb = lerp_rgb_oklab_int((15, 45, 110), c2, min(1.0, 0.20 + p2 * 0.90))
        zp = lerp_rgb_oklab_int(za, (160, 240, 255), max(p1, p2) * 0.6)
        return (za, zb, zp)

    if m == "chimera_shadow":
        t_w = 0.5 + 0.5 * math.sin(phase * 1.7)
        za = lerp_rgb_oklab_int((14, 16, 48), c1, t_w * 0.85)
        zb = lerp_rgb_oklab_int((8, 10, 32), c2, (1.0 - t_w) * 0.9)
        zp = lerp_rgb_oklab_int(za, (96, 165, 250), 0.25 + 0.25 * math.cos(phase * 2.2))
        return (za, zb, zp)

    if m == "idle_death_gamble":
        step = int(phase * 4.0) % 3
        palette = [(16, 185, 129), (245, 158, 11), (168, 85, 247)]
        za = lerp_rgb_oklab_int(palette[step], palette[(step + 1) % 3], (phase * 4.0) % 1.0)
        zb = lerp_rgb_oklab_int(palette[(step + 1) % 3], palette[(step + 2) % 3], (phase * 4.0) % 1.0)
        return (za, zb, za)

    if m == "frieren_zoltraak":
        surge = max(0.0, math.sin(phase * 3.8)) ** 2
        za = lerp_rgb_oklab_int(c2, (235, 248, 255), 0.35 + 0.65 * surge)
        zb = lerp_rgb_oklab_int((14, 165, 233), c1, 0.5 + 0.5 * math.cos(phase * 3.8))
        return (za, zb, lerp_rgb_oklab_int(za, zb, 0.5))

    if m == "frieren_barrier":
        t_h = 0.5 + 0.5 * math.sin(phase * 1.9)
        za = lerp_rgb_oklab_int(c1, c2, t_h)
        zb = lerp_rgb_oklab_int(c2, c1, t_h * 0.7)
        return (za, zb, za)

    if m == "frieren_flowers":
        t_m = 0.5 + 0.5 * math.sin(phase * 1.2)
        za = lerp_rgb_oklab_int(c1, c2, t_m * 0.7)
        zb = lerp_rgb_oklab_int((59, 130, 246), c2, (1.0 - t_m) * 0.8)
        return (za, zb, lerp_rgb_oklab_int(za, zb, 0.5))

    if m == "frieren_stealth":
        b = 0.35 + 0.25 * math.sin(phase * 0.9)
        za = lerp_rgb_oklab_int((12, 16, 36), c1, b)
        zb = lerp_rgb_oklab_int((8, 12, 28), c2, b)
        return (za, zb, za)

    if m == "demon_sun":
        f1 = 0.5 + 0.5 * math.sin(phase * 3.4)
        f2 = 0.5 + 0.5 * math.cos(phase * 2.9)
        za = lerp_rgb_oklab_int(c1, c2, f1)
        zb = lerp_rgb_oklab_int((220, 38, 38), c2, f2)
        return (za, zb, lerp_rgb_oklab_int(c1, (255, 235, 130), 0.45 * f1))

    if m == "demon_water":
        w = 0.5 + 0.5 * math.sin(phase * 1.6)
        za = lerp_rgb_oklab_int(c1, (224, 242, 254), w * 0.55)
        zb = lerp_rgb_oklab_int((2, 132, 199), c1, (1.0 - w) * 0.85)
        return (za, zb, lerp_rgb_oklab_int(za, zb, 0.5))

    if m == "demon_thunder":
        bolt = ((phase * 2.7) % 1.0)
        if bolt > 0.86 or (0.42 < bolt < 0.48):
            return ((255, 235, 70), (190, 242, 255), (255, 250, 140))
        spark = max(0.0, math.sin(phase * 9.0)) ** 4
        za = lerp_rgb_oklab_int((18, 22, 34), c1, 0.25 + 0.6 * spark)
        zb = lerp_rgb_oklab_int((12, 18, 32), c2, 0.2 + 0.5 * spark)
        return (za, zb, za)

    if m == "demon_beast":
        slash = 0.5 + 0.5 * math.sin(phase * 4.5)
        za = lerp_rgb_oklab_int(c1, c2, slash)
        zb = lerp_rgb_oklab_int(c2, (224, 242, 254), (1.0 - slash) * 0.65)
        return (za, zb, lerp_rgb_oklab_int(za, zb, 0.5))

    # -------------------------------------------------------------------------
    # 4TH UNIVERSE: BLOOD ANGELS — IX LEGION (6 Modes)
    # -------------------------------------------------------------------------
    if m == "ba_radiance":
        shimmer = 0.5 + 0.5 * math.sin(phase * 1.5)
        za = lerp_rgb_oklab_int(c1, c2, shimmer)
        zb = lerp_rgb_oklab_int((245, 158, 11), c2, 1.0 - shimmer * 0.6)
        zp = lerp_rgb_oklab_int(c1, (255, 252, 230), 0.45 + 0.35 * shimmer)
        return (za, zb, zp)

    if m == "ba_sanguinary":
        braid = 0.5 + 0.5 * math.sin(phase * 2.3)
        za = lerp_rgb_oklab_int(c1, c2, braid * 0.65)
        zb = lerp_rgb_oklab_int(c2, c1, (1.0 - braid) * 0.75)
        zp = lerp_rgb_oklab_int(c1, (255, 215, 0), 0.35 + 0.35 * braid)
        return (za, zb, zp)

    if m == "ba_black_rage":
        cycle = (phase * 1.2) % 1.0
        flare = 1.0 if cycle > 0.82 else (max(0.0, math.sin(phase * 7.5)) ** 5) * 0.65
        za = lerp_rgb_oklab_int((18, 2, 6), (235, 10, 10), flare)
        zb = lerp_rgb_oklab_int((12, 2, 4), (195, 8, 8), min(1.0, flare * 1.15))
        zp = (255, 35, 35) if flare > 0.92 else za
        return (za, zb, zp)

    if m == "ba_red_thirst":
        beat = (phase * 0.85) % 1.0
        sys1 = math.exp(-((beat - 0.16) * 14.0) ** 2)
        sys2 = math.exp(-((beat - 0.34) * 13.0) ** 2) * 0.78
        pulse = min(1.0, max(sys1, sys2))
        za = lerp_rgb_oklab_int((100, 0, 0), c2, 0.20 + 0.80 * pulse)
        zb = lerp_rgb_oklab_int((80, 0, 0), c1, 0.25 + 0.75 * max(sys1 * 0.8, sys2))
        zp = lerp_rgb_oklab_int(c1, (255, 90, 20), pulse)
        return (za, zb, zp)

    if m == "ba_mephiston":
        warp = 0.5 + 0.5 * math.sin(phase * 3.1)
        za = lerp_rgb_oklab_int(c1, c2, warp)
        zb = lerp_rgb_oklab_int(c2, (220, 38, 38), 0.25 + 0.75 * warp)
        zp = lerp_rgb_oklab_int((225, 29, 72), (192, 132, 252), 0.5 + 0.5 * math.cos(phase * 5.2))
        return (za, zb, zp)

    if m == "ba_wrath":
        flicker = 0.5 + 0.5 * math.sin(phase * 6.5)
        za = lerp_rgb_oklab_int(c1, c2, flicker * 0.85)
        zb = lerp_rgb_oklab_int((220, 38, 0), c2, 1.0 - flicker * 0.75)
        zp = lerp_rgb_oklab_int(c1, (255, 240, 120), max(0.0, math.sin(phase * 9.0)))
        return (za, zb, zp)

    # -------------------------------------------------------------------------
    # AI Forge Modes & Fallback
    # -------------------------------------------------------------------------
    if m in ("plasma_surge", "void_rift", "crimson_slash", "aurora_bloom", "thunder_arc"):
        rate = {"plasma_surge": 3.4, "void_rift": 2.0, "crimson_slash": 4.8, "aurora_bloom": 1.4, "thunder_arc": 6.8}[m]
        w = 0.5 + 0.5 * math.sin(phase * rate)
        za = lerp_rgb_oklab_int(c1, c2, w)
        zb = lerp_rgb_oklab_int(c2, c1, 1.0 - w)
        zp = lerp_rgb_oklab_int(za, zb, 0.5)
        return (za, zb, zp)

    w = 0.5 + 0.5 * math.sin(phase * 2.2)
    za = lerp_rgb_oklab_int(c1, c2, w)
    zb = lerp_rgb_oklab_int(c2, c1, w)
    return (za, zb, za)


class EffectsWorker:
    """Runs the 36 FPS render loop and routes per-device overrides to hardware adapters."""

    def __init__(
        self,
        get_state_fn: Callable[[], Dict[str, Any]],
        get_devices_fn: Callable[[], List[HardwareDevice]],
        apply_device_color_fn: Callable[[HardwareDevice, Tuple[int, int, int], str], bool],
        dispatch_keyboard_fn: Callable[[Tuple[int, int, int], List[List[int]]], bool],
        dispatch_mouse_fn: Callable[[Tuple[int, int, int]], bool],
        get_thermal_temp_fn: Callable[[str], float],
        get_audio_multipliers_fn: Callable[[], Tuple[float, float, float]],
        get_audio_spectrum_fn: Optional[Callable[[], Tuple[List[float], float, float]]] = None,
    ):
        self._get_state = get_state_fn
        self._get_devices = get_devices_fn
        self._apply_device = apply_device_color_fn
        self._dispatch_kb = dispatch_keyboard_fn
        self._dispatch_mouse = dispatch_mouse_fn
        self._get_thermal_temp = get_thermal_temp_fn
        self._get_audio_mults = get_audio_multipliers_fn
        self._get_audio_spectrum = get_audio_spectrum_fn or (lambda: ([0.0] * 16, 0.0, 0.0))

        self._stop = False
        self._wake_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.live_zone_colors: Dict[str, Tuple[int, int, int]] = {
            "zone_a": (0, 240, 255),
            "zone_b": (37, 99, 235),
            "peripheral": (0, 240, 255),
        }
        self.device_live_colors: Dict[str, Tuple[int, int, int]] = {}
        self._last_sent_device_rgb: Dict[str, Tuple[int, int, int, str]] = {}
        self._phase: float = 0.0
        self._last_tick: float = time.perf_counter()

    def wake(self):
        self._last_sent_device_rgb.clear()
        self._wake_event.set()

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="JJKEffectsWorker")
        self._thread.start()

    def stop(self):
        self._stop = True
        self._wake_event.set()

    def push_uniform(
        self,
        r: int,
        g: int,
        b: int,
        extra_scale: float = 1.0,
        override_target: Optional[str] = None,
    ):
        st = self._get_state()
        bright = max(0.0, min(1.0, float(st.get("brightness", 100)) / 100.0)) * float(extra_scale)
        base = (clamp_u8(r * bright), clamp_u8(g * bright), clamp_u8(b * bright))
        self.live_zone_colors = {"zone_a": base, "zone_b": base, "peripheral": base}
        overrides = st.get("device_overrides") or {}
        target = (override_target or st.get("target_device") or "all").lower()

        for dev in self._get_devices():
            if not self._matches_target(dev, target):
                continue
            ov = normalize_device_override(overrides.get(dev.id), dev.default_zone)
            if not ov["enabled"] or ov["zone"] == "excluded":
                continue
            cap = float(ov["brightness_scale"]) / 100.0
            scaled = (clamp_u8(base[0] * cap), clamp_u8(base[1] * cap), clamp_u8(base[2] * cap))
            self.device_live_colors[dev.id] = scaled
            out_rgb = remap_rgb(*scaled, order=ov["channel_order"])
            if dev.id == "steelseries_keyboard":
                bmp = SteelSeriesMatrixMapper.build_uniform_bitmap(*out_rgb)
                self._dispatch_kb(out_rgb, bmp)
            elif dev.id == "steelseries_mouse":
                self._dispatch_mouse(out_rgb)
            else:
                self._apply_device(dev, out_rgb, ov["openrgb_mode"])

    @staticmethod
    def _matches_target(dev: HardwareDevice, target: str) -> bool:
        if not target or target == "all":
            return True
        if target in (dev.id.lower(), dev.backend.lower(), dev.vendor.lower(), dev.category.lower(), dev.device_type.lower()):
            return True
        if target == "asus" and "asus" in f"{dev.vendor} {dev.name}".lower():
            return True
        if target == "corsair" and "corsair" in f"{dev.vendor} {dev.name}".lower():
            return True
        if target == "gpu" and "gpu" in dev.device_type.lower():
            return True
        if target in dev.name.lower():
            return True
        return False

    def step_once(self, dt: Optional[float] = None):
        now = time.perf_counter()
        if dt is None:
            dt = min(0.10, max(0.005, now - self._last_tick))
        self._last_tick = now

        st = self._get_state()
        if not st.get("power", True):
            self.live_zone_colors = {"zone_a": (0, 0, 0), "zone_b": (0, 0, 0), "peripheral": (0, 0, 0)}
            for dev in self._get_devices():
                self.device_live_colors[dev.id] = (0, 0, 0)
            return

        speed = max(1, min(100, int(st.get("speed", 48))))
        speed_mult = 0.25 + (speed / 100.0) * 1.90
        self._phase += dt * speed_mult

        mode = str(st.get("mode") or "static")
        c1_raw = st.get("current_color") or {"r": 0, "g": 240, "b": 255}
        c2_raw = st.get("secondary_color") or c1_raw
        c1 = (int(c1_raw["r"]), int(c1_raw["g"]), int(c1_raw["b"]))
        c2 = (int(c2_raw["r"]), int(c2_raw["g"]), int(c2_raw["b"]))
        bright = max(0.0, min(1.0, float(st.get("brightness", 100)) / 100.0))

        tel_cfg = st.get("telemetry_cfg") or {}
        sensor_src = str(tel_cfg.get("sensor_source") or "auto")
        t_bounds = (
            float(tel_cfg.get("thermal_low", 40.0)),
            float(tel_cfg.get("thermal_mid", 65.0)),
            float(tel_cfg.get("thermal_high", 80.0)),
        )
        need_temp = mode in ("thermal", "thermal_reactive")
        overrides = st.get("device_overrides") or {}
        if not need_temp:
            for raw_ov in overrides.values():
                if isinstance(raw_ov, dict) and not raw_ov.get("follow_preset", True):
                    if str(raw_ov.get("mode", "")).lower() in ("thermal", "thermal_reactive"):
                        need_temp = True
                        break
        temp_c = float(self._get_thermal_temp(sensor_src)) if need_temp else 45.0

        za, zb, zp = compute_mode_zone_colors(mode, self._phase, c1, c2, temp_c=temp_c, thermal_bounds=t_bounds)

        audio_on = bool(st.get("audio_reactive_enabled", False) or mode == "audio_reactive")
        if audio_on:
            m_a, m_b, m_p = self._get_audio_mults()
            peaks, aud_bass, beat_pulse = self._get_audio_spectrum()
            if beat_pulse > 0.02:
                surge_a = min(0.82, beat_pulse * 0.72)
                surge_b = min(0.85, beat_pulse * 0.78)
                za = lerp_rgb_oklab_int(za, c2, surge_a)
                zb = lerp_rgb_oklab_int(zb, (255, 255, 255) if beat_pulse > 0.65 else c1, surge_b)
                zp = lerp_rgb_oklab_int(zp, c2, min(0.90, beat_pulse * 0.85))
        else:
            m_a, m_b, m_p = (1.0, 1.0, 1.0)
            peaks, aud_bass, beat_pulse = ([0.0] * 16, 0.0, 0.0)

        def _scale(rgb: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
            return (
                clamp_u8(rgb[0] * factor),
                clamp_u8(rgb[1] * factor),
                clamp_u8(rgb[2] * factor),
            )

        scaled_zones = {
            "zone_a": _scale(za, bright * m_a),
            "zone_b": _scale(zb, bright * m_b),
            "peripheral": _scale(zp, bright * m_p),
        }
        self.live_zone_colors = dict(scaled_zones)

        target = str(st.get("target_device") or "all").lower()
        for dev in self._get_devices():
            ov = normalize_device_override(overrides.get(dev.id), dev.default_zone)
            if not ov["enabled"] or ov["zone"] == "excluded":
                self.device_live_colors[dev.id] = (0, 0, 0)
                continue
            if not self._matches_target(dev, target):
                continue

            cap = max(0.0, min(1.0, float(ov["brightness_scale"]) / 100.0))
            if ov["follow_preset"]:
                base_rgb = scaled_zones.get(ov["zone"], scaled_zones["zone_a"])
                dev_rgb = _scale(base_rgb, cap)
                eff_mode = mode
                eff_c1, eff_c2 = c1, c2
                eff_phase = self._phase
                eff_mult = m_p if ov["zone"] == "peripheral" else (m_b if ov["zone"] == "zone_b" else m_a)
                eff_bright = bright * cap * eff_mult
                dev_audio_active = audio_on
                eff_raw_bright = bright * cap
            else:
                d_c1 = (ov["color"]["r"], ov["color"]["g"], ov["color"]["b"])
                d_c2 = (ov["secondary_color"]["r"], ov["secondary_color"]["g"], ov["secondary_color"]["b"])
                d_speed_mult = 0.25 + (float(ov["speed"]) / 100.0) * 1.90
                eff_phase = now * d_speed_mult
                d_za, _, _ = compute_mode_zone_colors(
                    ov["mode"], eff_phase, d_c1, d_c2, temp_c=temp_c, thermal_bounds=t_bounds
                )
                d_bright = max(0.0, min(1.0, float(ov["brightness"]) / 100.0)) * bright * cap
                dev_audio_active = (ov["mode"] == "audio_reactive")
                if dev_audio_active:
                    d_za = lerp_rgb_oklab_int(d_za, d_c2, min(0.85, beat_pulse * 0.78)) if beat_pulse > 0.02 else d_za
                    dev_rgb = _scale(d_za, d_bright * m_a)
                else:
                    dev_rgb = _scale(d_za, d_bright)
                eff_mode = ov["mode"]
                eff_c1, eff_c2 = d_c1, d_c2
                eff_bright = d_bright
                eff_raw_bright = d_bright

            self.device_live_colors[dev.id] = dev_rgb
            out_rgb = remap_rgb(*dev_rgb, order=ov["channel_order"])

            if dev.id == "steelseries_keyboard":
                if dev_audio_active:
                    bmp = SteelSeriesMatrixMapper.build_audio_spectrum_bitmap(
                        peaks,
                        *eff_c1,
                        sec_r=eff_c2[0],
                        sec_g=eff_c2[1],
                        sec_b=eff_c2[2],
                        bass=aud_bass,
                        beat_pulse=beat_pulse,
                        brightness_scale=eff_raw_bright,
                    )
                    if ov["channel_order"] != "RGB":
                        bmp = [list(remap_rgb(px[0], px[1], px[2], order=ov["channel_order"])) for px in bmp]
                elif ov["follow_preset"] and eff_mode in JJK_PRESETS or eff_mode in (
                    "unlimited_void", "malevolent_shrine", "hollow_purple", "black_flash",
                    "domain_clash", "divergent_fist", "chimera_shadow", "idle_death_gamble",
                    "frieren_zoltraak", "frieren_barrier", "frieren_flowers", "frieren_stealth",
                    "demon_sun", "demon_water", "demon_thunder", "demon_beast",
                    "ba_radiance", "ba_sanguinary", "ba_black_rage", "ba_red_thirst",
                    "ba_mephiston", "ba_wrath",
                    "plasma_surge", "void_rift", "crimson_slash", "aurora_bloom", "thunder_arc",
                    "rainbow", "breathing",
                ):
                    bmp = SteelSeriesMatrixMapper.build_spatial_bitmap(
                        *eff_c1,
                        sec_r=eff_c2[0],
                        sec_g=eff_c2[1],
                        sec_b=eff_c2[2],
                        mode=eff_mode,
                        phase=eff_phase,
                        brightness_scale=eff_bright,
                    )
                    if ov["channel_order"] != "RGB":
                        bmp = [list(remap_rgb(px[0], px[1], px[2], order=ov["channel_order"])) for px in bmp]
                else:
                    bmp = SteelSeriesMatrixMapper.build_uniform_bitmap(*out_rgb)
                self._dispatch_kb(out_rgb, bmp)
            elif dev.id == "steelseries_mouse":
                self._dispatch_mouse(out_rgb)
            else:
                prev = self._last_sent_device_rgb.get(dev.id)
                cur = (out_rgb[0], out_rgb[1], out_rgb[2], ov["openrgb_mode"])
                if prev != cur:
                    self._last_sent_device_rgb[dev.id] = cur
                    self._apply_device(dev, out_rgb, ov["openrgb_mode"])

    def _run_loop(self):
        interval = 1.0 / 36.0
        while not self._stop:
            t0 = time.perf_counter()
            try:
                self.step_once()
            except Exception:
                pass
            elapsed = time.perf_counter() - t0
            wait_s = max(0.004, interval - elapsed)
            self._wake_event.wait(timeout=wait_s)
            self._wake_event.clear()

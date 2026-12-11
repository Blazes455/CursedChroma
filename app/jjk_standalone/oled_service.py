"""OLED 128x40 streaming worker, cut-in bursts, Hakari 777 spin, and live preview buffer."""

from __future__ import annotations

import random
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from app.jjk_standalone.oled_renderer import (
    render_oled_action_frame,
    render_oled_domain_seal,
    render_oled_eq_bars,
    render_oled_rig_telemetry,
    render_oled_slot_reel,
)
from app.jjk_standalone.presets import JJK_PRESETS

VALID_OLED_MODES = ("domain_seal", "action_anim", "graphic_eq", "telemetry")


class OledService:
    """Renders 1-bit 128x40 OLED frames and dispatches them cleanly to hardware & Qt preview."""

    def __init__(
        self,
        get_state_fn: Callable[[], Dict[str, Any]],
        stream_bitmap_fn: Callable[[List[int], bool, Optional[float]], bool],
        get_telemetry_fn: Callable[[float], Dict[str, Any]],
        get_idle_seconds_fn: Callable[[], float],
        on_jackpot_fn: Optional[Callable[[], None]] = None,
    ):
        self._get_state = get_state_fn
        self._stream_bitmap = stream_bitmap_fn
        self._get_telemetry = get_telemetry_fn
        self._get_idle_seconds = get_idle_seconds_fn
        self._on_jackpot = on_jackpot_fn

        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = False
        self._thread: Optional[threading.Thread] = None

        self.oled_mode: str = "domain_seal"
        self.last_oled_bitmap: Optional[List[int]] = None
        self.oled_live_fps: float = 0.0
        self.oled_idle_throttled: bool = False
        self.idle_throttle_threshold_sec: float = 300.0

        self._oled_anim_start: float = time.perf_counter()
        self._oled_cutin_active: bool = False
        self._temp_anim_until: float = 0.0
        self._temp_anim_preset: str = ""
        self._slot_spinning: bool = False

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop = False
        try:
            self.push_current_oled_once()
        except Exception:
            pass
        self._thread = threading.Thread(target=self._worker_loop, daemon=True, name="JJKOLEDWorker")
        self._thread.start()

    def stop(self):
        self._stop = True
        self._wake.set()

    def wake(self):
        self._wake.set()

    def render_seal_bitmap(self, preset_id: str, fallback_preset: str = "unlimited_void", pulse_on: bool = True) -> Optional[List[int]]:
        preset = JJK_PRESETS.get(preset_id) or JJK_PRESETS.get(fallback_preset)
        if not preset:
            return None
        title = preset.get("name", "DOMAIN SEAL")
        char = preset.get("oled_subtitle") or preset.get("character", "").split("•")[0].strip()
        badge = preset.get("oled_badge") or preset.get("badge", "")
        kanji = preset.get("kanji", "")
        pid = preset.get("id", preset_id)
        return render_oled_domain_seal(title, char, badge, kanji, preset_id=pid, pulse_on=pulse_on)

    def push_current_oled_once(self):
        st = self._get_state()
        active = str(st.get("active_preset") or "unlimited_void")
        last_named = str(st.get("last_named_preset") or "unlimited_void")
        mode = self.oled_mode
        if mode == "domain_seal":
            packed = self.render_seal_bitmap(active, last_named, pulse_on=True)
            if packed:
                self.last_oled_bitmap = packed
        elif mode == "action_anim":
            target_pid = active if active in JJK_PRESETS else last_named
            t_local = max(0.0, time.perf_counter() - self._oled_anim_start)
            self.last_oled_bitmap = render_oled_action_frame(
                target_pid, t_local, include_cutin=self._oled_cutin_active
            )
        elif mode == "telemetry":
            self.last_oled_bitmap = render_oled_rig_telemetry(
                self._get_telemetry(0.5), time.perf_counter()
            )
        elif mode == "graphic_eq":
            label = JJK_PRESETS.get(active, {}).get("name", "AUDIO SYNC")
            self.last_oled_bitmap = render_oled_eq_bars([0.0] * 16, label=label, t=time.perf_counter())
        self._wake.set()

    def trigger_preset_action_anim(
        self,
        preset_id: str,
        last_named_preset: str = "unlimited_void",
        duration: float = 4.5,
        persistent: bool = False,
    ):
        resolved = preset_id if preset_id in JJK_PRESETS else last_named_preset
        with self._lock:
            self._oled_anim_start = time.perf_counter()
            self._oled_cutin_active = True
            if persistent:
                self.oled_mode = "action_anim"
                self._temp_anim_until = 0.0
                self._temp_anim_preset = ""
            else:
                self._temp_anim_preset = resolved
                self._temp_anim_until = time.perf_counter() + duration
        self.push_current_oled_once()

    def trigger_hakari_slot_roll(self, on_jackpot: Optional[Callable[[], None]] = None):
        def _spin():
            self._slot_spinning = True
            try:
                for f in range(28):
                    if self._stop:
                        break
                    r1 = 7 if f >= 14 else random.randint(1, 9)
                    r2 = 7 if f >= 20 else random.randint(1, 9)
                    r3 = 7 if f >= 27 else random.randint(1, 9)
                    packed = render_oled_slot_reel(r1, r2, r3, is_jackpot=(f >= 27), t=f * 0.09)
                    self.last_oled_bitmap = packed
                    self._stream_bitmap(packed, False, None)
                    time.sleep(0.09)

                for _ in range(4):
                    if self._stop:
                        break
                    b1 = render_oled_slot_reel(7, 7, 7, is_jackpot=True)
                    self.last_oled_bitmap = b1
                    self._stream_bitmap(b1, True, None)
                    time.sleep(0.22)
                    b2 = render_oled_slot_reel(7, 7, 7, is_jackpot=False)
                    self.last_oled_bitmap = b2
                    self._stream_bitmap(b2, True, None)
                    time.sleep(0.22)

                b_end = render_oled_slot_reel(7, 7, 7, is_jackpot=True)
                self.last_oled_bitmap = b_end
                self._stream_bitmap(b_end, True, None)

                cb = on_jackpot or self._on_jackpot
                if cb:
                    cb()
                time.sleep(2.2)
            finally:
                self._slot_spinning = False
                self.push_current_oled_once()

        threading.Thread(target=_spin, daemon=True, name="HakariSlotSpin").start()

    def _worker_loop(self):
        eq_engine = None
        try:
            from app.backend.audio_reactive import audio_reactive
            eq_engine = audio_reactive
        except Exception:
            pass

        seal_pulse = True
        frame_timestamps: List[float] = []
        anim_phase_t = 0.0
        last_phase_wall = time.perf_counter()
        last_anim_start_seen = self._oled_anim_start

        while not self._stop:
            try:
                st = self._get_state()
                if self._slot_spinning or not st.get("power", True):
                    self.oled_live_fps = 0.0
                    self._wake.wait(timeout=0.15)
                    self._wake.clear()
                    last_phase_wall = time.perf_counter()
                    continue

                frame_start = time.perf_counter()
                if self._oled_anim_start != last_anim_start_seen:
                    last_anim_start_seen = self._oled_anim_start
                    anim_phase_t = 0.0
                    last_phase_wall = frame_start

                wall_dt = min(0.12, max(0.0, frame_start - last_phase_wall))
                last_phase_wall = frame_start
                speed = float(st.get("speed", 48))
                anim_phase_t += wall_dt * (0.55 + (speed / 100.0) * 0.90)

                idle_sec = self._get_idle_seconds()
                is_idle = idle_sec >= self.idle_throttle_threshold_sec
                self.oled_idle_throttled = is_idle

                active_preset = str(st.get("active_preset") or "unlimited_void")
                last_named = str(st.get("last_named_preset") or "unlimited_void")

                if frame_start < self._temp_anim_until and self._temp_anim_preset:
                    packed = render_oled_action_frame(
                        self._temp_anim_preset, anim_phase_t, include_cutin=True
                    )
                    self.last_oled_bitmap = packed
                    self._stream_bitmap(packed, False, None)
                    interval = 0.083
                else:
                    mode = self.oled_mode
                    if mode == "domain_seal":
                        seal_pulse = not seal_pulse
                        packed = self.render_seal_bitmap(active_preset, last_named, pulse_on=seal_pulse)
                        if packed:
                            self.last_oled_bitmap = packed
                            self._stream_bitmap(packed, False, None)
                        interval = 0.50
                    elif mode == "graphic_eq":
                        if eq_engine and not eq_engine.running:
                            eq_engine.start()
                        label = JJK_PRESETS.get(active_preset, {}).get("name", "AUDIO SYNC")
                        peaks = eq_engine.get_peaks() if eq_engine else [0.0] * 16
                        packed = render_oled_eq_bars(peaks, label=label, t=anim_phase_t)
                        self.last_oled_bitmap = packed
                        self._stream_bitmap(packed, False, None)
                        interval = 0.083
                    elif mode == "action_anim":
                        target_pid = active_preset if active_preset in JJK_PRESETS else last_named
                        packed = render_oled_action_frame(
                            target_pid, anim_phase_t, include_cutin=self._oled_cutin_active
                        )
                        if anim_phase_t >= 0.95:
                            self._oled_cutin_active = False
                        self.last_oled_bitmap = packed
                        self._stream_bitmap(packed, False, None)
                        interval = 0.083
                    elif mode == "telemetry":
                        stats = self._get_telemetry(0.75)
                        packed = render_oled_rig_telemetry(stats, t=anim_phase_t)
                        self.last_oled_bitmap = packed
                        self._stream_bitmap(packed, False, None)
                        interval = 0.80
                    else:
                        self.oled_mode = "action_anim"
                        interval = 0.083

                if is_idle:
                    interval = max(interval, 1.0)

                now_after = time.perf_counter()
                frame_timestamps.append(now_after)
                cutoff = now_after - 1.0
                while frame_timestamps and frame_timestamps[0] < cutoff:
                    frame_timestamps.pop(0)
                if len(frame_timestamps) >= 2:
                    span = max(0.25, now_after - frame_timestamps[0])
                    self.oled_live_fps = round((len(frame_timestamps) - 1) / span, 1)
                else:
                    self.oled_live_fps = round(float(len(frame_timestamps)), 1)

                wait_s = max(0.005, (frame_start + interval) - now_after)
                self._wake.wait(timeout=wait_s)
                self._wake.clear()
            except Exception:
                time.sleep(0.20)

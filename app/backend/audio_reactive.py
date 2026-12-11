"""
WASAPI Loopback & Real-Time FFT Audio Reactive Engine for CursedChroma.

Captures system audio via PyAudioWPatch WASAPI loopback with automatic
paFloat32 / paInt16 format negotiation, virtual mixer silence fallback,
2048-sample Hann-windowed FFT, Adaptive Gain Control (AGC), and transient
beat onset detection.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

try:
    import pyaudiowpatch as pyaudio  # type: ignore
    HAS_PYAUDIO = True
except Exception:
    pyaudio = None
    HAS_PYAUDIO = False


class AudioReactiveEngine:
    """Real-time WASAPI loopback FFT analyzer driving 16-band spectrum, beat pulse, and RGB hardware scaling."""

    FFT_SIZE = 2048

    def __init__(self, mock_mode: bool = False):
        self.mock_mode = mock_mode
        self.running = False
        self.device_id: str = "default"
        self.sensitivity: float = 1.0
        self.decay: float = 0.84

        self.bass: float = 0.0
        self.mid: float = 0.0
        self.high: float = 0.0
        self.beat_pulse: float = 0.0
        self.peaks: List[float] = [0.0] * 16

        self._lock = threading.RLock()
        self._pa: Any = None
        self._stream: Any = None
        self._thread: Optional[threading.Thread] = None
        self._watchdog_thread: Optional[threading.Thread] = None

        self._sample_rate: int = 48000
        self._channels: int = 2
        self._sample_format: str = "float32"
        self._ring_buf = np.zeros(self.FFT_SIZE, dtype=np.float32)

        # Adaptive Gain Control, Beat Detection & Silence Decay state
        now_t = time.perf_counter()
        self._agc_peak: float = 0.12
        self._bass_avg: float = 0.05
        self._last_peak_decay_t: float = now_t
        self._last_packet_t: float = 0.0
        self._last_decay_t: float = now_t
        self._last_nonzero_t: float = now_t

        # Runtime diagnostics & automatic virtual-device rescue
        self._active_device_name: str = "System Default Loopback"
        self._active_device_index: Optional[int] = None
        self._last_error: str = ""
        self._last_rms: float = 0.0
        self._signal_active: bool = False
        self._silent_streak: int = 0
        self._last_rescue_probe_t: float = 0.0
        self._callback_count: int = 0
        self._open_attempt_id: int = 0

    def configure(self, device_id: Optional[str] = None, sensitivity: Optional[float] = None, decay: Optional[float] = None):
        with self._lock:
            changed_device = False
            if device_id is not None and str(device_id) != self.device_id:
                self.device_id = str(device_id) or "default"
                changed_device = True
            if sensitivity is not None:
                self.sensitivity = max(0.25, min(4.0, float(sensitivity)))
            if decay is not None:
                self.decay = max(0.50, min(0.95, float(decay)))
            was_running = self.running
        if changed_device and was_running:
            self.stop()
            self.start()

    def list_loopback_devices(self) -> List[Dict[str, Any]]:
        devices: List[Dict[str, Any]] = [
            {
                "id": "default",
                "name": "System Default Audio Output (Auto Loopback)",
                "channels": 2,
                "sample_rate": 48000,
                "is_default": True,
            }
        ]
        if self.mock_mode or not HAS_PYAUDIO:
            devices.append(
                {
                    "id": "loopback_0",
                    "name": "Virtual Studio Speakers (Loopback)",
                    "channels": 2,
                    "sample_rate": 48000,
                    "is_default": False,
                }
            )
            return devices

        p = None
        try:
            p = pyaudio.PyAudio()
            wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_out_idx = int(wasapi.get("defaultOutputDevice", -1))
            default_name = ""
            if default_out_idx >= 0:
                default_name = str(p.get_device_info_by_index(default_out_idx).get("name", ""))

            for dev in p.get_device_info_generator():
                if not dev.get("isLoopbackDevice"):
                    continue
                idx = dev.get("index")
                name = str(dev.get("name", f"Loopback {idx}"))
                devices.append(
                    {
                        "id": f"loopback_{idx}",
                        "index": idx,
                        "name": name,
                        "channels": int(dev.get("maxInputChannels", 2) or 2),
                        "sample_rate": int(dev.get("defaultSampleRate", 48000) or 48000),
                        "is_default": bool(default_name and default_name in name),
                    }
                )
        except Exception as e:
            logger.debug("Loopback device enumeration fallback: %s", e)
        finally:
            if p is not None:
                try:
                    p.terminate()
                except Exception:
                    pass
        return devices

    def start(self):
        with self._lock:
            if self.running:
                return
            now = time.perf_counter()
            self.running = True
            self._last_error = ""
            self._silent_streak = 0
            self._signal_active = False
            self._callback_count = 0
            self._last_packet_t = now
            self._last_decay_t = now
            self._last_nonzero_t = now
            self._ring_buf.fill(0.0)

        if self.mock_mode or not HAS_PYAUDIO:
            with self._lock:
                self._active_device_name = "Simulated Spectrum" if self.mock_mode else "Fallback Spectrum (PyAudio missing)"
            self._thread = threading.Thread(target=self._run_mock_loop, daemon=True, name="JJKAudioReactiveMock")
            self._thread.start()
            return

        try:
            self._pa = pyaudio.PyAudio()
            if not self._open_loopback_stream():
                raise RuntimeError("No WASAPI loopback device available")
            self._watchdog_thread = threading.Thread(target=self._watchdog_loop, daemon=True, name="JJKAudioWatchdog")
            self._watchdog_thread.start()
        except Exception as e:
            logger.warning("AudioReactive hardware init failed (%s); falling back cleanly.", e)
            with self._lock:
                self._last_error = str(e)
            self._cleanup_stream()
            # Keep running gracefully in mock/fallback mode so Sync button remains alive visually
            self._thread = threading.Thread(target=self._run_mock_loop, daemon=True, name="JJKAudioReactiveFallback")
            self._thread.start()

    def stop(self):
        with self._lock:
            self.running = False
        self._cleanup_stream()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.5)
        self._thread = None
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=0.6)
        self._watchdog_thread = None
        with self._lock:
            self.bass = 0.0
            self.mid = 0.0
            self.high = 0.0
            self.beat_pulse = 0.0
            self.peaks = [0.0] * 16
            self._signal_active = False
            self._last_rms = 0.0

    def _cleanup_stream(self):
        stream = self._stream
        pa = self._pa
        self._stream = None
        self._pa = None
        if stream is not None:
            try:
                stream.stop_stream()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                pass

    def _resolve_candidate_loopbacks(self) -> List[Dict[str, Any]]:
        """Resolves ordered candidate WASAPI loopback dicts: requested target first, then default & peers."""
        if self._pa is None:
            return []
        loopbacks: List[Dict[str, Any]] = []
        default_lb: Optional[Dict[str, Any]] = None

        try:
            wasapi = self._pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            def_out = self._pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
            if def_out.get("isLoopbackDevice"):
                default_lb = def_out
            else:
                for lb in self._pa.get_device_info_generator():
                    if lb.get("isLoopbackDevice") and def_out.get("name", "") in lb.get("name", ""):
                        default_lb = lb
                        break
        except Exception:
            pass

        for lb in self._pa.get_device_info_generator():
            if lb.get("isLoopbackDevice"):
                loopbacks.append(lb)

        ordered: List[Dict[str, Any]] = []
        seen = set()

        def _add(item: Optional[Dict[str, Any]]):
            if item is not None:
                idx = item.get("index")
                if idx not in seen:
                    seen.add(idx)
                    ordered.append(item)

        if self.device_id and self.device_id != "default":
            wanted = None
            if self.device_id.startswith("loopback_"):
                try:
                    w_idx = int(self.device_id.split("_", 1)[1])
                    wanted = next((d for d in loopbacks if d.get("index") == w_idx), None)
                except Exception:
                    wanted = None
            if wanted is None:
                wanted = next((d for d in loopbacks if self.device_id.lower() in str(d.get("name", "")).lower()), None)
            _add(wanted)

        _add(default_lb)
        for d in loopbacks:
            _add(d)
        return ordered

    def _try_open_device(self, target_dev: Dict[str, Any]) -> bool:
        if self._pa is None:
            return False
        dev_idx = int(target_dev["index"])
        max_ch = int(target_dev.get("maxInputChannels", 2) or 2)
        sr = int(target_dev.get("defaultSampleRate", 48000) or 48000)
        ch_candidates = [max_ch, 2, 1] if max_ch > 2 else ([max_ch, 1] if max_ch == 2 else [1, 2])
        seen_ch: List[int] = []
        for ch in ch_candidates:
            if ch >= 1 and ch not in seen_ch:
                seen_ch.append(ch)

        fmt_candidates = [
            ("float32", pyaudio.paFloat32),
            ("int16", pyaudio.paInt16),
        ]
        sr_candidates = [sr, 48000, 44100]
        seen_sr: List[int] = []
        for rate in sr_candidates:
            if rate > 0 and rate not in seen_sr:
                seen_sr.append(rate)

        for rate in seen_sr:
            for ch in seen_ch:
                for fmt_name, fmt_const in fmt_candidates:
                    try:
                        self._sample_rate = rate
                        self._channels = ch
                        self._sample_format = fmt_name
                        stream = self._pa.open(
                            format=fmt_const,
                            channels=ch,
                            rate=rate,
                            input=True,
                            input_device_index=dev_idx,
                            frames_per_buffer=512,
                            stream_callback=self._callback,
                        )
                        self._stream = stream
                        self._active_device_name = str(target_dev.get("name") or f"Loopback {dev_idx}")
                        self._active_device_index = dev_idx
                        self._last_error = ""
                        self._silent_streak = 0
                        stream.start_stream()
                        return True
                    except Exception:
                        continue
        return False

    def _open_loopback_stream(self) -> bool:
        candidates = self._resolve_candidate_loopbacks()
        for dev in candidates:
            if self._try_open_device(dev):
                return True
        return False

    def _probe_active_loopback_rescue(self):
        """When default loopback is silent/stalled (e.g. SteelSeries Sonar virtual routing), non-blockingly probe peers."""
        if self._pa is None or self.device_id != "default":
            return
        now = time.perf_counter()
        if (now - self._last_rescue_probe_t) < 4.5:
            return
        self._last_rescue_probe_t = now

        def _worker():
            pa = None
            best_dev: Optional[Dict[str, Any]] = None
            best_rms = 0.0
            try:
                pa = pyaudio.PyAudio()
                cur_idx = self._active_device_index
                for dev in pa.get_device_info_generator():
                    if not self.running:
                        break
                    if not dev.get("isLoopbackDevice"):
                        continue
                    idx = dev.get("index")
                    if idx == cur_idx:
                        continue
                    ch = max(1, min(2, int(dev.get("maxInputChannels", 2) or 2)))
                    sr = int(dev.get("defaultSampleRate", 48000) or 48000)
                    for fmt_name, fmt_const in (("int16", pyaudio.paInt16), ("float32", pyaudio.paFloat32)):
                        s = None
                        acc = [0.0, 0]  # [sum_sq, count]
                        try:
                            def _probe_cb(in_data, _frames, _ti, _st, _fmt=fmt_name, _acc=acc):
                                try:
                                    if _fmt == "int16":
                                        arr = np.frombuffer(in_data, dtype=np.int16).astype(np.float32) / 32768.0
                                    else:
                                        arr = np.frombuffer(in_data, dtype=np.float32)
                                    if arr.size:
                                        _acc[0] += float(np.sum(np.square(arr)))
                                        _acc[1] += int(arr.size)
                                except Exception:
                                    pass
                                return (None, pyaudio.paContinue)

                            s = pa.open(
                                format=fmt_const,
                                channels=ch,
                                rate=sr,
                                input=True,
                                input_device_index=int(idx),
                                frames_per_buffer=512,
                                stream_callback=_probe_cb,
                            )
                            s.start_stream()
                            time.sleep(0.12)
                            rms = math.sqrt(acc[0] / acc[1]) if acc[1] > 0 else 0.0
                            if rms > max(best_rms, 0.002):
                                best_rms = rms
                                best_dev = dict(dev)
                            break
                        except Exception:
                            continue
                        finally:
                            if s is not None:
                                try:
                                    s.stop_stream()
                                except Exception:
                                    pass
                                try:
                                    s.close()
                                except Exception:
                                    pass
            except Exception as exc:
                logger.debug("AudioReactive rescue probe error: %s", exc)
            finally:
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
                    pa = None

            if best_dev is not None and self.running:
                with self._lock:
                    cur_stream = self._stream
                    self._stream = None
                if cur_stream is not None:
                    try:
                        cur_stream.stop_stream()
                    except Exception:
                        pass
                    try:
                        cur_stream.close()
                    except Exception:
                        pass
                with self._lock:
                    opened = bool(self.running and self._try_open_device(best_dev))
                    if opened:
                        ok_now = time.perf_counter()
                        self._last_nonzero_t = ok_now
                        self._last_packet_t = ok_now
                        self._last_decay_t = ok_now
                if opened:
                    logger.info(
                        "AudioReactive rescued silent default by switching to '%s' (rms=%.4f)",
                        best_dev.get("name"),
                        best_rms,
                    )

        threading.Thread(target=_worker, daemon=True, name="JJKAudioRescue").start()

    def _watchdog_loop(self):
        """Detects zero-callback virtual default endpoints (e.g. SteelSeries Sonar) and triggers rescue."""
        while self.running:
            time.sleep(0.5)
            if not self.running or self.mock_mode or not HAS_PYAUDIO:
                break
            with self._lock:
                elapsed_silent = time.perf_counter() - self._last_nonzero_t
                should_probe = (self.device_id == "default" and elapsed_silent > 2.2)
            if should_probe:
                self._probe_active_loopback_rescue()

    def _callback(self, in_data, frame_count, time_info, status):
        if not self.running:
            return (None, pyaudio.paComplete)
        try:
            if self._sample_format == "int16":
                samples = np.frombuffer(in_data, dtype=np.int16).astype(np.float32) / 32768.0
            else:
                samples = np.frombuffer(in_data, dtype=np.float32)
            self.process_pcm_chunk(samples, sample_rate=self._sample_rate, channels=self._channels)
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
        return (None, pyaudio.paContinue)

    def process_pcm_chunk(
        self,
        samples: np.ndarray,
        sample_rate: int = 48000,
        channels: int = 1,
    ) -> Tuple[float, float, float]:
        """Processes interleaved/mono float32 or int16 PCM samples into smoothed bands, 16-bar EQ, and beat pulse."""
        arr = np.asarray(samples)
        if arr.size == 0:
            return self.get_levels()

        if np.issubdtype(arr.dtype, np.integer):
            arr = arr.astype(np.float32) / 32768.0
        elif arr.dtype != np.float32:
            arr = arr.astype(np.float32)

        ch = max(1, int(channels or 1))
        if arr.ndim == 2:
            mono = np.mean(arr, axis=1)
        elif ch > 1 and arr.size >= ch:
            usable = (arr.size // ch) * ch
            mono = arr[:usable].reshape(-1, ch).mean(axis=1)
        else:
            mono = arr.reshape(-1)

        if mono.size == 0:
            return self.get_levels()

        rms = float(np.sqrt(np.mean(np.square(mono))))
        now = time.perf_counter()
        with self._lock:
            self._callback_count += 1
            self._last_rms = rms
            self._last_packet_t = now
            self._last_decay_t = now
            if mono.size >= self.FFT_SIZE:
                self._ring_buf = mono[-self.FFT_SIZE :].copy()
            else:
                shift = mono.size
                self._ring_buf = np.roll(self._ring_buf, -shift)
                self._ring_buf[-shift:] = mono
            buf_copy = self._ring_buf.copy()

            if rms < 1e-4:
                self._silent_streak += 1
            else:
                self._silent_streak = 0
                self._signal_active = True
                self._last_nonzero_t = now
            should_rescue = self._silent_streak >= 90 and not self.mock_mode and HAS_PYAUDIO

        if should_rescue and self.device_id == "default":
            self._probe_active_loopback_rescue()

        return self._analyze_fft_window(buf_copy, sample_rate=int(sample_rate or 48000))

    def _band_energy(
        self,
        freqs: np.ndarray,
        fft_mag: np.ndarray,
        lo: float,
        hi: float,
    ) -> float:
        mask = (freqs >= lo) & (freqs <= hi)
        if np.any(mask):
            vals = fft_mag[mask]
            if vals.size <= 3:
                return float(np.mean(vals))
            k = max(2, min(12, vals.size // 10))
            top_vals = np.partition(vals, -k)[-k:]
            return float(0.75 * np.mean(top_vals) + 0.25 * np.mean(vals))
        # Nearest non-DC bin fallback guarantees narrow low bands are never starved
        if len(freqs) > 1:
            center = 0.5 * (lo + hi)
            idx = int(np.argmin(np.abs(freqs[1:] - center))) + 1
            return float(fft_mag[idx])
        return 0.0

    def _analyze_fft_window(self, window_buf: np.ndarray, sample_rate: int) -> Tuple[float, float, float]:
        n = len(window_buf)
        if n < 32:
            return self.get_levels()

        win = np.hanning(n).astype(np.float32)
        windowed = window_buf * win
        # Scale FFT magnitude invariant to FFT size & Hann coherent gain (~0.5)
        fft_mag = np.abs(np.fft.rfft(windowed)) * (2.0 / max(1.0, float(n) * 0.5))
        freqs = np.fft.rfftfreq(n, d=1.0 / max(8000, int(sample_rate)))

        raw_b = self._band_energy(freqs, fft_mag, 25.0, 190.0)
        raw_m = self._band_energy(freqs, fft_mag, 190.0, 2200.0)
        raw_h = self._band_energy(freqs, fft_mag, 2200.0, 12000.0)

        # Log-compressed perceptual band response + Adaptive Gain Control
        comp_b = math.log1p(raw_b * 18.0) / 3.2
        comp_m = math.log1p(raw_m * 28.0) / 3.2
        comp_h = math.log1p(raw_h * 45.0) / 3.2

        # 16 quasi-logarithmic spectrum bins from 40 Hz to 14 kHz
        band_edges = np.geomspace(40.0, min(14000.0, sample_rate * 0.48), 17)
        raw_16: List[float] = []
        for idx in range(16):
            val = self._band_energy(freqs, fft_mag, float(band_edges[idx]), float(band_edges[idx + 1]))
            # Mild treble compensation so highs match perceptual loudness of bass
            slope_gain = 18.0 + idx * 2.2
            raw_16.append(math.log1p(val * slope_gain) / 3.2)

        with self._lock:
            inst_peak = max(comp_b, comp_m, comp_h, max(raw_16) if raw_16 else 0.0)
            # Fast attack / very slow release AGC so soft system volume still drives strong colors
            if inst_peak > self._agc_peak:
                self._agc_peak = self._agc_peak * 0.70 + inst_peak * 0.30
            else:
                self._agc_peak = max(0.08, self._agc_peak * 0.996)

            agc_norm = (self.sensitivity / max(0.08, self._agc_peak)) * 0.85
            tb = max(0.0, min(1.0, comp_b * agc_norm))
            tm = max(0.0, min(1.0, comp_m * agc_norm))
            th = max(0.0, min(1.0, comp_h * agc_norm))

            # Fast punchy attack, tunable release
            attack = 0.72
            rel = self.decay
            self.bass = tb * attack + self.bass * (1.0 - attack) if tb > self.bass else tb * (1.0 - rel) + self.bass * rel
            self.mid = tm * attack + self.mid * (1.0 - attack) if tm > self.mid else tm * (1.0 - rel) + self.mid * rel
            self.high = th * attack + self.high * (1.0 - attack) if th > self.high else th * (1.0 - rel) + self.high * rel

            # Transient beat onset detection on bass energy
            if tb > (self._bass_avg * 1.32 + 0.08):
                onset_strength = min(1.0, 0.45 + (tb - self._bass_avg) * 2.2)
                self.beat_pulse = max(self.beat_pulse, onset_strength)
            else:
                self.beat_pulse *= 0.80
                if self.beat_pulse < 0.01:
                    self.beat_pulse = 0.0
            self._bass_avg = self._bass_avg * 0.90 + tb * 0.10

            for idx in range(16):
                val = max(0.0, min(1.0, raw_16[idx] * agc_norm))
                if val > self.peaks[idx]:
                    self.peaks[idx] = val * 0.78 + self.peaks[idx] * 0.22
                else:
                    self.peaks[idx] = max(0.0, val * 0.24 + self.peaks[idx] * 0.76)

            return (self.bass, self.mid, self.high)

    def _run_mock_loop(self):
        t = 0.0
        while self.running:
            t += 0.05
            # Synthesize convincing simulated musical beat & spectrum motion
            beat = max(0.0, math.sin(t * 6.2)) ** 6
            tb = max(0.0, min(1.0, (0.20 + beat * 0.75) * self.sensitivity))
            tm = max(0.0, min(1.0, (0.35 + 0.35 * math.sin(t * 3.4) ** 2) * self.sensitivity))
            th = max(0.0, min(1.0, (0.25 + 0.45 * math.sin(t * 7.8) ** 2) * self.sensitivity))
            with self._lock:
                self.bass = tb * 0.65 + self.bass * 0.35
                self.mid = tm * 0.55 + self.mid * 0.45
                self.high = th * 0.60 + self.high * 0.40
                self.beat_pulse = max(beat, self.beat_pulse * 0.82)
                self._signal_active = True
                for i in range(16):
                    band_val = 0.25 + 0.65 * abs(math.sin(t * 4.5 + i * 0.45))
                    self.peaks[i] = max(0.0, min(1.0, band_val * self.sensitivity))
            time.sleep(0.03)

    def _apply_silence_decay_locked(self):
        """Glides spectrum & beat down smoothly when live loopback stream goes idle/paused (>140ms without packets)."""
        now = time.perf_counter()
        if not self.running or self.mock_mode:
            self._last_decay_t = now
            return
        if self._last_packet_t <= 0.0 or (now - self._last_packet_t) <= 0.14:
            self._last_decay_t = now
            return
        dt = max(0.0, now - self._last_decay_t)
        if dt < 0.01:
            return
        factor = 0.85 ** (dt / 0.03)
        self.bass = 0.0 if (self.bass * factor) < 0.005 else (self.bass * factor)
        self.mid = 0.0 if (self.mid * factor) < 0.005 else (self.mid * factor)
        self.high = 0.0 if (self.high * factor) < 0.005 else (self.high * factor)
        self.beat_pulse = 0.0 if (self.beat_pulse * factor) < 0.005 else (self.beat_pulse * factor)
        self.peaks = [0.0 if (v * factor) < 0.005 else (v * factor) for v in self.peaks]
        if self.bass == 0.0 and self.mid == 0.0 and self.high == 0.0:
            self._signal_active = False
        self._last_decay_t = now

    def get_levels(self) -> Tuple[float, float, float]:
        with self._lock:
            self._apply_silence_decay_locked()
            return (self.bass, self.mid, self.high)

    def get_peaks(self) -> List[float]:
        with self._lock:
            self._apply_silence_decay_locked()
            return list(self.peaks)

    def get_beat_pulse(self) -> float:
        with self._lock:
            self._apply_silence_decay_locked()
            return float(self.beat_pulse)

    def get_hardware_multipliers(self) -> Tuple[float, float, float]:
        """Wide dynamic brightness/energy envelope multipliers for zone_a, zone_b, peripheral."""
        with self._lock:
            self._apply_silence_decay_locked()
            b, m, h, beat = self.bass, self.mid, self.high, self.beat_pulse
        # Wide dynamic modulation (0.14 .. 1.0) so LEDs breathe & pulse visibly to music
        m_a = max(0.14, min(1.0, 0.14 + max(b * 0.78, beat * 0.86)))
        m_b = max(0.14, min(1.0, 0.14 + (m * 0.72 + b * 0.24)))
        m_p = max(0.14, min(1.0, 0.14 + max(h * 0.76, beat * 0.68)))
        return (m_a, m_b, m_p)

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            self._apply_silence_decay_locked()
            return {
                "running": bool(self.running),
                "mock_mode": bool(self.mock_mode),
                "device_id": self.device_id,
                "device_name": self._active_device_name,
                "signal_active": bool(self._signal_active),
                "rms": float(self._last_rms),
                "bass": float(self.bass),
                "mid": float(self.mid),
                "high": float(self.high),
                "beat_pulse": float(self.beat_pulse),
                "peaks": list(self.peaks),
                "last_error": self._last_error,
                "callbacks": int(self._callback_count),
            }

    def generate_oled_eq_frame(self, label: str = "AUDIO SYNC") -> List[int]:
        """Generates a crisp 640-byte 1-bit OLED graphic equalizer frame from live 16 bands."""
        from app.jjk_standalone.oled_renderer import render_oled_eq_bars

        with self._lock:
            self._apply_silence_decay_locked()
            cur_peaks = list(self.peaks)
        return render_oled_eq_bars(cur_peaks, label=label, t=time.perf_counter())


audio_reactive = AudioReactiveEngine()

"""
CursedChroma WASAPI Loopback Audio Reactive DSP Engine.

Captures desktop audio via WASAPI loopback (or a simulated 124 BPM synth signal under --mock),
computes real-time Hann-windowed FFT 3-band energies (Bass / Mid / High) and 16-band log EQ
peaks for the OLED graphic equalizer.
"""

import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    np = None
    HAS_NUMPY = False

try:
    import pyaudiowpatch as pyaudio
    HAS_PYAUDIO = True
except ImportError:
    pyaudio = None
    HAS_PYAUDIO = False


class AudioReactiveEngine:
    """Low-latency, non-blocking WASAPI loopback audio reactive DSP engine."""

    def __init__(
        self,
        buffer_size: int = 512,
        device_id: str = "default",
        sensitivity: float = 1.0,
        decay: float = 0.86,
        mock_mode: bool = False,
    ):
        self.buffer_size = buffer_size
        self.device_id = str(device_id or "default")
        self.sensitivity = max(0.2, min(4.0, float(sensitivity)))
        self.decay = max(0.5, min(0.96, float(decay)))
        self.mock_mode = bool(mock_mode)

        self.enabled = False
        self.running = False

        self.bass = 0.0
        self.mid = 0.0
        self.high = 0.0
        self.rms = 0.0
        self.peaks = [0.0] * 16

        self.attack = 0.95
        self._pa: Optional[Any] = None
        self._stream: Optional[Any] = None
        self._mock_thread: Optional[threading.Thread] = None
        self._stop_mock = threading.Event()
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()

        self._sample_rate = 48000
        self._channels = 2
        if HAS_NUMPY:
            self._hann_window = np.hanning(self.buffer_size).astype(np.float32)
            self._setup_masks(self._sample_rate)
        else:
            self._hann_window = None
            self.bass_mask = None
            self.mid_mask = None
            self.high_mask = None
            self.eq_masks = []

    def configure(
        self,
        device_id: Optional[str] = None,
        sensitivity: Optional[float] = None,
        decay: Optional[float] = None,
    ) -> None:
        restart_needed = False
        with self._lock:
            if device_id is not None:
                clean_id = str(device_id or "default").strip() or "default"
                if clean_id != self.device_id:
                    self.device_id = clean_id
                    restart_needed = self.running
            if sensitivity is not None:
                self.sensitivity = max(0.2, min(4.0, float(sensitivity)))
            if decay is not None:
                self.decay = max(0.5, min(0.96, float(decay)))
        if restart_needed:
            self.stop()
            self.start()

    def list_loopback_devices(self) -> List[Dict[str, str]]:
        devices: List[Dict[str, str]] = [
            {
                "id": "default",
                "name": "System Default Output (WASAPI Loopback)",
                "type": "default",
            }
        ]
        if self.mock_mode:
            devices.extend([
                {"id": "mock_speakers", "name": "Speakers (Realtek High Definition Audio)", "type": "mock"},
                {"id": "mock_sonar", "name": "SteelSeries Sonar - Gaming", "type": "mock"},
                {"id": "mock_headphones", "name": "Headphones (Wireless DAC)", "type": "mock"},
            ])
            return devices

        if HAS_PYAUDIO and pyaudio is not None:
            pa = None
            try:
                pa = pyaudio.PyAudio()
                for loopback in pa.get_loopback_device_info_generator():
                    devices.append({
                        "id": str(loopback.get("index")),
                        "name": str(loopback.get("name") or f"Loopback {loopback.get('index')}"),
                        "type": "wasapi",
                    })
            except Exception:
                pass
            finally:
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass
        return devices

    def _setup_masks(self, sample_rate: int) -> None:
        if not HAS_NUMPY:
            return
        self._sample_rate = sample_rate
        freqs = np.fft.rfftfreq(self.buffer_size, d=1.0 / sample_rate)
        self.bass_mask = (freqs >= 20) & (freqs < 250)
        self.mid_mask = (freqs >= 250) & (freqs < 2500)
        self.high_mask = (freqs >= 2500) & (freqs < 18000)

        log_edges = np.logspace(np.log10(30), np.log10(16000), 17)
        self.eq_masks = []
        for i in range(16):
            low, high = log_edges[i], log_edges[i + 1]
            self.eq_masks.append((freqs >= low) & (freqs < high))

    def _callback(self, in_data, frame_count, time_info, status):
        if not self.running or not HAS_NUMPY:
            return (None, pyaudio.paAbort) if HAS_PYAUDIO else (None, 0)

        try:
            raw = np.frombuffer(in_data, dtype=np.float32)
            if len(raw) == 0:
                return (None, pyaudio.paContinue) if HAS_PYAUDIO else (None, 0)

            ch = self._channels
            mono = raw.reshape(-1, ch)[:, :2].mean(axis=1) if ch > 1 else raw
            if len(mono) < self.buffer_size:
                mono = np.pad(mono, (0, self.buffer_size - len(mono)))
            else:
                mono = mono[:self.buffer_size]

            windowed = mono * self._hann_window
            spectrum = np.abs(np.fft.rfft(windowed))
            cur_rms = float(np.sqrt(np.mean(mono ** 2)))

            raw_b = float(np.mean(spectrum[self.bass_mask])) if np.any(self.bass_mask) else 0.0
            raw_m = float(np.mean(spectrum[self.mid_mask])) if np.any(self.mid_mask) else 0.0
            raw_h = float(np.mean(spectrum[self.high_mask])) if np.any(self.high_mask) else 0.0

            sens = self.sensitivity
            norm_b = min(1.0, math.sqrt(raw_b * 3.5 * sens))
            norm_m = min(1.0, math.sqrt(raw_m * 10.0 * sens))
            norm_h = min(1.0, math.sqrt(raw_h * 30.0 * sens))

            with self._lock:
                self.bass = max(norm_b, self.bass * self.decay)
                self.mid = max(norm_m, self.mid * self.decay)
                self.high = max(norm_h, self.high * self.decay)
                self.rms = max(cur_rms, self.rms * self.decay)

                for i in range(16):
                    mask = self.eq_masks[i]
                    val = float(np.mean(spectrum[mask])) if np.any(mask) else 0.0
                    scaled = min(1.0, math.sqrt(val * (5.0 + i * 2.5) * sens))
                    self.peaks[i] = max(scaled, self.peaks[i] * 0.84)
        except Exception:
            pass

        return (None, pyaudio.paContinue) if HAS_PYAUDIO else (None, 0)

    def _run_mock_loop(self) -> None:
        t0 = time.monotonic()
        beat_period = 60.0 / 124.0
        while not self._stop_mock.is_set() and self.running:
            t = time.monotonic() - t0
            phase = (t % beat_period) / beat_period
            kick = math.exp(-phase * 5.0)
            sens = self.sensitivity
            b = min(1.0, (0.18 + 0.78 * kick) * sens)
            m = min(1.0, (0.25 + 0.45 * (0.5 + 0.5 * math.sin(t * 4.2))) * sens)
            h = min(1.0, (0.15 + 0.65 * max(0.0, math.sin(t * 11.5)) ** 4) * sens)
            with self._lock:
                self.bass = max(b, self.bass * self.decay)
                self.mid = max(m, self.mid * self.decay)
                self.high = max(h, self.high * self.decay)
                self.rms = (self.bass + self.mid + self.high) / 3.0
                for i in range(16):
                    if i < 4:
                        target = b * (1.0 - i * 0.1)
                    elif i < 10:
                        target = m * (0.65 + 0.35 * math.sin(t * 5.0 + i))
                    else:
                        target = h * (0.55 + 0.45 * math.cos(t * 7.5 + i))
                    self.peaks[i] = max(min(1.0, target), self.peaks[i] * 0.84)
            self._stop_mock.wait(0.03)

    def start(self) -> bool:
        with self._lifecycle_lock:
            if self.running:
                return True

            if self.mock_mode:
                self.running = True
                self.enabled = True
                self._stop_mock.clear()
                self._mock_thread = threading.Thread(target=self._run_mock_loop, daemon=True, name="AudioMockLoop")
                self._mock_thread.start()
                return True

            if not HAS_PYAUDIO or not HAS_NUMPY:
                return False

            try:
                self._pa = pyaudio.PyAudio()
                dev = None
                if self.device_id != "default":
                    try:
                        idx = int(self.device_id)
                        cand = self._pa.get_device_info_by_index(idx)
                        if cand.get("isLoopbackDevice", False):
                            dev = cand
                    except Exception:
                        for lb in self._pa.get_loopback_device_info_generator():
                            if self.device_id.lower() in str(lb.get("name", "")).lower():
                                dev = lb
                                break
                if dev is None:
                    dev = self._pa.get_default_wasapi_loopback()

                if not dev:
                    try:
                        self._pa.terminate()
                    except Exception:
                        pass
                    self._pa = None
                    return False

                self._channels = int(dev["maxInputChannels"])
                sr = int(dev["defaultSampleRate"])
                self._setup_masks(sr)

                self.running = True
                self.enabled = True
                self._stream = self._pa.open(
                    format=pyaudio.paFloat32,
                    channels=self._channels,
                    rate=sr,
                    input=True,
                    input_device_index=dev["index"],
                    frames_per_buffer=self.buffer_size,
                    stream_callback=self._callback,
                )
                self._stream.start_stream()
                return True
            except Exception:
                self.running = False
                self.enabled = False
                try:
                    if self._stream:
                        self._stream.close()
                except Exception:
                    pass
                self._stream = None
                try:
                    if self._pa:
                        self._pa.terminate()
                except Exception:
                    pass
                self._pa = None
                return False

    def stop(self) -> None:
        with self._lifecycle_lock:
            self.running = False
            self.enabled = False
            self._stop_mock.set()
            if self._mock_thread and self._mock_thread.is_alive():
                self._mock_thread.join(timeout=0.3)
            self._mock_thread = None
            try:
                if self._stream:
                    self._stream.stop_stream()
                    self._stream.close()
                    self._stream = None
                if self._pa:
                    self._pa.terminate()
                    self._pa = None
            except Exception:
                pass

    def get_levels(self) -> Tuple[float, float, float]:
        with self._lock:
            return (self.bass, self.mid, self.high)

    def get_hardware_multipliers(self) -> Tuple[float, float, float]:
        if not self.enabled or not self.running:
            return (1.0, 1.0, 1.0)
        with self._lock:
            mobo = 0.65 + 0.70 * self.bass
            cooler = 0.70 + 0.60 * self.mid
            ss = 0.65 + 0.80 * self.high
            return (mobo, cooler, ss)

    def generate_oled_eq_frame(self, label: str = "CURSED AUDIO") -> List[int]:
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, 127, 39), outline=1)
        draw.text((4, 2), label.upper()[:16], fill=1)
        draw.line((0, 12, 127, 12), fill=1)

        with self._lock:
            bands = list(self.peaks)

        bar_w = 5
        bar_gap = 2
        start_x = 8
        max_h = 23
        for i, val in enumerate(bands):
            h = int(val * max_h)
            x0 = start_x + i * (bar_w + bar_gap)
            x1 = x0 + bar_w - 1
            y1 = 36
            y0 = y1 - h
            if h > 0:
                draw.rectangle((x0, y0, x1, y1), fill=1)
            else:
                draw.point((x0 + 2, y1), fill=1)
        return list(img.tobytes())[:640]


audio_reactive = AudioReactiveEngine()

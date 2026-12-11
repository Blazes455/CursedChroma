import ctypes
import os
import queue
import sys
import threading
import time
from typing import Optional

from app.backend.paths import get_sounds_dir, get_user_data_dir

if sys.platform == "win32":
    import winsound
    winmm = ctypes.windll.winmm
else:
    winsound = None
    winmm = None


class AudioEngine:
    """Plays short voice/SFX clips without overlap.

    On Windows, every MCI command runs strictly on one dedicated worker thread
    because MCI aliases belong to the thread that opened them.
    """

    _ALIAS = "anime_sfx"

    def __init__(self, user_data_dir: Optional[str] = None):
        self.enabled = True
        self.volume = 85
        self.sounds_dir = get_sounds_dir()
        self.user_sounds_dir = os.path.join(get_user_data_dir(user_data_dir), "sounds")
        self._lock = threading.Lock()
        self._queue: "queue.Queue[tuple]" = queue.Queue()
        self.last_result = 0
        self._worker_started = False
        if sys.platform == "win32" and winmm is not None:
            threading.Thread(target=self._mci_worker, daemon=True, name="AudioMCIWorker").start()
            self._worker_started = True

    def set_user_data_dir(self, user_data_dir: str) -> None:
        with self._lock:
            self.user_sounds_dir = os.path.join(user_data_dir, "sounds")

    def _resolve(self, sound_name: str) -> Optional[str]:
        base_name = sound_name.rsplit(".", 1)[0]
        for root_dir in (self.sounds_dir, self.user_sounds_dir):
            if not root_dir:
                continue
            for candidate in (
                os.path.join(root_dir, sound_name),
                os.path.join(root_dir, f"{base_name}.mp3"),
                os.path.join(root_dir, f"{base_name}.wav"),
            ):
                if os.path.isfile(candidate):
                    return candidate
        return None

    def _mci(self, command: str, buf=None) -> int:
        if winmm is None:
            return 0
        size = len(buf) if buf is not None else 0
        return winmm.mciSendStringW(command, buf, size, None)

    def _mci_worker(self) -> None:
        alias = self._ALIAS
        is_open = False
        length_buf = ctypes.create_unicode_buffer(32)
        while True:
            first_cmd = self._queue.get()
            batch = [first_cmd]
            try:
                while True:
                    batch.append(self._queue.get_nowait())
            except queue.Empty:
                pass

            latest_playback = None
            has_volume_update = False
            for cmd in batch:
                if cmd[0] in ("play", "stop"):
                    latest_playback = cmd
                elif cmd[0] == "volume":
                    has_volume_update = True

            try:
                if latest_playback is None:
                    if has_volume_update and is_open:
                        with self._lock:
                            vol_val = max(0, min(1000, int(self.volume * 10)))
                        self._mci(f"setaudio {alias} volume to {vol_val}")
                    continue

                action, path, max_ms = latest_playback
                if is_open:
                    self._mci(f"stop {alias}")
                    self._mci(f"close {alias}")
                    is_open = False
                if winsound is not None:
                    winsound.PlaySound(None, winsound.SND_PURGE)

                if action != "play":
                    continue

                res = self._mci(f'open "{path}" type mpegvideo alias {alias}')
                if res != 0:
                    self.last_result = res
                    if winsound is not None and path.lower().endswith(".wav"):
                        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    continue

                is_open = True
                with self._lock:
                    vol_val = max(0, min(1000, int(self.volume * 10)))
                self._mci(f"setaudio {alias} volume to {vol_val}")
                self._mci(f"set {alias} time format milliseconds")
                self._mci(f"status {alias} length", length_buf)
                try:
                    length_ms = int(length_buf.value)
                except ValueError:
                    length_ms = 0

                if max_ms and length_ms > max_ms:
                    res = self._mci(f"play {alias} from 0 to {max_ms}")
                else:
                    res = self._mci(f"play {alias} from 0")
                self.last_result = res
            except Exception as exc:
                print(f"[AudioEngine] Playback error: {exc}")

    def set_volume(self, volume: int) -> None:
        with self._lock:
            self.volume = max(0, min(100, int(volume)))
            vol = self.volume
        if self._worker_started:
            self._queue.put(("volume", None, vol))

    def stop_all(self) -> None:
        if self._worker_started:
            self._queue.put(("stop", None, 0))

    def play(self, sound_name: str, max_ms: int = 2400) -> None:
        if not self.enabled:
            return
        target_path = self._resolve(sound_name)
        if not target_path:
            return
        if self._worker_started:
            self._queue.put(("play", target_path, max_ms))

    def play_sound(self, sound_name: str, max_ms: int = 2400) -> None:
        self.play(sound_name, max_ms=max_ms)

    def play_sequence(self, sound_names: list, delay_seconds: float = 0.3) -> None:
        if not self.enabled:
            return

        def _seq_worker():
            for sound in sound_names:
                self.play(sound)
                time.sleep(delay_seconds)

        threading.Thread(target=_seq_worker, daemon=True).start()

    def toggle(self) -> bool:
        with self._lock:
            self.enabled = not self.enabled
            state = self.enabled
        if state:
            self.play("switch")
        else:
            self.stop_all()
        return state


audio_engine = AudioEngine()

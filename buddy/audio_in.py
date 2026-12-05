"""Push-to-talk recording: hold a key to talk, let go when you've finished."""

import threading
from collections.abc import Callable

import numpy as np
import sounddevice as sd
from pynput import keyboard

RATE = 16000


def _parse_key(name: str):
    name = name.lower()
    if hasattr(keyboard.Key, name):
        return getattr(keyboard.Key, name)
    return keyboard.KeyCode.from_char(name)


class PushToTalk:
    """Calls on_start when the key goes down and on_audio(samples) when it comes up."""

    def __init__(self, cfg: dict, on_start: Callable[[], None], on_audio: Callable[[np.ndarray], None]):
        self.key = _parse_key(cfg["audio"]["push_to_talk_key"])
        self.device = cfg["audio"]["input_device"]
        self.min_samples = int(cfg["audio"]["min_seconds"] * RATE)
        self.on_start, self.on_audio = on_start, on_audio
        self._frames: list[np.ndarray] = []
        self._stream = None
        self._lock = threading.Lock()
        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release)

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        self._listener.stop()

    def _press(self, key) -> None:
        if key != self.key:
            return
        with self._lock:
            if self._stream is not None:  # Windows repeats key-down while held.
                return
            self._frames = []
            self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                          device=self.device, callback=self._callback)
            self._stream.start()
        self.on_start()

    def _release(self, key) -> None:
        if key != self.key:
            return
        with self._lock:
            if self._stream is None:
                return
            self._stream.stop()
            self._stream.close()
            self._stream = None
            audio = np.concatenate(self._frames)[:, 0] if self._frames else np.zeros(0, np.float32)
        if len(audio) >= self.min_samples:
            threading.Thread(target=self.on_audio, args=(audio,), daemon=True).start()
        else:
            self.on_audio(np.zeros(0, np.float32))  # Too short: treat as nothing said.

    def _callback(self, indata, frames, time_info, status) -> None:
        self._frames.append(indata.copy())

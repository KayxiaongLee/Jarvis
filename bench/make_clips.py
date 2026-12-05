"""Make test clips for the speech-to-text benchmark.

    uv run bench/make_clips.py            # synthetic clips made with Kokoro
    uv run bench/make_clips.py --record   # also record your own voice

Clips are 16 kHz mono WAV files in bench/clips/, each with a .txt file holding
what was said. Synthetic clips are clean studio-like speech, so they flatter
every engine. Your own recordings through the laptop microphone are the
realistic test.
"""

import sys

import numpy as np
import soundfile as sf

from common import CLIPS_DIR, KOKORO_DIR, SENTENCES

TARGET_RATE = 16000


def to_16k(samples: np.ndarray, rate: int) -> np.ndarray:
    if rate == TARGET_RATE:
        return samples.astype(np.float32)
    n = int(len(samples) * TARGET_RATE / rate)
    x_old = np.linspace(0, 1, len(samples), endpoint=False)
    x_new = np.linspace(0, 1, n, endpoint=False)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def make_synthetic() -> None:
    from kokoro_onnx import Kokoro

    kokoro = Kokoro(str(KOKORO_DIR / "kokoro-v1.0.onnx"), str(KOKORO_DIR / "voices-v1.0.bin"))
    voices = ["af_heart", "am_michael", "bf_emma", "am_adam", "af_bella"]
    for i, (text, voice) in enumerate(zip(SENTENCES, voices), 1):
        samples, rate = kokoro.create(text, voice=voice, speed=1.0, lang="en-us")
        audio = to_16k(samples, rate)
        name = CLIPS_DIR / f"synth_{i}"
        sf.write(name.with_suffix(".wav"), audio, TARGET_RATE)
        name.with_suffix(".txt").write_text(text, encoding="utf-8")
        print(f"{name.name}: {len(audio) / TARGET_RATE:.1f} s  ({voice})  {text}")


def record_own_voice() -> None:
    import sounddevice as sd

    print("\nRecording your voice. Read each sentence aloud after pressing Enter.")
    for i, text in enumerate(SENTENCES, 1):
        input(f'\n[{i}/{len(SENTENCES)}] Press Enter, then say:\n  "{text}"')
        seconds = 6
        print(f"Recording for {seconds} seconds...")
        audio = sd.rec(int(seconds * TARGET_RATE), samplerate=TARGET_RATE, channels=1, dtype="float32")
        sd.wait()
        audio = audio[:, 0]
        # Trim silence at both ends so timings reflect speech length.
        loud = np.where(np.abs(audio) > 0.02)[0]
        if len(loud):
            audio = audio[max(0, loud[0] - 3200): loud[-1] + 3200]
        name = CLIPS_DIR / f"voice_{i}"
        sf.write(name.with_suffix(".wav"), audio, TARGET_RATE)
        name.with_suffix(".txt").write_text(text, encoding="utf-8")
        print(f"Saved {name.name}.wav ({len(audio) / TARGET_RATE:.1f} s)")


if __name__ == "__main__":
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    make_synthetic()
    if "--record" in sys.argv:
        record_own_voice()

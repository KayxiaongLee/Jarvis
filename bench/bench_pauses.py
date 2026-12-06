"""Pause test: does Jarvis let you finish a sentence when you pause for breath mid-way?

    uv run python bench/bench_pauses.py

Each question is played into the listener with a pause inserted at a gap between words near
its middle (0.6, 0.9, 1.2 and 1.5 s), plus once with no pause. Scored, for silence-only endpointing
(the old way) and judged by the words so far plus the Smart Turn model (the new way):
  whole      the question came through in one piece (not cut at the pause)
  end wait   silence after the last word before Jarvis took the question (the extra delay)
Questions: Kaylum's five recordings in bench/clips, and two synthetic ones that trail off.
"""

import glob
import sys
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis import config  # noqa: E402
from jarvis.listen import Listener  # noqa: E402

RATE = 16000
PAUSES = [0.0, 0.6, 0.9, 1.2, 1.5]


def load(path):
    a, r = sf.read(path, dtype="float32")
    a = a.mean(axis=1) if a.ndim > 1 else a
    if r != RATE:
        a = np.interp(np.linspace(0, len(a), int(len(a) * RATE / r), endpoint=False), np.arange(len(a)), a)
    return a.astype(np.float32)


def word_gap(a):
    """Sample index of the quietest 50 ms near the middle of the speech (a gap between words)."""
    loud = np.where(np.abs(a) > 0.02)[0]
    start, end = loud[0], loud[-1]
    mid = (start + end) // 2
    lo, hi = mid - int(0.6 * RATE), mid + int(0.6 * RATE)
    env = np.convolve(np.abs(a[lo:hi]), np.ones(800) / 800, mode="same")
    return lo + int(np.argmin(env))


def make_cases():
    from kokoro_onnx import Kokoro

    from jarvis.config import project_path

    cfg = config.load()
    cases = []
    for p in sorted(glob.glob(str(Path(__file__).parent / "clips" / "voice_*.wav"))):
        a = load(p)
        cases.append((Path(p).name, a[:int(0.15 * RATE)], a, word_gap(a)))
    k = Kokoro(project_path(cfg["tts"]["kokoro_model"]), project_path(cfg["tts"]["kokoro_voices"]))
    for first, second in [("Uh, my friend Sam over here,", "wants to say hello to you."),
                          ("Can you tell me how long it takes to,", "um, to boil an egg?"),
                          ("All right, so what we're gonna do is", "look up the weather for tomorrow.")]:
        parts = []
        for text in (first, second):
            s, r = k.create(text, voice="am_michael")
            s = np.interp(np.linspace(0, len(s), int(len(s) * RATE / r), endpoint=False), np.arange(len(s)), s)
            loud = np.where(np.abs(s) > 0.01)[0]
            parts.append((s[max(0, loud[0] - 800):loud[-1] + 1600] * 0.5).astype(np.float32))
        noise = (np.random.default_rng(0).standard_normal(int(0.15 * RATE)) * 0.002).astype(np.float32)
        a = np.concatenate([noise, parts[0], parts[1]])
        cases.append((f"{first} {second}", noise, a, len(noise) + len(parts[0])))
    return cases


def with_pause(floor, a, at, pause):
    gap = np.resize(floor, int(pause * RATE))
    tail = np.resize(floor, int(3 * RATE))
    return np.concatenate([a[:at], gap, a[at:], tail])


def run(cfg, cases, label, transcribe=None):
    got = threading.Event()
    box = {}

    def on_audio(audio, t_end, turn):
        box["audio"] = audio
        got.set()

    listener = Listener(cfg, None, lambda: None, on_audio, lambda: got.set(), transcribe=transcribe)
    whole = total = 0
    waits = []
    for name, floor, a, at in cases:
        # Last word: louder than the room noise (some recordings have noise peaks above 0.02).
        level = max(0.02, 6 * float(np.sqrt((floor ** 2).mean())))
        last_loud = np.where(np.abs(a) > level)[0][-1]
        for pause in PAUSES:
            audio = with_pause(floor, a, at, pause)
            end_of_speech = last_loud + int(pause * RATE)
            got.clear()
            box.clear()
            with listener._lock:
                listener._begin_recording(5.0)
            for i in range(0, len(audio), 1600):
                listener._blocks.put(audio[i:i + 1600])
            got.wait(30)
            time.sleep(0.05)
            delivered = box.get("audio")
            n = 0 if delivered is None else len(delivered)
            ok = n > end_of_speech  # Delivered after the last word, i.e. not cut at the pause.
            total += 1
            whole += ok
            if ok:
                waits.append((n - end_of_speech) / RATE)
            if not ok:
                print(f"  {label}: CUT at the pause  {pause:.1f}s  {name}")
    print(f"{label}: whole sentence {whole} of {total}; silence waited after the last word: "
          f"median {np.median(waits):.2f} s, longest {max(waits):.2f} s")
    return listener


def main():
    cfg = config.load()
    cases = make_cases()
    from jarvis.stt import Ears

    ears = Ears(cfg)
    run(cfg, cases, "silence only (old)")
    run(cfg, cases, "judging the words (new)", ears.transcribe)


if __name__ == "__main__":
    main()

"""Text-to-speech speed test: Kokoro (full and int8) vs Piper.

    uv run bench/bench_tts.py           # time only
    uv run bench/bench_tts.py --play    # also play each result through the speakers

Measures how long each sentence takes to synthesise compared with how long it
takes to say ("real-time factor": below 1.0 means faster than speaking it).
The first sentence's time is what adds to the buddy's delay before it speaks.
Results are appended to bench/results/tts.jsonl.
"""

import json
import sys
import time
from datetime import datetime

from common import KOKORO_DIR, ROOT

SENTENCES = [
    "Hey! I'm doing great, thanks for asking.",
    "Octopuses have three hearts, and two of them stop beating when they swim.",
    "The sky looks blue because tiny bits of air scatter blue sunlight much more than red, "
    "so blue light reaches your eyes from every direction.",
]
VOICE = "af_heart"


def kokoro_engine(filename: str):
    from kokoro_onnx import Kokoro

    kokoro = Kokoro(str(KOKORO_DIR / filename), str(KOKORO_DIR / "voices-v1.0.bin"))
    return lambda text: kokoro.create(text, voice=VOICE, speed=1.0, lang="en-us")


def piper_engine(filename: str):
    import numpy as np
    from piper_tts import PiperVoice

    voice = PiperVoice.load(str(ROOT / "models" / "piper" / filename))

    def say(text: str):
        chunks = list(voice.synthesize(text))
        return np.concatenate([c.audio_float_array for c in chunks]), chunks[0].sample_rate

    return say


ENGINES = {
    "kokoro-v1.0.onnx": lambda: kokoro_engine("kokoro-v1.0.onnx"),
    "kokoro-v1.0.int8.onnx": lambda: kokoro_engine("kokoro-v1.0.int8.onnx"),
    "piper-en_US-lessac-medium": lambda: piper_engine("en_US-lessac-medium.onnx"),
}


def bench_model(filename: str, play: bool) -> dict:
    print(f"\n=== {filename} ===", flush=True)
    t0 = time.perf_counter()
    synth = ENGINES[filename]()
    load_s = time.perf_counter() - t0
    print(f"load: {load_s:.1f} s", flush=True)
    synth("Warming up.")  # Not timed.

    rows = []
    for text in SENTENCES:
        t0 = time.perf_counter()
        samples, rate = synth(text)
        secs = time.perf_counter() - t0
        dur = len(samples) / rate
        rows.append({"words": len(text.split()), "audio_s": round(dur, 2), "synth_s": round(secs, 2),
                     "rtf": round(secs / dur, 2)})
        print(f"{len(text.split()):3d} words: {dur:4.1f} s of speech made in {secs:4.2f} s "
              f"(real-time factor {secs / dur:.2f})", flush=True)
        if play:
            import sounddevice as sd
            sd.play(samples, rate)
            sd.wait()

    return {
        "model": filename,
        "when": datetime.now().isoformat(timespec="seconds"),
        "load_s": round(load_s, 1),
        "first_sentence_synth_s": rows[0]["synth_s"],
        "avg_rtf": round(sum(r["rtf"] for r in rows) / len(rows), 2),
        "runs": rows,
    }


def main() -> None:
    play = "--play" in sys.argv
    out = ROOT / "bench" / "results"
    out.mkdir(exist_ok=True)
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or list(ENGINES)
    for filename in names:
        try:
            result = bench_model(filename, play)
        except Exception as e:
            print(f"{filename} FAILED: {type(e).__name__}: {e}", flush=True)
            result = {"model": filename, "error": f"{type(e).__name__}: {e}"}
        with open(out / "tts.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()

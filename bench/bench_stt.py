"""Speech-to-text race: Whisper (several sizes) vs Parakeet vs Moonshine.

    uv run bench/bench_stt.py                 # all engines except Whisper large-v3
    uv run bench/bench_stt.py fw-small.en     # one engine
    uv run bench/bench_stt.py --large         # include Whisper large-v3 (slow)

For each engine: load time, then for every clip in bench/clips the time to
transcribe it, how that compares to the clip's length, and the word error rate.
Results are appended to bench/results/stt.jsonl.
"""

import gc
import json
import sys
import time
from datetime import datetime

import numpy as np
import soundfile as sf

from common import ROOT, clip_files, word_error_rate

THREADS = 4  # Physical cores on this laptop.


def faster_whisper_engine(size: str):
    from faster_whisper import WhisperModel

    model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=THREADS)

    def run(audio: np.ndarray) -> str:
        segments, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=False)
        return " ".join(s.text.strip() for s in segments)

    return run


def parakeet_engine():
    import onnx_asr

    model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization="int8")

    def run(audio: np.ndarray) -> str:
        return model.recognize(audio, sample_rate=16000)

    return run


def moonshine_engine():
    from moonshine_voice import Transcriber, TranscriptEventListener, get_model_for_language

    model_path, model_arch = get_model_for_language("en")
    transcriber = Transcriber(model_path=model_path, model_arch=model_arch)

    def run(audio: np.ndarray) -> str:
        lines: list[str] = []

        class Collect(TranscriptEventListener):
            def on_line_completed(self, event):
                lines.append(event.line.text)

        stream = transcriber.create_stream(update_interval=0.5)
        stream.add_listener(Collect())
        stream.start()
        chunk = 1600  # 0.1 s
        for i in range(0, len(audio), chunk):
            stream.add_audio(audio[i: i + chunk].tolist(), 16000)
        stream.stop()
        stream.close()
        return " ".join(lines)

    return run


ENGINES = {
    "fw-base.en": lambda: faster_whisper_engine("base.en"),
    "fw-small.en": lambda: faster_whisper_engine("small.en"),
    "parakeet-v3-int8": parakeet_engine,
    "moonshine-en": moonshine_engine,
    "fw-large-v3": lambda: faster_whisper_engine("large-v3"),
}


def bench(name: str, clips) -> dict:
    print(f"\n=== {name} ===", flush=True)
    t0 = time.perf_counter()
    run = ENGINES[name]()
    load_s = time.perf_counter() - t0
    print(f"load: {load_s:.1f} s", flush=True)

    run(clips[0][1])  # Warm-up, not timed.

    rows = []
    for path, audio, ref in clips:
        t0 = time.perf_counter()
        text = run(audio)
        secs = time.perf_counter() - t0
        dur = len(audio) / 16000
        wer = word_error_rate(ref, text)
        rows.append({"clip": path.name, "audio_s": round(dur, 2), "stt_s": round(secs, 3),
                     "wer": round(wer, 3), "text": text})
        print(f"{path.name:14s} {dur:4.1f} s audio -> {secs:5.2f} s   WER {wer:4.0%}   {text}", flush=True)

    result = {
        "engine": name,
        "when": datetime.now().isoformat(timespec="seconds"),
        "load_s": round(load_s, 1),
        "avg_stt_s": round(sum(r["stt_s"] for r in rows) / len(rows), 3),
        "avg_wer": round(sum(r["wer"] for r in rows) / len(rows), 3),
        "clips": rows,
    }
    print(f"average: {result['avg_stt_s']:.2f} s per clip, WER {result['avg_wer']:.0%}", flush=True)
    del run
    gc.collect()
    return result


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    names = args or [n for n in ENGINES if n != "fw-large-v3"]
    if "--large" in sys.argv and "fw-large-v3" not in names:
        names.append("fw-large-v3")

    clips = []
    for path, ref in clip_files():
        audio, rate = sf.read(path, dtype="float32")
        assert rate == 16000, f"{path} is {rate} Hz, expected 16000"
        clips.append((path, audio, ref))
    if not clips:
        sys.exit("No clips found. Run bench/make_clips.py first.")

    out = ROOT / "bench" / "results"
    out.mkdir(exist_ok=True)
    for name in names:
        try:
            result = bench(name, clips)
        except Exception as e:  # Keep going so one broken engine doesn't stop the race.
            print(f"{name} FAILED: {type(e).__name__}: {e}", flush=True)
            result = {"engine": name, "error": f"{type(e).__name__}: {e}"}
        with open(out / "stt.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()

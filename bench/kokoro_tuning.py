"""Find the fastest Kokoro settings for short phrases on this laptop.

    uv run python bench/kokoro_tuning.py

Tries the full and int8 models with different CPU thread counts on phrases of
different lengths. Prints the median of 3 runs for each. The shortest time for
a 3-5 word phrase is what matters most: that is the buddy's first chunk of speech.
"""

import statistics
import time

import onnxruntime as rt
from kokoro_onnx import Kokoro

from common import KOKORO_DIR

PHRASES = [
    "Hey there!",
    "Octopuses have three hearts,",
    "Sure, I can set a timer for you.",
    "The sky looks blue because air scatters blue sunlight more than red light.",
]
VOICE = "af_heart"


def make(model: str, threads: int | None) -> Kokoro:
    opts = rt.SessionOptions()
    opts.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_ALL
    if threads:
        opts.intra_op_num_threads = threads
    session = rt.InferenceSession(str(KOKORO_DIR / model), sess_options=opts,
                                  providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, str(KOKORO_DIR / "voices-v1.0.bin"))


def main() -> None:
    for model in ["kokoro-v1.0.int8.onnx", "kokoro-v1.0.onnx"]:
        for threads in [None, 2, 4, 8]:
            kokoro = make(model, threads)
            kokoro.create("Warm up.", voice=VOICE)
            cells = []
            for text in PHRASES:
                times = []
                for _ in range(3):
                    t0 = time.perf_counter()
                    samples, rate = kokoro.create(text, voice=VOICE)
                    times.append(time.perf_counter() - t0)
                cells.append(f"{len(text.split()):2d}w {statistics.median(times):.2f}s/{len(samples) / rate:.1f}s")
            label = f"{model:24s} threads={threads or 'default'}"
            print(f"{label:42s} " + "  ".join(cells), flush=True)


if __name__ == "__main__":
    main()

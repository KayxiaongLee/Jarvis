"""Save the same sentence in each voice to bench/samples/ so you can compare them by ear."""

import soundfile as sf

from bench_tts import ENGINES
from common import ROOT

TEXT = "Hi! I'm your desk companion. Octopuses have three hearts, and two of them stop beating when they swim."

for name, make in ENGINES.items():
    samples, rate = make()(TEXT)
    path = ROOT / "bench" / "samples" / f"{name}.wav"
    sf.write(path, samples, rate)
    print(f"saved {path.name}")

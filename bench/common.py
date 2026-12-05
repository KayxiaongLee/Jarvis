"""Shared helpers for the Phase 1 benchmarks."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIPS_DIR = ROOT / "bench" / "clips"
KOKORO_DIR = ROOT / "models" / "kokoro"

# Test sentences, written like things you would actually say to the buddy.
SENTENCES = [
    "Hey buddy, what's the weather going to be like tomorrow afternoon?",
    "Can you remind me what we talked about yesterday?",
    "Who won the football match last night, and what was the score?",
    "Tell me a fun fact about octopuses.",
    "Set a timer for ten minutes and then play some relaxing music.",
]


def normalise(text: str) -> list[str]:
    text = text.lower().replace("'", "")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return text.split()


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Share of words wrong (substituted, missing or extra). 0.0 is perfect."""
    ref, hyp = normalise(reference), normalise(hypothesis)
    # Standard edit distance over words.
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / max(1, len(ref))


def clip_files() -> list[tuple[Path, str]]:
    """(wav path, reference text) for every clip, synthetic and recorded."""
    out = []
    for wav in sorted(CLIPS_DIR.glob("*.wav")):
        txt = wav.with_suffix(".txt")
        if txt.exists():
            out.append((wav, txt.read_text(encoding="utf-8").strip()))
    return out

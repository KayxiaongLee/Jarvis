"""Measure pauses between sentences in Jarvis's longer replies.

    uv run python bench/bench_gaps.py                  # all setups
    uv run python bench/bench_gaps.py clause priority  # chosen setups only

Uses Jarvis's real brain and voice, but "plays" the audio silently (waiting as long
as playing would take), so tests don't make noise and timings are unchanged.
Setups:
  baseline   first piece at the first comma, then whole sentences (the current behaviour)
  clause     later pieces also cut at commas once they have 6+ words
  priority   baseline, with the voice given higher CPU priority than the model
  both       clause + priority
  grow       pieces grow: about 6, 12, 24 words, cut at punctuation where possible
  grow+priority  grow, with the voice given higher CPU priority
  grow8      grow, but the first piece may be up to 8 words instead of 6
"""

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = [
    "Tell me a short bedtime story about a robot and a cat, in four sentences.",
    "Give me three tips for staying focused while studying.",
    "Can you cheer me up? I had a rough day.",
    "Explain how rainbows form.",
]
SETUPS = {"baseline": ("sentence", False), "clause": ("clause", False),
          "priority": ("sentence", True), "both": ("clause", True),
          "grow": ("grow", False), "grow+priority": ("grow", True), "grow8": ("grow", False)}


def run_setup(name: str) -> dict:
    """Runs in its own process, so CPU priority changes don't leak into other setups."""
    sys.path.insert(0, str(ROOT))
    from jarvis import config
    from jarvis.llm import FILLERS, Brain
    from jarvis.tts import Voice, raise_priority

    later, priority = SETUPS[name]
    cfg = config.load()
    cfg["tts"]["later_chunks"] = later
    if name == "grow8":
        cfg["tts"]["first_chunk_max_words"] = 8
    if priority:
        raise_priority()
    voice = Voice(cfg)
    voice.simulate = True
    brain = Brain(cfg)
    brain.options["seed"] = 7  # Same replies for every setup, as far as possible.
    voice.speak(brain.greet())
    rows = []
    for prompt in PROMPTS:
        t0 = time.perf_counter()
        first = {}
        voice.speak(brain.reply(prompt), on_sound=lambda: first.setdefault("t", time.perf_counter()))
        total = time.perf_counter() - t0
        gaps = voice.last_gaps
        used_tool = bool(voice.last_chunks) and voice.last_chunks[0] in [f.strip() for f in FILLERS.values()]
        answer_gaps = gaps[1:] if used_tool else gaps  # Skip the wait for the lookup itself.
        rows.append({"prompt": prompt, "first_sound_s": round(first.get("t", t0) - t0, 2),
                     "total_s": round(total, 1), "pieces": len(voice.last_chunks),
                     "pause_total_s": round(sum(answer_gaps), 2),
                     "longest_pause_s": round(max(answer_gaps, default=0), 2),
                     "looked_up": used_tool, "spoken": voice.last_chunks})
        print(f"  {prompt[:45]:45s} first {rows[-1]['first_sound_s']:5.2f}s  pauses {rows[-1]['pause_total_s']:5.2f}s "
              f"(longest {rows[-1]['longest_pause_s']:.2f}s) over {len(voice.last_chunks)} pieces"
              f"{'  [looked up]' if used_tool else ''}", flush=True)
    return {"setup": name, "rows": rows,
            "pause_total_s": round(sum(r["pause_total_s"] for r in rows), 2),
            "avg_first_sound_s": round(sum(r["first_sound_s"] for r in rows) / len(rows), 2)}


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--one":
        print("RESULT " + json.dumps(run_setup(sys.argv[2])), flush=True)
        return
    names = sys.argv[1:] or list(SETUPS)
    results = []
    for name in names:
        print(f"\n=== {name} ===", flush=True)
        proc = subprocess.run([sys.executable, __file__, "--one", name], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        for line in proc.stdout.splitlines():
            if line.startswith("RESULT "):
                results.append(json.loads(line[7:]))
            elif line.startswith("  "):
                print(line, flush=True)
        if proc.returncode:
            print(proc.stderr[-1500:])
    print("\nSummary (pauses = silence between pieces of the answer, all prompts added up):")
    for r in results:
        print(f"  {r['setup']:9s} pauses {r['pause_total_s']:5.2f}s   average first sound {r['avg_first_sound_s']:.2f}s")
    out = ROOT / "bench" / "results"
    out.mkdir(exist_ok=True)
    with open(out / "gaps.jsonl", "a", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps({"when": datetime.now().isoformat(timespec="seconds"), **r}) + "\n")


if __name__ == "__main__":
    main()

"""Language model speed test through Ollama.

    uv run bench/bench_llm.py                      # qwen3.5:2b and qwen3.5:4b
    uv run bench/bench_llm.py qwen3.5:4b gemma4:e4b

For each model and prompt, measures with thinking turned off:
  - time to first word (what you wait before anything can be spoken)
  - time to the end of the first sentence (when speech can actually start)
  - generation speed in tokens per second
Results are appended to bench/results/llm.jsonl.
"""

import json
import re
import sys
import time
from datetime import datetime

import ollama as _ollama

# Ollama is local: ignore the Windows system proxy (the VPN), or calls fail with error 502.
ollama = _ollama.Client(trust_env=False)

from common import ROOT

SYSTEM = (
    "You are Jarvis, a friendly little desk robot. Reply in one to three short, "
    "spoken-style sentences. No lists, no markdown, no emoji. "
    f"Today is {datetime.now():%A %d %B %Y}."
)

PROMPTS = [
    "Hey Jarvis, how's it going?",
    "Tell me a fun fact about octopuses.",
    "Explain in simple terms why the sky is blue.",
]

SENTENCE_END = re.compile(r"[.!?](\s|$)")


def bench_model(model: str) -> dict:
    print(f"\n=== {model} ===", flush=True)
    t0 = time.perf_counter()
    ollama.chat(model=model, messages=[{"role": "user", "content": "Hi"}], think=False,
                keep_alive="10m", options={"num_predict": 1})
    load_s = time.perf_counter() - t0
    print(f"load + first reply: {load_s:.1f} s", flush=True)

    rows = []
    for prompt in PROMPTS:
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
        start = time.perf_counter()
        first_token = first_sentence = None
        text = ""
        final = None
        for chunk in ollama.chat(model=model, messages=messages, think=False, stream=True,
                                 keep_alive="10m", options={"num_predict": 200}):
            piece = chunk.message.content or ""
            if piece and first_token is None:
                first_token = time.perf_counter() - start
            text += piece
            if first_sentence is None and SENTENCE_END.search(text):
                first_sentence = time.perf_counter() - start
            if chunk.done:
                final = chunk
        total = time.perf_counter() - start
        tok_s = final.eval_count / (final.eval_duration / 1e9) if final and final.eval_duration else 0
        prompt_s = (final.prompt_eval_duration or 0) / 1e9 if final else 0
        row = {
            "prompt": prompt,
            "first_token_s": round(first_token or total, 2),
            "first_sentence_s": round(first_sentence or total, 2),
            "total_s": round(total, 2),
            "prompt_eval_s": round(prompt_s, 2),
            "tokens": final.eval_count if final else None,
            "tok_per_s": round(tok_s, 1),
            "reply": text.strip(),
        }
        rows.append(row)
        print(f"- {prompt}\n  first word {row['first_token_s']:.2f} s, first sentence "
              f"{row['first_sentence_s']:.2f} s, {row['tok_per_s']} tok/s, total {total:.1f} s\n"
              f"  > {row['reply']}", flush=True)

    n = len(rows)
    result = {
        "model": model,
        "when": datetime.now().isoformat(timespec="seconds"),
        "load_s": round(load_s, 1),
        "avg_first_token_s": round(sum(r["first_token_s"] for r in rows) / n, 2),
        "avg_first_sentence_s": round(sum(r["first_sentence_s"] for r in rows) / n, 2),
        "avg_tok_per_s": round(sum(r["tok_per_s"] for r in rows) / n, 1),
        "runs": rows,
    }
    print(f"average: first word {result['avg_first_token_s']} s, first sentence "
          f"{result['avg_first_sentence_s']} s, {result['avg_tok_per_s']} tok/s", flush=True)
    # Free the memory before the next model.
    ollama.generate(model=model, prompt="", keep_alive=0)
    return result


def main() -> None:
    models = sys.argv[1:] or ["qwen3.5:2b", "qwen3.5:4b"]
    out = ROOT / "bench" / "results"
    out.mkdir(exist_ok=True)
    for model in models:
        try:
            result = bench_model(model)
        except Exception as e:
            print(f"{model} FAILED: {type(e).__name__}: {e}", flush=True)
            result = {"model": model, "error": f"{type(e).__name__}: {e}"}
        with open(out / "llm.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()

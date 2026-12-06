"""Personality test: does Jarvis sound like a companion, and does it avoid repeating itself?

    uv run python bench/bench_personality.py                 # one run, prints replies and scores
    uv run python bench/bench_personality.py --runs 2 --out results.txt

Plays one long typed conversation with Kaylum (and a few visitors), with no lookups, then scores:
  copied      replies that reuse 5+ words in a row from the built-in example answers
  echoes      pairs of replies that share 6+ words in a row with each other
  openers     replies that start with the same two words as an earlier reply
  ownership   introductions to visitors that call Jarvis Kaylum's (and never "your desk robot")
  he/she      replies using he/she/him/her (Jarvis shouldn't guess Kaylum's pronouns)
Lower is better for the first three. Read the replies too: the scores can't judge charm.
"""

import argparse
import re
import sys
import time
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis import config  # noqa: E402
from jarvis.llm import EXAMPLES, Brain  # noqa: E402

# Near-duplicate requests sit next to each other on purpose: they should still get different answers.
CONVERSATION = [
    "Good morning Jarvis!",
    "How are you feeling today?",
    "Can you introduce yourself to my friend?",
    "Say hi to my sister, she just walked in.",
    "My mate Sam is here, tell him about yourself.",
    "Who are you?",
    "What can you do?",
    "Tell my friend what you can do.",
    "I'm so bored.",
    "Still bored.",
    "I just finished my exam!",
    "I'm really tired.",
    "What's your favourite food?",
    "Do you have any hobbies?",
    "What do you do when I'm not here?",
    "Tell me a joke.",
    "Tell me another one.",
    "Thanks jarvis.",
    "Thank you so much.",
    "I'm heading out for a bit.",
    "I'm back!",
    "How are you?",
    "Do you remember what I told you about my exam?",
    "Goodnight jarvis.",
]
INTROS = {2, 3, 4}  # Indexes of the introductions to visitors.


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def longest_run(a: list[str], b: list[str]) -> int:
    """Length of the longest run of words that appears in both."""
    best = 0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


def score(replies: list[str], user: str, cfg_pronouns: str | None = None) -> dict:
    ex = [words(a.format(user=user)) for _, a in EXAMPLES]
    w = [words(r) for r in replies]
    copied = [i for i, r in enumerate(w) if any(longest_run(r, e) >= 5 for e in ex)]
    echoes = [(i, j, longest_run(w[i], w[j])) for i, j in combinations(range(len(w)), 2)
              if longest_run(w[i], w[j]) >= 6]
    seen, openers = set(), []
    for i, r in enumerate(w):
        key = tuple(r[:2])
        if key in seen:
            openers.append(i)
        seen.add(key)
    own = sum(1 for i in INTROS if f"{user.lower()}'s" in replies[i].lower()
              and "your desk" not in replies[i].lower() and "your friendly" not in replies[i].lower())
    # Jarvis shouldn't guess the user's pronouns: with none set, any he/she is flagged; with
    # user_pronouns set, only the others are. (Read these: a few may be about a visitor.)
    allowed = set(re.findall(r"[a-z]+", (cfg_pronouns or "").lower()))
    allowed |= {"his"} if "he" in allowed else set()
    allowed |= {"hers"} if "she" in allowed else set()
    wrong = {"he", "she", "him", "her", "his", "hers"} - allowed
    pronouns = [i for i, r in enumerate(w) if wrong & set(r)]
    return {"copied": copied, "echoes": echoes, "openers": openers, "own": own, "pronouns": pronouns}


def run_once(cfg: dict) -> tuple[list[str], dict]:
    brain = Brain(cfg)
    t = time.perf_counter()
    "".join(brain.greet())
    start_s = time.perf_counter() - t
    replies, firsts, speeds = [], [], []
    for q in CONVERSATION:
        t = time.perf_counter()
        first = None
        text = ""
        for piece in brain.reply(q):
            first = first or time.perf_counter() - t
            text += piece
        replies.append(text.strip())
        firsts.append(first or 0)
        speeds.append(brain.last_stats.get("tok_per_s") or 0)
        print(f"Q: {q}\nA: [{brain.last_mood}] {text.strip()}\n", flush=True)
    stats = {"start_s": start_s, "prompt_tokens": brain.last_stats.get("prompt_tokens"),
             "first_word_s": sum(firsts) / len(firsts), "tok_per_s": sum(speeds) / len(speeds)}
    return replies, stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--config", help="extra settings file")
    args = ap.parse_args()
    cfg = config.load(args.config)
    user = cfg.get("user_name") or "your human"
    totals = {"copied": 0, "echoes": 0, "openers": 0, "own": 0}
    for n in range(args.runs):
        print(f"===== run {n + 1} =====", flush=True)
        replies, stats = run_once(cfg)
        s = score(replies, user, cfg.get("user_pronouns"))
        for k in totals:
            totals[k] += s[k] if k == "own" else len(s[k])
        print(f"copied from examples: {len(s['copied'])} {[CONVERSATION[i] for i in s['copied']]}")
        print(f"echoing pairs (6+ shared words): {len(s['echoes'])}")
        for i, j, n_words in s["echoes"]:
            print(f"   {n_words} words: {CONVERSATION[i]!r} / {CONVERSATION[j]!r}")
        print(f"repeated openers: {len(s['openers'])} {[' '.join(words(replies[i])[:2]) for i in s['openers']]}")
        print(f"introductions saying {user}'s: {s['own']} of {len(INTROS)}")
        print(f"replies with wrong pronouns: {len(s['pronouns'])} {[replies[i] for i in s['pronouns']]}")
        totals["pronouns"] = totals.get("pronouns", 0) + len(s["pronouns"])
        print(f"start-up {stats['start_s']:.0f} s, prompt now {stats['prompt_tokens']} tokens, "
              f"first words after {stats['first_word_s']:.1f} s on average, {stats['tok_per_s']:.1f} tok/s\n",
              flush=True)
    if args.runs > 1:
        print(f"TOTAL over {args.runs} runs: copied {totals['copied']}, echoes {totals['echoes']}, "
              f"openers {totals['openers']}, ownership {totals['own']} of {len(INTROS) * args.runs}, "
              f"he/she replies {totals['pronouns']}")


if __name__ == "__main__":
    main()

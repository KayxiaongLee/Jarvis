"""Tests Jarvis's use_camera tool with the real model and a saved XIAO photo as the camera.

    uv run python bench/test_look.py [photo.jpg]

Needs Ollama running (stop Jarvis first: two programs on one model slow each other badly).
Checks: a look request uses the camera and answers from the photo; an ordinary question does
not; a camera that fails, or no camera at all, gets an honest "I can't see"; and the
conversation history stays consistent afterwards.
"""

import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # Windows would otherwise fail printing Chinese.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis import config  # noqa: E402
from jarvis.camera import CameraError  # noqa: E402
from jarvis.llm import Brain  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
photo_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "bench/snaps/xiao_191458_2.jpg"
PHOTO = photo_path.read_bytes()
failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name} {detail}", flush=True)
    if not cond:
        failures.append(name)


def ask(brain: Brain, text: str) -> dict:
    tools_used, moods = [], []
    t0 = time.perf_counter()
    first = None
    reply = ""
    for piece in brain.reply(text, on_emotion=moods.append, on_tool=lambda n, a: tools_used.append(n)):
        if first is None:
            first = time.perf_counter() - t0
        reply += piece
    total = time.perf_counter() - t0
    print(f"\n> {text}\n  tools: {tools_used or 'none'} | mood: {moods} | first words {first or 0:.1f}s, "
          f"all {total:.1f}s\n  Jarvis: {reply.strip()}", flush=True)
    return {"tools": tools_used, "reply": reply.strip(), "first": first, "total": total, "moods": moods}


def history_consistent(brain: Brain) -> bool:
    """Every tool call in the history is answered by a tool message right after it."""
    h = brain.history
    for i, m in enumerate(h):
        if m.get("tool_calls"):
            n = len(m["tool_calls"])
            if [x["role"] for x in h[i + 1:i + 1 + n]] != ["tool"] * n:
                return False
    return True


print("== 0. spotting look requests (no model needed)")
from jarvis.llm import wants_camera  # noqa: E402

for q in ["What am I holding right now?", "what do you see?", "Can you see me?", "Look at this!",
          "What's this?", "how do I look today", "What am I wearing?", "Take a look at my drawing",
          "你能看到什么？", "看看这个", "这是什么", "我手里拿的是什么"]:
    check(f"look: {q!r}", wants_camera(q))
for q in ["What is the weather in London?", "Look up the capital of France", "What is two plus two?",
          "What is this song about", "Tell me a joke", "What do you think of cats?",
          "I can see the sea from here", "What time is it?", "今天天气怎么样", "你叫什么名字"]:
    check(f"not a look: {q!r}", not wants_camera(q))

cfg = config.load()
brain = Brain(cfg)
brain.debug = True
camera_calls: list[str] = []


def fake_camera(question: str = "") -> bytes:
    camera_calls.append(question)
    return PHOTO


print("== 1. a look request, camera working")
brain.tools.camera = fake_camera
r = ask(brain, "What am I holding right now?")
check("the camera was used", "use_camera" in r["tools"])
check("it took exactly one photo", len(camera_calls) == 1, str(camera_calls))
check("it spoke an answer", len(r["reply"].split()) >= 4)
check("it showed a mood", bool(r["moods"]))
check("history is consistent", history_consistent(brain))

print("\n== 2. an ordinary question: no camera")
before = len(camera_calls)
r = ask(brain, "What is two plus two?")
check("the camera was not used", len(camera_calls) == before and "use_camera" not in r["tools"])
check("it still answers normally", "4" in r["reply"] or "four" in r["reply"].lower())

print("\n== 3. a follow-up look (second photo)")
r = ask(brain, "Can you see me? What do I look like?")
check("the camera was used again", len(camera_calls) == before + 1)
check("history is consistent", history_consistent(brain))

print("\n== 4. the camera fails")


def broken_camera(question: str = "") -> bytes:
    raise CameraError("the XIAO isn't connected (say \"Jarvis\" first)")


brain.tools.camera = broken_camera
r = ask(brain, "Look at this and tell me what it is.")
low = r["reply"].lower()
check("it says it can't see", any(w in low for w in ("can't see", "cannot see", "can't look", "camera", "not able", "unable", "couldn't")), "")
check("history is consistent", history_consistent(brain))

print("\n== 5. no camera at all (laptop-only mode)")
brain.tools.camera = None
r = ask(brain, "What do you see in front of you?")
low = r["reply"].lower()
check("it says it can't see", any(w in low for w in ("can't see", "cannot see", "camera", "not able", "unable", "couldn't", "don't have")), "")
check("history is consistent", history_consistent(brain))

print("\n== 6. a look request in Chinese")
brain.tools.camera = fake_camera
n = len(camera_calls)
r = ask(brain, "你能看到什么？")
check("the camera was used", len(camera_calls) == n + 1)
check("it answered in Chinese", any("一" <= ch <= "鿿" for ch in r["reply"]))
check("history is consistent", history_consistent(brain))

print("\nPASS" if not failures else f"\nFAIL: {failures}")
sys.exit(1 if failures else 0)

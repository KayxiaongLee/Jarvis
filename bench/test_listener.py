"""Feed the hands-free listener recorded audio instead of the microphone, and check what it does.

    uv run python bench/test_listener.py

Each recording the listener delivers is transcribed and handled the way Jarvis handles it (a
recording that was only "Hey Jarvis" means "keep listening"). Timeline, in real time:
  1. "Hey Jarvis, what's the weather in London tomorrow?"  (question straight after the wake word)
  2. "And what about Paris?"                              (follow-up window, no wake word)
  3. "And what about Rome?"                               (follow-up started ~6 s after the reply)
  4. "Hey Jarvis, what time is it?"                        (wake word said inside the follow-up window)
  5. 11 s quiet                                           (8 s follow-up window times out)
  6. "Hey Jarvis." pause "Tell me a joke."                 (pause after the wake word)
  7. 11 s quiet                                           (times out)
  8. "Hey Jarvis." then silence                            (nothing asked: back to waiting)
PASS needs exactly the questions below, each complete, and three time-outs.
"""

import re
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis import config  # noqa: E402
from jarvis.listen import Listener  # noqa: E402
from jarvis.wake import WakeWord, strip_wake  # noqa: E402

RATE = 16000
EXPECTED = ["what's the weather in london tomorrow", "and what about paris", "and what about rome",
            "what time is it", "tell me a joke"]


def say(kokoro, text):
    a, r = kokoro.create(text, voice="am_michael")
    n = int(len(a) * RATE / r)
    return np.interp(np.linspace(0, len(a), n, endpoint=False), np.arange(len(a)), a).astype(np.float32) * 0.6


def quiet(seconds):
    return (np.random.default_rng(1).standard_normal(int(seconds * RATE)) * 0.002).astype(np.float32)


def main():
    from kokoro_onnx import Kokoro

    import jarvis.listen
    from jarvis.config import project_path
    from jarvis.stt import Ears

    cfg = config.load()
    # The chime stays on (it changes what is recorded), but its sound is muted for the test.
    jarvis.listen.sd.play = lambda *args, **kwargs: None
    k = Kokoro(project_path(cfg["tts"]["kokoro_model"]), project_path(cfg["tts"]["kokoro_voices"]))
    ears = Ears(cfg)
    questions, cancels = [], []
    t0 = time.perf_counter()
    log = lambda what: print(f"  {time.perf_counter() - t0:5.1f}s  {what}", flush=True)  # noqa: E731

    def on_audio(audio, t_end, turn):
        # As in Jarvis: reuse the transcript made at the final pause.
        heard = listener.last_text if listener.last_text is not None else ears.transcribe(audio)
        text = strip_wake(heard, cfg["wake"]["phrases"])
        if not text:
            log(f"only the wake word ({heard!r}): keep listening")
            listener.listen_again(turn)
            return
        questions.append(text)
        log(f"question: {text!r}  ({len(audio) / RATE:.1f}s of audio)")
        time.sleep(0.5)  # Pretend Jarvis answers.
        log("reply finished -> follow-up window")
        listener.done_speaking(turn)

    def on_cancel():
        cancels.append(time.perf_counter())
        log("timed out, back to waiting")

    listener = Listener(cfg, WakeWord(cfg), lambda: log("listening"), on_audio, on_cancel,
                        transcribe=ears.transcribe)
    # Gaps allow for Jarvis's ~2 s wait after each question plus transcription, then the
    # 8 s follow-up window (a real person waits for Jarvis's spoken reply first anyway).
    timeline = [quiet(1), say(k, "Hey Jarvis, what's the weather in London tomorrow?"), quiet(6),
                say(k, "And what about Paris?"), quiet(8),
                say(k, "And what about Rome?"), quiet(5),
                say(k, "Hey Jarvis, what time is it?"), quiet(14),
                say(k, "Hey Jarvis."), quiet(1.2), say(k, "Tell me a joke."), quiet(14),
                say(k, "Hey Jarvis."), quiet(12)]
    spoken = iter(["Hey Jarvis, what's the weather in London tomorrow?", "And what about Paris?",
                   "And what about Rome?", "Hey Jarvis, what time is it?", "Hey Jarvis.", "Tell me a joke.",
                   "Hey Jarvis."])
    for chunk in timeline:
        if np.abs(chunk).max() > 0.05:  # Speech, not quiet: note when it starts.
            log(f"(plays {next(spoken)!r})")
        for i in range(0, len(chunk), 1600):
            listener._blocks.put(chunk[i:i + 1600])
            time.sleep(0.1)
    time.sleep(1)
    got = [re.sub(r"[^a-z' ]", "", q.lower()).strip() for q in questions]
    ok = got == EXPECTED and len(cancels) == 3
    print(f"questions: {got}\ntime-outs: {len(cancels)}")
    print("PASS" if ok else f"FAIL: expected questions {EXPECTED} and 3 time-outs")


if __name__ == "__main__":
    main()

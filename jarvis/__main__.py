"""Run Jarvis on the laptop.

    uv run python -m jarvis                  # talk: hold Right Ctrl, speak, let go
    uv run python -m jarvis --text           # type instead of talking (replies are still spoken)
    uv run python -m jarvis --text --mute    # type, and read the replies instead of hearing them
    uv run python -m jarvis say "Hello!"     # just say a sentence in Jarvis's voice
    uv run python -m jarvis --wav a.wav b.wav   # feed in recordings as if you'd said them (testing)
    uv run python -m jarvis --xiao           # talk through the XIAO, Jarvis's body (see bridge.py)

Add --no-face to run without the face window.
In text mode, type /reset to wipe Jarvis's memory of the conversation, or quit to stop.
"""

import argparse
import os
import sys
import threading
import time

import numpy as np

from . import config
from .llm import FILLERS


class NoFace:
    def set_state(self, state): pass
    def set_mood(self, mood): pass
    def set_caption(self, text): pass
    def close(self): pass


class Jarvis:
    def __init__(self, cfg: dict, face, mute: bool, need_ears: bool):
        from .llm import Brain
        from .stt import Ears
        from .tts import Voice

        self.cfg = cfg
        self.face = face
        t0 = time.perf_counter()
        print("Loading speech-to-text...", flush=True) if need_ears else None
        self.ears = Ears(cfg) if need_ears else None
        print("Loading voice...", flush=True) if not mute else None
        self.voice = None if mute else Voice(cfg)
        print(f"Loading {cfg['llm']['model']}...", flush=True)
        self.brain = Brain(cfg)
        self._turn = threading.Lock()
        self.respond(None)  # Start-up hello. Also makes the first real question quick.
        print(f"Ready ({time.perf_counter() - t0:.0f} s to load and say hello).", flush=True)

    # ---- One exchange ----
    def respond(self, text: str | None, t_heard: float | None = None) -> None:
        """Answer `text` out loud. With text=None, Jarvis says hello instead (used at start-up)."""
        with self._turn:
            t0 = t_heard or time.perf_counter()
            marks: dict = {}
            self.face.set_state("thinking")
            self.face.set_caption(f"You: {text}" if text else "Waking up...")

            def on_sound():
                marks.setdefault("sounds", []).append(time.perf_counter())
                marks.setdefault("sound", marks["sounds"][0])
                self.face.set_state("speaking")

            def printed(pieces):
                print("Jarvis: ", end="", flush=True)
                reply = ""
                for p in pieces:
                    now = time.perf_counter()
                    marks.setdefault("first_text", now)
                    if p in FILLERS.values():
                        marks["filler"] = True
                    elif marks.get("filler"):
                        marks.setdefault("answer_text", now)
                    reply += p
                    print(p, end="", flush=True)
                    yield p
                print(flush=True)
                if hasattr(self.face, "show_reply"):  # The XIAO shows the whole reply.
                    self.face.show_reply(reply.strip())
                else:
                    self.face.set_caption(f"Jarvis: {reply.strip()[:60]}")

            def on_tool(name, args):
                from .tools import describe_call
                print(f"\n   [looking up: {describe_call(name, args)}]", flush=True)
                self.face.set_state("thinking")
                self.face.set_caption(f"Looking up: {', '.join(str(v) for v in args.values())[:50]}")

            reply = (self.brain.reply(text, on_emotion=self.face.set_mood, on_tool=on_tool) if text
                     else self.brain.greet(on_emotion=self.face.set_mood))
            pieces = printed(reply)
            if self.voice:
                self.voice.speak(pieces, on_sound)
            else:
                for _ in pieces:
                    pass
            self.face.set_state("idle")
            s = self.brain.last_stats
            first = marks.get("sound") or marks.get("first_text")
            label = "first sound" if "sound" in marks else "first word"
            stutter = ""
            if self.voice:
                # Pauses inside the answer. The wait after "Let me check." is the lookup, not stutter.
                gaps = self.voice.last_gaps[1:] if marks.get("filler") else self.voice.last_gaps
                stutter = f", pauses {sum(gaps):.1f} s"
            # With a lookup, "Let me check." comes first; the real answer is the next thing said.
            answer = ""
            if marks.get("filler"):
                sounds = marks.get("sounds", [])
                t_ans = sounds[1] if len(sounds) > 1 else marks.get("answer_text")
                if t_ans:
                    answer = f", answer after {t_ans - t0:.2f} s"
            mood = f"face: {self.brain.last_mood or 'no tag'} | "
            if first:
                print(f"   [{mood}{label} after {first - t0:.2f} s{answer}{stutter} | model read {s.get('prompt_tokens')} tokens "
                      f"in {s.get('prompt_s')} s, wrote {s.get('reply_tokens')} at {s.get('tok_per_s')}/s]",
                      flush=True)

    def hear(self, audio: np.ndarray, t_released: float, text: str | None = None) -> str:
        """Transcribe (unless the listener already did, at the final pause) and answer.
        Returns "answered", "nothing" (nothing was said) or "wake" (only the wake word was
        said, so the question is still to come)."""
        if len(audio) == 0:
            self.face.set_state("idle")
            return "nothing"
        self.face.set_state("thinking")
        t = time.perf_counter()
        if text is None:
            text = self.ears.transcribe(audio)
            took = f"speech-to-text {time.perf_counter() - t:.2f} s"
        else:
            took = "transcribed during the pause"
        print(f"You: {text or '(nothing heard)'}   [{took}]", flush=True)
        if text and self.cfg["wake"]["enabled"]:
            from .wake import strip_wake

            text = strip_wake(text, self.cfg["wake"]["phrases"])
            if not text:
                print("   [that was just the wake word: listening for the question]", flush=True)
                return "wake"
        if not text:
            self.face.set_state("idle")
            return "nothing"
        self.respond(text, t_heard=t_released)
        return "answered"

    # ---- Modes ----
    def talk(self) -> None:
        from pynput import keyboard

        from .audio_in import _parse_key
        from .listen import Listener

        key_name = self.cfg["audio"]["push_to_talk_key"]
        key = _parse_key(key_name)
        wake = None
        if self.cfg["wake"]["enabled"]:
            from .wake import WakeWord

            wake = WakeWord(self.cfg)
        phrases = " / ".join(f'"{p}"' for p in self.cfg["wake"]["phrases"])
        hint = f"Say {phrases.split(' / ')[0]} or hold {key_name}" if wake else f"Hold {key_name} to talk"

        def on_listening():
            self.face.set_state("listening")
            self.face.set_caption("Listening...")

        def on_cancel():
            if wake:
                print(f"   [stopped listening: say {phrases.split(' / ')[0]} to talk again]", flush=True)
            self.face.set_state("idle")
            self.face.set_caption(hint)

        follow_up_s = self.cfg["hands_free"]["follow_up_s"]

        def on_follow_up():
            # After a reply Jarvis keeps listening for a while: make that visible, or it looks
            # as if the wake word is needed again (Kaylum's live test).
            print(f"   [listening for {follow_up_s:g} s more: just talk, no need for the wake word]", flush=True)
            self.face.set_state("listening")
            self.face.set_caption("Listening... (no need to say Hey Jarvis)")

        def on_audio(audio, t_end, turn):
            if listener.last_waited >= 0.1:
                why = ("you stopped mid-sentence" if listener.last_verdict == "hanging"
                       else "you might not have finished")
                print(f"   [{why}, so I waited {listener.last_waited:.1f} s longer]", flush=True)
            heard = self.hear(audio, t_end, listener.last_text)
            if heard == "wake":
                listener.listen_again(turn)
                return
            # After a reply, stay listening for a follow-up; otherwise wait for the wake word.
            if heard == "answered":
                listener.done_speaking(turn, follow_up=True)  # Shows it via on_follow_up.
            else:
                listener.done_speaking(turn, follow_up=False)
                self.face.set_caption(hint)

        listener = Listener(self.cfg, wake, on_listening, on_audio, on_cancel,
                            transcribe=self.ears.transcribe, on_follow_up=on_follow_up)
        held = threading.Event()

        def press(k):
            if k == key and not held.is_set():  # Windows repeats key-down while it's held.
                held.set()
                if self.voice and self.voice.speaking:
                    self.voice.stop()  # Talking over Jarvis interrupts it.
                listener.key_down()

        def release(k):
            if k == key and held.is_set():
                held.clear()
                listener.key_up()

        keyboard.Listener(on_press=press, on_release=release).start()
        listener.start()
        self.face.set_caption(hint)
        how = f"say {phrases}, or hold the {key_name} key" if wake else f"hold the {key_name} key"
        print(f"\nTo talk, {how}, then speak. Close the face window or press Ctrl+C to stop.\n", flush=True)
        while True:
            time.sleep(1)

    def text(self) -> None:
        print("\nType to Jarvis. /reset wipes its memory, quit stops.\n", flush=True)
        while True:
            try:
                line = input("You: ").strip()
            except EOFError:
                return
            if line.lower() in ("quit", "exit"):
                return
            if line == "/reset":
                self.brain.reset()
                print("(memory wiped)")
                continue
            if line:
                self.respond(line)

    def wav(self, paths: list[str]) -> None:
        import soundfile as sf

        for path in paths:
            audio, rate = sf.read(path, dtype="float32")
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
            print(f"\n(playing in {os.path.basename(path)} as if spoken)", flush=True)
            self.face.set_state("listening")
            time.sleep(0.5)
            self.hear(audio, time.perf_counter())


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m jarvis", description="Run Jarvis on the laptop.")
    ap.add_argument("command", nargs="?", choices=["say"], help="say: speak the given text and stop")
    ap.add_argument("words", nargs="*", help="text for the say command")
    ap.add_argument("--text", action="store_true", help="type instead of talking")
    ap.add_argument("--mute", action="store_true", help="don't speak replies (with --text)")
    ap.add_argument("--wav", nargs="+", metavar="FILE", help="feed in recordings as if spoken")
    ap.add_argument("--no-face", action="store_true", help="don't open the face window")
    ap.add_argument("--xiao", action="store_true",
                    help="talk through the XIAO (Jarvis's body) instead of the laptop microphone")
    ap.add_argument("--config", help="extra settings file to layer on top")
    ap.add_argument("--debug", action="store_true", help="print what each lookup returned")
    args = ap.parse_args()
    cfg = config.load(args.config)

    if args.command == "say":
        from .tts import Voice

        Voice(cfg).say(" ".join(args.words) or "Hello! I'm Jarvis.")
        return

    use_face = cfg["face"]["enabled"] and not args.no_face
    face = NoFace()
    if use_face:
        from .face_sim import Face

        face = Face(on_close=lambda: os._exit(0))

    def run():
        try:
            if args.xiao:
                from .bridge import DeviceFace
                from .bridge import run as run_bridge

                device_face = DeviceFace(face if use_face else None)
                jarvis = Jarvis(cfg, device_face, mute=False, need_ears=True)
                jarvis.brain.debug = args.debug
                run_bridge(jarvis, cfg, device_face)
                return
            jarvis = Jarvis(cfg, face, mute=args.mute and args.text,
                          need_ears=not args.text)
            jarvis.brain.debug = args.debug
            if args.wav:
                jarvis.wav(args.wav)
                time.sleep(1.5)
            elif args.text:
                jarvis.text()
            else:
                jarvis.talk()
        except Exception:
            import traceback

            traceback.print_exc()
        finally:
            if use_face:
                face.root.after(0, face.close)
            else:
                os._exit(0)

    if use_face:
        threading.Thread(target=run, daemon=True).start()
        face.run()
    else:
        run()


if __name__ == "__main__":
    sys.exit(main())

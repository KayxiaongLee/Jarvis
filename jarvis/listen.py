"""Hands-free listening: wake word, then record until you stop talking.

One microphone stream feeds everything:
  waiting    the wake word spotter listens for "Hey Jarvis" / "你好贾维斯"
  recording  after the wake word (or in the follow-up window after a reply), audio is
             kept until you stop talking: at each pause your words so far are transcribed
             and judged (turn.py), so a breath mid-sentence doesn't end the question. It
             starts 0.6 s before the wake word was spotted, so words said straight after
             "Hey Jarvis" aren't lost. The wake word is still listened for: said again
             (often in the follow-up window), it starts the recording afresh
  key        push-to-talk still works: hold the key to talk, as before
  busy       while Jarvis thinks or speaks, the microphone is ignored (otherwise Jarvis
             would hear itself), except that pressing the key interrupts it

Timings follow what GLaDOS and Jarvis found works (docs/RESEARCH.md): 32 ms voice
detection steps, about 0.7 s of silence ends a question, 10 s maximum, give up if
nothing is said within 5 s of the wake word.
"""

import queue
import threading
import time
from collections import deque
from collections.abc import Callable

import numpy as np
import sounddevice as sd

from .config import project_path

RATE = 16000
BLOCK = 1600  # 0.1 s
# The wake word is spotted 0.26-0.48 s after it ends. Audio from just before the spotting
# is kept, so a question said straight after "Hey Jarvis" keeps its first words.
PREROLL_BLOCKS = 6  # 0.6 s


def _beep() -> np.ndarray:
    """A short, soft two-note chime that says "I'm listening"."""
    t = np.arange(int(0.09 * 24000)) / 24000
    tone = lambda f: np.sin(2 * np.pi * f * t) * np.hanning(len(t))  # noqa: E731
    return (0.18 * np.concatenate([tone(880), tone(1320)])).astype(np.float32)


class Listener:
    def __init__(self, cfg: dict, wake, on_listening: Callable[[], None],
                 on_audio: Callable[[np.ndarray, float, int], None], on_cancel: Callable[[], None],
                 transcribe: Callable[[np.ndarray], str] | None = None,
                 on_follow_up: Callable[[], None] | None = None, mic: bool = True):
        import sherpa_onnx

        a, h = cfg["audio"], cfg["hands_free"]
        self.wake = wake  # WakeWord, or None for push-to-talk only.
        # Called when the follow-up window opens after a reply (defaults to on_listening).
        self.on_follow_up = on_follow_up or on_listening
        self.wake_phrases = cfg["wake"]["phrases"]
        # Speech-to-text, used at a pause to judge from your words whether you've finished.
        # Without it, any pause of silence_to_end_s ends the question (the old way).
        self.transcribe = transcribe
        self.on_listening, self.on_audio, self.on_cancel = on_listening, on_audio, on_cancel
        self.device = a["input_device"]
        self.out_device = a["output_device"]
        self.min_samples = int(a["min_seconds"] * RATE)
        self.silence_end = h["silence_to_end_s"]
        self.max_seconds = h["max_question_s"]
        self.start_timeout = h["start_timeout_s"]
        self.follow_up_s = h["follow_up_s"]
        self.chime = h.get("chime", True)
        vad_cfg = sherpa_onnx.VadModelConfig()
        vad_cfg.silero_vad.model = project_path(h["vad_model"])
        vad_cfg.silero_vad.threshold = h.get("vad_threshold", 0.5)
        vad_cfg.silero_vad.min_silence_duration = 0.25
        vad_cfg.silero_vad.min_speech_duration = 0.15
        vad_cfg.sample_rate = RATE
        self.vad = sherpa_onnx.VoiceActivityDetector(vad_cfg, buffer_size_in_seconds=30)
        self.window = vad_cfg.silero_vad.window_size  # 512 samples = 32 ms
        # How long a pause ends the question, by what the words so far look like (turn.py).
        self.pause_for = {"question": self.silence_end,
                          "statement": h.get("statement_pause_s", self.silence_end),
                          "unsure": h.get("unsure_pause_s", self.silence_end),
                          "hanging": h.get("max_pause_s", self.silence_end)}
        # End-of-turn model: must agree before a question is answered at the shortest pause.
        self.turn_detector = None
        self.turn_threshold = h.get("turn_threshold", 0.5)
        if h.get("turn_model") and transcribe is not None:
            from .turn import TurnDetector

            self.turn_detector = TurnDetector(cfg)
        self.last_waited = 0.0  # Extra silence waited for the last question (for the terminal).
        self.last_text: str | None = None  # Transcript made at the final pause, reused for the answer.
        self.last_verdict = ""
        self._speech_marks = 0  # Counts speech detections, to know when the words have changed.
        self._judged_marks = -1
        self._verdict = "question"
        self._text = ""

        self.state = "waiting"
        self.turn = 0  # Counts questions, so a finished old reply can't reopen the microphone.
        self._lock = threading.Lock()
        self._frames: list[np.ndarray] = []
        self._ignore_until = 0.0
        self._started = 0.0
        self._speech_seen = False
        self._silence = 0.0
        self._timeout = self.start_timeout
        self._keep_ignored = False
        self._recent: deque = deque(maxlen=PREROLL_BLOCKS)
        self._blocks: queue.Queue = queue.Queue()
        # mic=False: audio comes from elsewhere (the XIAO, through feed()), not this laptop.
        self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK,
                                      device=self.device, callback=self._callback) if mic else None
        threading.Thread(target=self._loop, daemon=True).start()

    # ---- Control (called by the conversation loop and the talk key) ----
    def start(self) -> None:
        if self._stream is not None:
            self._stream.start()

    def feed(self, block: np.ndarray) -> None:
        """Audio from another source (16 kHz mono float32, ideally 0.1 s blocks)."""
        self._blocks.put(block)

    def begin(self, timeout: float, ignore_s: float = 0.0) -> None:
        """Start recording a question now (used when the XIAO says it is listening)."""
        with self._lock:
            self._begin_recording(timeout, ignore_s=ignore_s)

    def finish(self) -> None:
        """End the question now with what was recorded (e.g. the XIAO's button was released)."""
        with self._lock:
            if self.state != "recording":
                return
            audio = self._take()
            self.last_text = None  # Not transcribed yet.
            self.state = "busy"
        self._deliver(audio)

    def stop(self) -> None:
        """Stop recording and ignore audio until begin() is called again."""
        with self._lock:
            self.state = "busy"
            self._frames = []

    def busy(self) -> None:
        """Jarvis is thinking or speaking: ignore the microphone."""
        with self._lock:
            self.state = "busy"

    def done_speaking(self, turn: int, follow_up: bool = True) -> None:
        """Jarvis finished replying to question `turn`: listen for a follow-up without the
        wake word (or just wait for the wake word if follow_up is False)."""
        with self._lock:
            if turn != self.turn or self.state == "key":
                return  # A newer question has started since; leave it alone.
            if not follow_up or self.follow_up_s <= 0:
                self._to_waiting()
                return
            self._begin_recording(self.follow_up_s, ignore_s=0.3)  # Let the speaker's echo die.
        self.on_follow_up()  # Show that Jarvis is still listening (no wake word needed).

    def key_down(self) -> None:
        with self._lock:
            self.state = "key"
            self._frames = []
        self.on_listening()

    def key_up(self) -> None:
        with self._lock:
            if self.state != "key":
                return
            audio = self._take()
            self.state = "busy"
        self._deliver(audio)

    # ---- Internals ----
    def _callback(self, indata, frames, time_info, status) -> None:
        self._blocks.put(indata[:, 0].copy())

    def _to_waiting(self, reset_wake: bool = True) -> None:
        """Back to waiting for the wake word. The spotter is reset when it may hold old
        audio (from before Jarvis spoke), but not when it has been listening all along."""
        self.state = "waiting"
        if self.wake and reset_wake:
            self.wake.reset()

    def listen_again(self, turn: int) -> None:
        """The last recording was only the wake word (you paused after "Hey Jarvis"): keep
        listening for the question. No second chime: one was already played."""
        with self._lock:
            if turn != self.turn or self.state == "key":
                return
            self._begin_recording(self.start_timeout, preroll=list(self._recent))
        self.on_listening()

    def _after_wake(self) -> None:
        """The wake word was just spotted: record the question, starting with the audio from
        just before the spotting. While the chime plays, audio is kept (you may already be
        talking) but doesn't count as you starting to speak."""
        self._begin_recording(self.start_timeout, ignore_s=0.35 if self.chime else 0.0,
                              preroll=list(self._recent), keep_ignored=True)

    def _begin_recording(self, timeout: float, ignore_s: float = 0.0,
                         preroll: list | None = None, keep_ignored: bool = False) -> None:
        self.state = "recording"
        self._frames = list(preroll or [])
        self._keep_ignored = keep_ignored
        self._speech_seen = False
        self._silence = 0.0
        self._started = time.perf_counter()
        self._timeout = timeout
        self._ignore_until = self._started + ignore_s
        self._judged_marks = -1
        self.last_waited = 0.0
        self.last_text = None
        self.vad.reset()
        for block in self._frames:  # The kept audio may already hold the start of the question.
            self._vad(block)

    def _take(self) -> np.ndarray:
        audio = np.concatenate(self._frames) if self._frames else np.zeros(0, np.float32)
        self._frames = []
        return audio

    def _deliver(self, audio: np.ndarray) -> None:
        if len(audio) < self.min_samples:
            self.on_cancel()
            with self._lock:
                self._to_waiting()
            return
        with self._lock:
            self.turn += 1
            turn = self.turn
        threading.Thread(target=self.on_audio, args=(audio, time.perf_counter(), turn), daemon=True).start()

    def _loop(self) -> None:
        while True:
            try:
                block = self._blocks.get(timeout=0.5)
            except queue.Empty:
                # No audio arriving (the XIAO's stream stalled or stopped). While recording,
                # count it as silence so the time-outs still happen.
                if self.state != "recording":
                    continue
                block = np.zeros(BLOCK, np.float32)
            heard = None
            finished = None
            with self._lock:
                self._recent.append(block)
                if self.state == "waiting" and self.wake:
                    heard = self.wake.feed(block)
                    if heard:
                        self._after_wake()
                elif self.state == "key":
                    self._frames.append(block)
                elif self.state == "recording":
                    # "Hey Jarvis" said while recording (often in the follow-up window, out of
                    # habit) would otherwise be heard as part of the question. Start afresh.
                    heard = self.wake.feed(block) if self.wake else None
                    if heard:
                        self._after_wake()
                    else:
                        finished = self._record(block)
            if heard:
                print(f"\n   [heard wake word: {heard}]", flush=True)
                self.on_listening()
                if self.chime:
                    sd.play(_beep(), 24000, device=self.out_device)
            if isinstance(finished, str):  # "cancel"
                self.on_cancel()
            elif finished is not None:
                self._deliver(finished)

    def _vad(self, block: np.ndarray) -> None:
        """Run the voice detector over a block: has speech started, and how long since it stopped?"""
        for i in range(0, len(block) - self.window + 1, self.window):
            self.vad.accept_waveform(block[i:i + self.window])
            if self.vad.is_speech_detected():
                self._speech_seen = True
                self._silence = 0.0
                self._speech_marks += 1  # Speaking again: the next pause gets judged afresh.
            elif self._speech_seen:
                self._silence += self.window / RATE
        while not self.vad.empty():
            self.vad.pop()  # Segments aren't used; only the live speech/silence signal is.

    def _turn_over(self) -> bool:
        """You've gone quiet (at least silence_to_end_s). Finished, or just pausing?

        The words so far are transcribed once per pause and judged (turn.judge_words):
          question   ends like a question, and the end-of-turn model agrees: end now
          statement  might be finished or not ("my friend Sam over here"): wait
                     statement_pause_s
          hanging    stopped mid-sentence ("...it takes to", "um"): wait max_pause_s
        """
        if self.transcribe is None:
            return True
        if self._judged_marks != self._speech_marks:  # New words since the last judgement.
            from .turn import judge_words
            from .wake import strip_wake

            self._judged_marks = self._speech_marks
            audio = np.concatenate(self._frames)
            self._text = self.transcribe(audio)
            self._verdict = judge_words(strip_wake(self._text, self.wake_phrases))
            if self._verdict == "question" and self.turn_detector is not None:
                if self.turn_detector.finished(audio) < self.turn_threshold:
                    self._verdict = "statement"  # Sounds unfinished: give it a little longer.
        if self._silence < self.pause_for[self._verdict]:
            return False
        self.last_text, self.last_verdict = self._text, self._verdict
        return True

    def _record(self, block: np.ndarray):
        """Returns None while still recording, the audio when the question ended, or 'cancel'."""
        now = time.perf_counter()
        if now < self._ignore_until:  # The chime, or the tail of Jarvis's own voice.
            if self._keep_ignored:  # After the wake word: you may already be talking.
                self._frames.append(block)
            return None
        self._frames.append(block)
        self._vad(block)
        elapsed = now - self._started
        if self._speech_seen and self._silence >= self.silence_end and self._turn_over():
            self.last_waited = max(0.0, self._silence - self.silence_end)
            self.state = "busy"
            return self._take()
        if self._speech_seen and elapsed >= self.max_seconds:
            self.state = "busy"
            return self._take()
        if not self._speech_seen and elapsed >= self._timeout:
            self._frames = []
            # The spotter heard everything while recording; resetting it here would lose a
            # "Hey Jarvis" said just as the window closes.
            self._to_waiting(reset_wake=False)
            return "cancel"
        return None

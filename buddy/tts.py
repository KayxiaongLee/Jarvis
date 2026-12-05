"""The speaking part: turns streamed text into speech, chunk by chunk.

The first chunk is cut short (at the first comma, or after a few words) so the
buddy starts talking as early as possible. After that it speaks sentence by
sentence. Making audio and playing it happen on separate threads, so the next
chunk is being made while the current one plays.
"""

import queue
import re
import threading
import time
from collections.abc import Callable, Iterable

import numpy as np
import onnxruntime
import sounddevice as sd

from .config import project_path

# The Chinese voice model prints dozens of harmless "could not constant fold" warnings
# when it loads. Only show real errors.
onnxruntime.set_default_logger_severity(3)

# English punctuation counts only when followed by a space (so "3.5" isn't a sentence end).
# Chinese punctuation (，。！？；：、) needs no space after it.
SENTENCE_END = re.compile(r"[.!?](?=\s|$)|[。！？]")
CLAUSE_BREAK = re.compile(r"[,;:.!?—](?=\s|$)|[，。！？；：、]")
CJK = re.compile(r"[㐀-鿿]")
# One "word" for counting: a Chinese character, or a run of anything else without spaces.
TOKEN = re.compile(r"[㐀-鿿　-〿＀-￯]|[^\s㐀-鿿　-〿＀-￯]+")


def words(text: str) -> float:
    """Roughly how many words: two Chinese characters count as about one word."""
    return sum(0.5 if CJK.match(t) else 1 for t in TOKEN.findall(text))


def is_chinese(text: str) -> bool:
    return bool(CJK.search(text))


def clean(text: str) -> str:
    """Remove anything that shouldn't be read aloud."""
    text = re.sub(r"\[[^\]]{0,24}\]", "", text)  # Stray emotion tags.
    text = re.sub(r"\*[^*]{0,200}\*", "", text)  # *Stage directions* aren't read out.
    text = re.sub(r"\s+([,.!?])", r"\1", text)  # Tidy spaces left before punctuation.
    text = re.sub(r"\s*°\s*[CF]?\b", " degrees", text)  # "11°C" -> "11 degrees"
    text = text.replace("km/h", "kilometres an hour")
    text = re.sub(r"[*_#`~]|[\U0001F300-\U0001FAFF☀-➿]", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Chunker:
    """Cuts streamed text into pieces to speak.

    The first piece ends at the first comma (or after a few words) so speech starts early.
    After that, `later` decides: "sentence" waits for each full sentence; "clause" also
    cuts at commas once a piece has at least `clause_min_words` words, so long sentences
    start being turned into audio sooner.
    """

    def __init__(self, first_max_words: int, later: str = "sentence", clause_min_words: int = 6):
        self.first_max_words = first_max_words
        self.later = later
        self.clause_min_words = clause_min_words
        self.buffer = ""
        self.count = 0

    def feed(self, piece: str) -> list[str]:
        self.buffer += piece
        out = []
        while (chunk := self._take()) is not None:
            if chunk:
                out.append(chunk)
        return out

    def flush(self) -> list[str]:
        rest, self.buffer = clean(self.buffer), ""
        return [rest] if rest else []

    def _take(self) -> str | None:
        if self.count == 0:
            for m in CLAUSE_BREAK.finditer(self.buffer):
                if words(self.buffer[: m.end()]) >= 2:
                    return self._cut(m.end())
            return self._force_cut(self.first_max_words)
        if self.later == "grow":
            # Each piece may be about twice as long as the one before (8, 16, 32... words), so
            # the next piece is usually ready before the current one finishes playing.
            target = min(self.first_max_words * 2 ** self.count, 40)
            m = SENTENCE_END.search(self.buffer)
            if m and words(self.buffer[: m.end()]) <= target:
                return self._cut(m.end())
            for m in CLAUSE_BREAK.finditer(self.buffer):
                if target / 2 <= words(self.buffer[: m.end()]) <= target:
                    return self._cut(m.end())
            return self._force_cut(target)
        if self.later == "clause":
            for m in CLAUSE_BREAK.finditer(self.buffer):
                if words(self.buffer[: m.end()]) >= self.clause_min_words:
                    return self._cut(m.end())
        m = SENTENCE_END.search(self.buffer)
        return self._cut(m.end()) if m else None

    def _force_cut(self, limit: float) -> str | None:
        """Cut after about `limit` words if no punctuation came in time.

        Only once another word has started after them, so a word still being written
        is never cut in half.
        """
        count = 0.0
        found = list(TOKEN.finditer(self.buffer))
        for i, t in enumerate(found):
            count += 0.5 if CJK.match(t.group()) else 1
            if count >= limit and i + 1 < len(found):
                return self._cut(t.end())
        return None

    def _cut(self, end: int) -> str:
        chunk, self.buffer = self.buffer[:end], self.buffer[end:]
        self.count += 1
        return clean(chunk)


def raise_priority() -> None:
    """Ask Windows to favour this process (the voice) over the model when both want the CPU."""
    import ctypes
    import sys

    if sys.platform == "win32":
        ABOVE_NORMAL = 0x00008000
        kernel32 = ctypes.windll.kernel32
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), ABOVE_NORMAL)


class Voice:
    def __init__(self, cfg: dict):
        t = cfg["tts"]
        self.first_max_words = t["first_chunk_max_words"]
        self.later_chunks = t.get("later_chunks", "sentence")
        self.clause_min_words = t.get("clause_min_words", 6)
        self.pause = t["pause_between_chunks"]
        self.simulate = False  # True: don't play, just wait as long as playing would (for tests).
        self.device = cfg["audio"]["output_device"]
        self._stop = threading.Event()
        self.speaking = False
        self.last_stutter = 0.0  # Seconds of silence mid-reply while waiting for audio.
        self.last_gaps: list[float] = []  # That silence before each piece after the first.
        self.last_chunks: list[str] = []  # The pieces as spoken.
        if t["engine"] == "piper":
            from piper_tts import PiperVoice

            piper = PiperVoice.load(project_path(t["piper_model"]))

            def synth(text):
                parts = list(piper.synthesize(text))
                return np.concatenate([p.audio_float_array for p in parts]), parts[0].sample_rate
        else:
            from kokoro_onnx import Kokoro

            kokoro = Kokoro(project_path(t["kokoro_model"]), project_path(t["kokoro_voices"]))

            def synth(text):
                return kokoro.create(text, voice=t["voice"], speed=t["speed"], lang="en-us")
        self.english = synth
        self.chinese = self._load_chinese(t) if t.get("chinese") else None
        self.english("Warming up.")

    @staticmethod
    def _load_chinese(t: dict):
        """Kokoro's Chinese model (v1.1-zh) with Misaki for Chinese pronunciation.

        Use the fp16 or full model: the int8 one took 23 s for 4 s of speech on this
        laptop, against 2.4 s for the others.
        """
        from kokoro_onnx import Kokoro
        from kokoro_onnx.tokenizer import Tokenizer
        from misaki import zh

        kokoro = Kokoro(project_path(t["zh_model"]), project_path(t["zh_voices"]),
                        vocab_config=project_path(t["zh_config"]))
        english = Tokenizer()
        # English words inside Chinese text (like "Python") use the English pronunciation.
        g2p = zh.ZHG2P(version="1.1", en_callable=lambda w: english.phonemize(w, lang="en-us"))

        def synth(text):
            phonemes, _ = g2p(text)
            return kokoro.create(phonemes, voice=t["zh_voice"], speed=t["speed"], is_phonemes=True)

        synth("你好。")  # Warm up.
        return synth

    def synth(self, text: str):
        """Make audio for one piece of text, in Chinese if it contains Chinese characters."""
        if self.chinese and is_chinese(text):
            return self.chinese(text)
        return self.english(text)

    def stop(self) -> None:
        """Stop talking now (for example when you start speaking again)."""
        self._stop.set()
        sd.stop()

    def say(self, text: str, on_sound: Callable[[], None] | None = None) -> None:
        self.speak([text], on_sound)

    def speak(self, pieces: Iterable[str], on_sound: Callable[[], None] | None = None) -> None:
        """Speak text as it arrives. Returns when everything has been said (or stop() was called)."""
        self._stop.clear()
        self.speaking = True
        chunks: queue.Queue = queue.Queue()
        audio: queue.Queue = queue.Queue()

        def make_audio():
            while (chunk := chunks.get()) is not None:
                if self._stop.is_set():
                    break
                samples, rate = self.synth(chunk)
                audio.put((samples, rate, chunk))
            audio.put(None)

        self.last_stutter = 0.0
        self.last_gaps = []
        self.last_chunks = []

        def play_audio():
            first = True
            while True:
                waited = time.perf_counter()
                item = audio.get()
                if item is None:
                    break
                if not first:
                    self.last_gaps.append(time.perf_counter() - waited)
                    self.last_stutter += self.last_gaps[-1]
                if self._stop.is_set():
                    continue  # Drain the queue without playing.
                self.last_chunks.append(item[2])
                if on_sound:
                    on_sound()  # Called as each chunk starts playing.
                first = False
                if self.simulate:
                    time.sleep(len(item[0]) / item[1])
                else:
                    sd.play(item[0], item[1], device=self.device)
                    sd.wait()
                if not self._stop.is_set():
                    time.sleep(self.pause)

        maker = threading.Thread(target=make_audio, daemon=True)
        player = threading.Thread(target=play_audio, daemon=True)
        maker.start()
        player.start()
        chunker = Chunker(self.first_max_words, self.later_chunks, self.clause_min_words)
        try:
            for piece in pieces:
                if self._stop.is_set():
                    break
                for chunk in chunker.feed(piece):
                    chunks.put(chunk)
            if not self._stop.is_set():
                for chunk in chunker.flush():
                    chunks.put(chunk)
        finally:
            if hasattr(pieces, "close"):
                pieces.close()  # Stops the model writing if we were interrupted.
            chunks.put(None)
            maker.join()
            player.join()
            self.speaking = False

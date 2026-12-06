"""Wake word: listens all the time for "Hey Jarvis" (or "你好贾维斯").

Uses sherpa-onnx keyword spotting with a small English + Chinese model. The wake
phrases are plain text in config.yaml. They are turned into the model's sound units
automatically: English words through the model's pronunciation dictionary, Chinese
characters through pinyin. So the wake word can be changed without any training.
"""

from pathlib import Path

import numpy as np

from .config import project_path

RATE = 16000


def _phones_en(phrase: str, lexicon: dict[str, str]) -> str:
    out = []
    for word in phrase.upper().replace(",", " ").split():
        if word not in lexicon:
            raise ValueError(f"The wake word '{word}' isn't in the model's English dictionary.")
        out.append(lexicon[word])
    return " ".join(out)


def _phones_zh(phrase: str) -> str:
    from pypinyin import Style, pinyin

    initials = pinyin(phrase, style=Style.INITIALS, strict=False)
    finals = pinyin(phrase, style=Style.FINALS_TONE, strict=False)
    units = []
    for (i,), (f,) in zip(initials, finals):
        units += [u for u in (i, f) if u]
    return " ".join(units)


def strip_wake(text: str, phrases: list[str]) -> str:
    """Remove a wake phrase from the start of a transcript: "Hey Jarvis, what time is it?"
    becomes "what time is it?". Returns "" if the transcript was only the wake phrase.

    The recording starts slightly before the wake word was spotted (so the question's first
    words aren't lost), which can catch the end of the phrase: "Jarvis, what time is it?".
    So the end of a phrase is removed too ("Jarvis", or "贾维斯" for Chinese)."""
    import re

    for phrase in phrases:
        chinese = bool(re.search(r"[㐀-鿿]", phrase))
        words = list(phrase.replace(" ", "")) if chinese else re.split(r"[\s,]+", phrase.strip())
        words = [w for w in words if w]
        shortest = 2 if chinese else 1  # A single Chinese character is too likely a real word.
        # Whole phrase first, then shorter and shorter endings of it.
        for start in range(0, len(words) - shortest + 1):
            parts = [re.escape(w) for w in words[start:]]
            if chinese:  # Chinese runs words together: "你好贾维斯今天天气怎么样".
                after = r"[\W_]*"
            elif start == 0:  # The whole phrase, then a gap: "Hey Jarvis what's up".
                after = r"(?:[\W_]+|$)"
            else:  # Just "Jarvis": only as a greeting ("Jarvis, ...") so "Jarvis is great" stays.
                after = r"(?:\s*[,.!?]+\s*|\s*$)"
            m = re.match(r"^\W*" + r"[\W_]*".join(parts) + after, text, re.I)
            if m:
                return text[m.end():].strip()
    return text


class WakeWord:
    def __init__(self, cfg: dict):
        import sherpa_onnx

        w = cfg["wake"]
        d = Path(project_path(w["model_dir"]))
        lexicon = {}
        for line in (d / "en.phone").read_text(encoding="utf-8").splitlines():
            word, _, phones = line.partition(" ")
            lexicon.setdefault(word, phones.strip())
        lines = []
        for phrase in w["phrases"]:
            is_zh = any("㐀" <= ch <= "鿿" for ch in phrase)
            phones = _phones_zh(phrase) if is_zh else _phones_en(phrase, lexicon)
            label = phrase.upper().replace(" ", "_")
            lines.append(f"{phones} :{w['boost']} #{w['threshold']} @{label}")
            # Extra ways of saying the same phrase (accents, quick speech), same label.
            for alt in w.get("variants", {}).get(phrase, []):
                lines.append(f"{alt} :{w['boost']} #{w['threshold']} @{label}")
        keywords = d / "jarvis_keywords.txt"
        keywords.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.keywords = lines
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(d / "tokens.txt"),
            encoder=str(d / w.get("encoder", "encoder-epoch-13-avg-2-chunk-16-left-64.int8.onnx")),
            decoder=str(d / "decoder-epoch-13-avg-2-chunk-16-left-64.onnx"),
            joiner=str(d / "joiner-epoch-13-avg-2-chunk-16-left-64.int8.onnx"),
            keywords_file=str(keywords), num_threads=1,
            keywords_score=w["boost"], keywords_threshold=w["threshold"])
        self.stream = self.spotter.create_stream()

    def reset(self) -> None:
        self.stream = self.spotter.create_stream()

    def feed(self, samples: np.ndarray) -> str | None:
        """Feed microphone audio (16 kHz mono float32). Returns the wake phrase if heard."""
        self.stream.accept_waveform(RATE, samples.astype(np.float32))
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            hit = self.spotter.get_result(self.stream)
            if hit:
                self.spotter.reset_stream(self.stream)
                return hit
        return None

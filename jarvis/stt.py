"""Speech to text: Parakeet for English, SenseVoice for Chinese.

Parakeet is the most accurate for English but knows no Chinese. SenseVoice
handles Chinese well but is weaker at English, and its language detection
proved useless in testing (it labelled every clip, English included, as
Cantonese). So both run on each recording: if SenseVoice wrote Chinese
characters, its text is used; otherwise Parakeet's is. SenseVoice adds about
0.2 seconds.
"""

import re

import numpy as np

from .config import project_path

CJK = re.compile(r"[㐀-鿿]")
LATIN_WORD = re.compile(r"[A-Za-z]+")


def is_mostly_chinese(text: str) -> bool:
    """True if SenseVoice's text is really Chinese. English speech sometimes comes back as one
    stray character plus letters ("Hey Jarvis" became "嘿EY BY"), so a single character isn't
    enough: Chinese characters must be at least twice the number of English words. Chinese
    with an English word in it ("今天NBA比赛怎么样") still counts as Chinese."""
    chars = len(CJK.findall(text))
    return chars > 0 and chars >= 2 * len(LATIN_WORD.findall(text))


class Ears:
    def __init__(self, cfg: dict):
        import onnx_asr

        s = cfg["stt"]
        self.model = onnx_asr.load_model(s["model"], quantization=s["quantization"])
        self.model.recognize(np.zeros(16000, dtype=np.float32), sample_rate=16000)  # Warm up.
        self.chinese = None
        if s.get("chinese"):
            import sherpa_onnx

            d = project_path(s["sensevoice_dir"])
            self.chinese = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=f"{d}/model.int8.onnx", tokens=f"{d}/tokens.txt", num_threads=4, use_itn=True)
        self.last_language = "en"

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        """audio: mono float32. Returns the text, or "" if nothing was said."""
        if len(audio) < sample_rate * 0.2 or np.abs(audio).max() < 0.005:
            return ""
        audio = audio.astype(np.float32)
        if self.chinese is not None:
            stream = self.chinese.create_stream()
            stream.accept_waveform(sample_rate, audio)
            self.chinese.decode_stream(stream)
            text = stream.result.text.strip()
            if is_mostly_chinese(text):
                self.last_language = "zh"
                return text
        self.last_language = "en"
        return self.model.recognize(audio, sample_rate=sample_rate).strip()

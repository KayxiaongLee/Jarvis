"""Has the speaker finished, or just paused for breath?

Silence alone can't tell a breath in the middle of a sentence from the end of a question.
Two signals are used when you go quiet (see Listener._turn_over):
  judge_words   what you've said so far: "...how long it takes to" is clearly unfinished
  TurnDetector  Pipecat's Smart Turn v3 model, which listens to rhythm and intonation and
                gives a probability that you've finished (English and Chinese supported)
On Kaylum's voice the model alone was unreliable (it scored "...how long it takes to" 0.97
finished, and a complete question 0.07), so it is only used to confirm a question.

Model: smart-turn-v3.2-cpu.onnx from huggingface.co/pipecat-ai/smart-turn-v3 (BSD 2-clause).
It expects Whisper's audio features. The official example gets them from the `transformers`
library; the same calculation is done here with numpy, so that big library isn't needed.
"""

import re

import numpy as np

from .config import project_path

# Words a sentence (almost) never ends on: you've paused mid-sentence. Kept strict, because a
# real question can end on words like "do", "is" or "about" ("What can you do?").
HANGING_EN = {"and", "but", "or", "because", "cause", "the", "a", "an", "my", "your", "our",
              "their", "of", "to", "if", "than", "um", "uh", "er", "erm", "uhm", "hmm", "mm"}
HANGING_ZH = ("的", "和", "跟", "与", "或者", "还是", "因为", "所以", "但是", "然后", "就是",
              "那个", "这个", "嗯", "呃", "如果", "而且", "还有", "把", "给", "在", "对")
# Words a finished sentence can end on, but that usually mean more is coming when the speech
# recogniser didn't hear the sentence end (no full stop or question mark): "So what we're
# gonna do is", "I want to go with". Object pronouns ("...to you") aren't here: they end
# sentences all the time.
LEADING_EN = {"is", "are", "was", "were", "am", "be", "been", "gonna", "wanna", "gotta", "going",
              "want", "need", "so", "then", "with", "about", "for", "from", "in", "on", "at",
              "into", "that", "this", "these", "those", "which", "who", "what", "when", "where",
              "how", "why", "just", "like", "can", "could", "would", "should", "will", "i", "we",
              "they", "i'm", "we're", "they're", "there's", "it's", "get", "got", "also", "maybe",
              "really", "very", "some", "any", "more", "not", "first", "next", "um", "uh"}


def judge_words(text: str) -> str:
    """What the words so far suggest:
      question   ends with "?" ("What time is it?")
      statement  ends with "." or "!": the recogniser heard the sentence end
      unsure     no final punctuation: you may be mid-thought (English only: Parakeet adds
                 punctuation when a sentence sounds finished, and in Kaylum's live test left
                 it off "So what we're gonna do is")
      hanging    clearly stopped mid-sentence ("...it takes to", "um", "...gonna do is")
    """
    t = text.strip()
    if not t:
        return "hanging"  # Nothing but the wake word (or nothing clear) yet.
    if re.search(r"[㐀-鿿]", t):  # SenseVoice often leaves punctuation off, so it isn't used.
        core = re.sub(r"[\s，。！？、,.!?…]+$", "", t)
        if core.endswith(HANGING_ZH) or t.endswith(("，", "、", ",")):
            return "hanging"
        asks = ("吗", "呢", "怎么样", "什么", "多少", "几点", "为什么", "哪里", "谁", "几号")
        return "question" if t.endswith(("？", "?")) or core.endswith(asks) else "statement"
    words = re.findall(r"[a-z']+", t.lower())
    last = words[-1] if words else ""
    if last in HANGING_EN or t.endswith((",", "...", "…", "-")):
        return "hanging"
    if t.endswith("?"):
        return "question"
    if t.endswith((".", "!")):
        return "statement"
    return "hanging" if last in LEADING_EN else "unsure"

RATE = 16000
SECONDS = 8  # The model looks at (up to) the last 8 seconds.
N_FFT, HOP, N_MELS = 400, 160, 80


def _hz_to_mel(f):
    """Slaney mel scale, as Whisper uses: linear below 1 kHz, logarithmic above."""
    f = np.asarray(f, dtype=np.float64)
    mel = 3.0 * f / 200.0
    log_part = f >= 1000.0
    return np.where(log_part, 15.0 + np.log(np.maximum(f, 1e-10) / 1000.0) / (np.log(6.4) / 27.0), mel)


def _mel_to_hz(m):
    m = np.asarray(m, dtype=np.float64)
    f = 200.0 * m / 3.0
    log_part = m >= 15.0
    return np.where(log_part, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), f)


def _mel_filters() -> np.ndarray:
    """80 triangular filters from 0 to 8 kHz, Slaney-normalised (Whisper's filter bank)."""
    fft_freqs = np.linspace(0, RATE / 2, 1 + N_FFT // 2)
    mel_points = np.linspace(_hz_to_mel(0.0), _hz_to_mel(RATE / 2), N_MELS + 2)
    hz = _mel_to_hz(mel_points)
    diff = np.diff(hz)
    slopes = hz[None, :] - fft_freqs[:, None]
    down = -slopes[:, :-2] / diff[:-1]
    up = slopes[:, 2:] / diff[1:]
    filters = np.maximum(0.0, np.minimum(down, up))  # (freq bins, mels)
    filters *= 2.0 / (hz[2:N_MELS + 2] - hz[:N_MELS])
    return filters.astype(np.float32)


class TurnDetector:
    def __init__(self, cfg: dict):
        import onnxruntime as ort

        h = cfg["hands_free"]
        opts = ort.SessionOptions()
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1  # One core is plenty, and leaves the rest for the others.
        self.session = ort.InferenceSession(project_path(h["turn_model"]), sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        self.filters = _mel_filters()
        self.window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)).astype(np.float32)
        self.finished(np.zeros(RATE, np.float32))  # Warm up.

    def _features(self, audio: np.ndarray) -> np.ndarray:
        n = SECONDS * RATE
        audio = audio[-n:]
        audio = np.pad(audio, (n - len(audio), 0))  # Silence goes at the start, speech at the end.
        audio = (audio - audio.mean()) / np.sqrt(audio.var() + 1e-7)
        # Short-time Fourier transform: 25 ms windows every 10 ms, centred, reflect-padded.
        padded = np.pad(audio, (N_FFT // 2, N_FFT // 2), mode="reflect")
        frames = np.lib.stride_tricks.sliding_window_view(padded, N_FFT)[::HOP]
        power = np.abs(np.fft.rfft(frames * self.window, axis=1)) ** 2  # (frames, freq bins)
        mel = np.maximum(power @ self.filters, 1e-10).T  # (mels, frames)
        log = np.log10(mel)[:, :-1]  # Whisper drops the last frame: 800 frames for 8 s.
        log = np.maximum(log, log.max() - 8.0)
        return ((log + 4.0) / 4.0).astype(np.float32)[None]

    def finished(self, audio: np.ndarray) -> float:
        """Probability (0-1) that the speaker has finished, given their turn so far."""
        out = self.session.run(None, {"input_features": self._features(audio.astype(np.float32))})
        return float(out[0][0][0])

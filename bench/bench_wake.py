"""Wake-word test: does "Hey Jarvis" get heard, and how often does Jarvis wake by mistake?

    uv run python bench/bench_wake.py                  # synthetic test (Kokoro voices)
    uv run python bench/bench_wake.py --long FILE      # count false wake-ups over a long recording
    uv run python bench/bench_wake.py --threshold 0.3 --boost 2.0

Positive clips: "Hey Jarvis" (and "你好贾维斯") said by several Kokoro voices at different
speeds, alone and followed by a question. Negative clips: ordinary sentences, including
sound-alikes ("hey", "Travis", "Harvey", "service") that should NOT wake Jarvis.
"""

import sys
import time

import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from jarvis import config  # noqa: E402
from jarvis.wake import WakeWord  # noqa: E402

RATE = 16000
POSITIVE_EN = ["Hey Jarvis.", "Hey Jarvis, what's the weather like today?", "Hey Jarvis, tell me a joke."]
POSITIVE_ZH = ["你好贾维斯。", "你好贾维斯，今天天气怎么样？"]
NEGATIVE = [
    "Hey, how are you doing today?",
    "My friend Travis and I went to the cinema last night.",
    "Hey there, could you pass me the salt?",
    "Somebody left their bag on the bus.",
    "Betty bought a bit of butter.",
    "That was a really bad idea, honestly.",
    "Hey Siri, set an alarm for seven.",
    "The body of the car was badly damaged.",
    "We should study for the exam on Monday.",
    "He said hey to everybody at the party.",
    "Let's grab a coffee and talk about the project.",
    "The weather has been really strange this week.",
    "I think the Harvard system works well for new staff.",
    "Hey, Harvey, is that the service entrance?",  # sounds a little like "hey Jarvis", borderline
]
EN_VOICES = ["af_heart", "am_michael", "bf_emma", "am_adam", "af_bella", "bm_george"]
ZH_VOICES = ["zf_001", "zm_010"]


def to16k(a: np.ndarray, rate: int) -> np.ndarray:
    n = int(len(a) * RATE / rate)
    return np.interp(np.linspace(0, len(a), n, endpoint=False), np.arange(len(a)), a).astype(np.float32)


def pad(a: np.ndarray) -> np.ndarray:
    silence = np.zeros(RATE, np.float32)
    noise = (np.random.default_rng(0).standard_normal(len(a) + 2 * RATE) * 0.002).astype(np.float32)
    return np.concatenate([silence, a, silence]) + noise


def run_clip(wake: WakeWord, audio: np.ndarray) -> list[str]:
    wake.reset()
    hits = []
    for i in range(0, len(audio), 1600):  # Feed 0.1 s at a time, like the microphone.
        hit = wake.feed(audio[i:i + 1600])
        if hit:
            hits.append(hit)
    return hits


def synthetic(wake: WakeWord, cfg: dict) -> None:
    from kokoro_onnx import Kokoro

    from jarvis.config import project_path
    from jarvis.tts import Voice

    en = Kokoro(project_path(cfg["tts"]["kokoro_model"]), project_path(cfg["tts"]["kokoro_voices"]))
    zh = Voice._load_chinese({**cfg["tts"]}) if cfg["tts"].get("chinese") else None
    found = total = 0
    print("Should wake:")
    for text in POSITIVE_EN:
        for voice in EN_VOICES:
            for speed in (0.9, 1.1):
                a, r = en.create(text, voice=voice, speed=speed)
                hits = run_clip(wake, pad(to16k(a, r)))
                total += 1
                found += bool(hits)
                if not hits:
                    print(f"  MISSED  {voice} x{speed}: {text}")
    if zh:
        for text in POSITIVE_ZH:
            for voice in ZH_VOICES:
                cfg_v = {**cfg["tts"], "zh_voice": voice}
                a, r = Voice._load_chinese(cfg_v)(text) if voice != cfg["tts"]["zh_voice"] else zh(text)
                hits = run_clip(wake, pad(to16k(a, r)))
                total += 1
                found += bool(hits)
                if not hits:
                    print(f"  MISSED  {voice}: {text}")
    print(f"  heard {found} of {total}")
    false = 0
    print("Should NOT wake:")
    for text in NEGATIVE:
        for voice in EN_VOICES[:3]:
            a, r = en.create(text, voice=voice)
            hits = run_clip(wake, pad(to16k(a, r)))
            if hits:
                false += 1
                print(f"  WOKE    {voice}: {text}  -> {hits}")
    print(f"  false wake-ups: {false} of {len(NEGATIVE) * 3} clips")


def long_file(wake: WakeWord, path: str) -> None:
    import subprocess

    import soundfile as sf

    import tempfile

    tmp = str(__import__("pathlib").Path(tempfile.gettempdir()) / "jarvis_wake16k.wav")  # Not next to the source file.
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(RATE), tmp], check=True)
    audio, _ = sf.read(tmp, dtype="float32")
    __import__("os").remove(tmp)
    hours = len(audio) / RATE / 3600
    t = time.time()
    wake.reset()
    hits = []
    for i in range(0, len(audio), 1600):
        hit = wake.feed(audio[i:i + 1600])
        if hit:
            hits.append((i / RATE, hit))
    print(f"{hours * 60:.0f} min of audio checked in {time.time() - t:.0f} s: {len(hits)} false wake-ups "
          f"({len(hits) / hours:.1f} per hour)")
    for sec, hit in hits:
        print(f"  at {int(sec // 60)}:{int(sec % 60):02d}  {hit}")


def main() -> None:
    cfg = config.load(sys.argv[sys.argv.index("--config") + 1] if "--config" in sys.argv else None)
    if "--threshold" in sys.argv:
        cfg["wake"]["threshold"] = float(sys.argv[sys.argv.index("--threshold") + 1])
    if "--boost" in sys.argv:
        cfg["wake"]["boost"] = float(sys.argv[sys.argv.index("--boost") + 1])
    wake = WakeWord(cfg)
    print(f"threshold {cfg['wake']['threshold']}, boost {cfg['wake']['boost']}")
    if "--long" in sys.argv:
        long_file(wake, sys.argv[sys.argv.index("--long") + 1])
    else:
        synthetic(wake, cfg)


if __name__ == "__main__":
    main()

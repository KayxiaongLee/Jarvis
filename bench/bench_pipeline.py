"""Time the real pipeline: your recorded question -> Parakeet -> Qwen -> Kokoro.

    uv run python bench/bench_pipeline.py                    # compare chunking strategies
    uv run python bench/bench_pipeline.py --play             # also play the replies
    uv run python bench/bench_pipeline.py --strategy clause  # one strategy only
    uv run python bench/bench_pipeline.py --llm-threads 2 --tts-threads 2 --model qwen3.5:2b
    uv run python bench/bench_pipeline.py --style leadin     # replies open with "Sure!", "Ooh," etc.

What it measures, for each recorded question in bench/clips/voice_*.wav:
  - speech-to-text time
  - how long the model takes to produce the first chunk worth speaking
  - how long Kokoro takes to turn that chunk into audio
  - the total: time from the end of your question to the buddy's first sound,
    including an assumed 0.5 s of silence the buddy waits for to know you've stopped
  - gaps: any moment where the next chunk of speech wasn't ready in time

The model keeps writing while Kokoro speaks, so both share the CPU just as they
will in the real buddy.

Chunking strategies:
  sentence  speak each full sentence (the simple approach)
  clause    speak the first few words as soon as there is a comma or similar
            break, then continue sentence by sentence
"""

import json
import queue
import re
import sys
import threading
import time
from datetime import datetime

import numpy as np
import ollama as _ollama
import soundfile as sf

# Ollama is local: ignore the Windows system proxy (the VPN), or calls fail with error 502.
ollama = _ollama.Client(trust_env=False)

from common import CLIPS_DIR, KOKORO_DIR, ROOT

VAD_WAIT_S = 0.5  # Silence the buddy waits for before deciding you've finished.
MODEL = "qwen3.5:4b"
VOICE = "af_heart"
SYSTEM = (
    "You are Buddy, a friendly little desk robot. Reply in one to three short, "
    "spoken-style sentences. No lists, no markdown, no emoji. "
    f"Today is {datetime.now():%A %d %B %Y}. You cannot look things up yet, so if "
    "you don't know something current, say so briefly."
)
# --style leadin: replies open with a tiny reaction ("Ooh,", "Sure!"), which gives
# the voice a very short first chunk to say while the rest is still being written.
LEADIN_SYSTEM = (
    "You are Buddy, a friendly little desk robot. Always start your reply with a "
    "very short reaction of one to three words followed by a comma or exclamation "
    "mark, for example 'Ooh,' or 'Sure!' or 'Hmm, good question.' Then answer in one "
    "or two short, spoken-style sentences. No lists, no markdown, no emoji. "
    f"Today is {datetime.now():%A %d %B %Y}. You cannot look things up yet, so if "
    "you don't know something current, say so briefly."
)

SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
FORCE_WORDS = int(sys.argv[sys.argv.index("--force-words") + 1]) if "--force-words" in sys.argv else 10  # Cut the first chunk here if no comma or full stop has appeared.
CLAUSE_BREAK = re.compile(r"[,;:.!?—](?=\s|$)")


def clean(text: str) -> str:
    text = re.sub(r"[*_#`~]|[\U0001F300-\U0001FAFF☀-➿]", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Chunker:
    """Turns a stream of model text into chunks worth speaking."""

    def __init__(self, strategy: str):
        self.strategy = strategy
        self.buffer = ""
        self.emitted = 0

    def feed(self, piece: str) -> list[str]:
        self.buffer += piece
        out = []
        while True:
            chunk = self._take()
            if chunk is None:
                return out
            out.append(chunk)

    def _take(self) -> str | None:
        first = self.emitted == 0
        if self.strategy == "clause" and first:
            # First chunk: any clause break once there are at least 2 words,
            # or force a break after 6 words so we never wait too long.
            for m in CLAUSE_BREAK.finditer(self.buffer):
                if len(self.buffer[: m.end()].split()) >= 2:
                    return self._cut(m.end())
            words = self.buffer.split(" ")
            if len(words) > FORCE_WORDS + 1:  # complete words plus one still being written
                return self._cut(len(" ".join(words[:FORCE_WORDS])))
            return None
        m = SENTENCE_END.search(self.buffer)
        if m:
            return self._cut(m.end())
        return None

    def _cut(self, end: int) -> str:
        chunk, self.buffer = self.buffer[:end], self.buffer[end:]
        self.emitted += 1
        return clean(chunk)

    def flush(self) -> list[str]:
        rest = clean(self.buffer)
        self.buffer = ""
        return [rest] if rest else []


LLM_OPTIONS = {"num_predict": 160, "seed": 7, "temperature": 0.6}
SYSTEM_PROMPT = SYSTEM


def arg(name: str, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def run_one(question_audio, stt, kokoro, strategy: str, play: bool) -> dict:
    t_end_of_speech = time.perf_counter()  # (the 0.5 s silence wait is added afterwards)

    question = stt.recognize(question_audio, sample_rate=16000)
    t_stt = time.perf_counter()

    chunks_q: queue.Queue = queue.Queue()
    audio_ready: list[tuple[float, np.ndarray, int, str]] = []

    def tts_worker():
        while True:
            chunk = chunks_q.get()
            if chunk is None:
                return
            samples, rate = kokoro.create(chunk, voice=VOICE)
            audio_ready.append((time.perf_counter(), samples, rate, chunk))

    worker = threading.Thread(target=tts_worker)
    worker.start()

    chunker = Chunker(strategy)
    t_first_chunk = None
    reply = ""
    for part in ollama.chat(model=MODEL, think=False, stream=True, keep_alive="15m",
                            options=LLM_OPTIONS,
                            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                                      {"role": "user", "content": question}]):
        piece = part.message.content or ""
        reply += piece
        for chunk in chunker.feed(piece):
            if t_first_chunk is None:
                t_first_chunk = time.perf_counter()
            chunks_q.put(chunk)
    for chunk in chunker.flush():
        if t_first_chunk is None:
            t_first_chunk = time.perf_counter()
        chunks_q.put(chunk)
    chunks_q.put(None)
    worker.join()

    # Play-back timeline: each chunk starts when it is ready and the previous one has finished.
    gaps = 0.0
    play_end = None
    pause = 0.12
    starts = []
    for ready, samples, rate, _ in audio_ready:
        start = ready if play_end is None else max(ready, play_end + pause)
        if play_end is not None and ready > play_end + pause:
            gaps += ready - (play_end + pause)
        play_end = start + len(samples) / rate
        starts.append(start)

    first_audio = audio_ready[0][0] if audio_ready else time.perf_counter()
    result = {
        "question": question,
        "stt_s": round(t_stt - t_end_of_speech, 2),
        "first_chunk_s": round((t_first_chunk or t_stt) - t_stt, 2),
        "first_tts_s": round(first_audio - (t_first_chunk or t_stt), 2),
        "first_sound_s": round(VAD_WAIT_S + first_audio - t_end_of_speech, 2),
        "gaps_s": round(gaps, 2),
        "chunks": [c for _, _, _, c in audio_ready],
        "reply": clean(reply),
    }
    if play:
        import sounddevice as sd
        for _, samples, rate, _ in audio_ready:
            sd.play(samples, rate)
            sd.wait()
            time.sleep(pause)
    # Each chunk with the moment it would start playing, measured from the end of your question
    # (including the silence wait), so a saved file sounds exactly like the real wait and any stutter.
    result["_audio"] = [(VAD_WAIT_S + st - t_end_of_speech, a, r) for st, (_, a, r, _) in zip(starts, audio_ready)]
    return result


def main() -> None:
    global MODEL, SYSTEM_PROMPT
    import onnx_asr
    import onnxruntime as rt
    from kokoro_onnx import Kokoro

    MODEL = arg("--model", MODEL)
    style = arg("--style", "plain")
    if style == "leadin":
        SYSTEM_PROMPT = LEADIN_SYSTEM
    llm_threads, tts_threads = arg("--llm-threads"), arg("--tts-threads")
    if llm_threads:
        LLM_OPTIONS["num_thread"] = int(llm_threads)

    play = "--play" in sys.argv
    strategies = ["sentence", "clause"]
    if "--strategy" in sys.argv:
        strategies = [sys.argv[sys.argv.index("--strategy") + 1]]

    clips = sorted(CLIPS_DIR.glob("voice_*.wav"))
    if not clips:
        sys.exit("No voice clips. Run: uv run python bench/make_clips.py --record")

    print(f"Loading Parakeet, Kokoro int8 and {MODEL} (model threads {llm_threads or 'default'}, "
          f"voice threads {tts_threads or 'default'})...", flush=True)
    stt = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization="int8")
    opts = rt.SessionOptions()
    if tts_threads:
        opts.intra_op_num_threads = int(tts_threads)
    session = rt.InferenceSession(str(KOKORO_DIR / "kokoro-v1.0.int8.onnx"), sess_options=opts,
                                  providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(session, str(KOKORO_DIR / "voices-v1.0.bin"))
    if arg("--voice") == "piper":
        # Same interface as Kokoro's create(), backed by Piper.
        from piper_tts import PiperVoice

        piper = PiperVoice.load(str(ROOT / "models" / "piper" / "en_US-lessac-medium.onnx"))

        class PiperAdapter:
            def create(self, text, voice=None):
                parts = list(piper.synthesize(text))
                return np.concatenate([p.audio_float_array for p in parts]), parts[0].sample_rate

        kokoro = PiperAdapter()
    kokoro.create("Warm up.", voice=VOICE)
    ollama.chat(model=MODEL, think=False, keep_alive="15m", options={**LLM_OPTIONS, "num_predict": 1},
                messages=[{"role": "user", "content": "Hi"}])

    out_dir = ROOT / "bench" / "results"
    out_dir.mkdir(exist_ok=True)
    sample_dir = ROOT / "bench" / "samples"
    summary = {}
    for strategy in strategies:
        print(f"\n=== strategy: {strategy} ===", flush=True)
        rows = []
        for clip in clips:
            audio, rate = sf.read(clip, dtype="float32")
            r = run_one(audio, stt, kokoro, strategy, play)
            audio_chunks = r.pop("_audio")
            rows.append(r)
            print(f"{clip.name}: first sound {r['first_sound_s']:.2f} s  "
                  f"(silence {VAD_WAIT_S} + speech-to-text {r['stt_s']} + model {r['first_chunk_s']} "
                  f"+ voice {r['first_tts_s']}), gaps {r['gaps_s']} s", flush=True)
            print(f"   you: {r['question']}\n   buddy: {' | '.join(r['chunks'])}", flush=True)
            # Save the reply as one file, with the same short pause between chunks.
            if audio_chunks:
                # Lay the chunks on a timeline that starts when you stop talking.
                rate = audio_chunks[0][2]
                end = max(int((st + len(a) / rate) * rate) for st, a, _ in audio_chunks)
                joined = np.zeros(end + rate // 2, dtype=np.float32)
                for st, a, _ in audio_chunks:
                    i = int(st * rate)
                    joined[i: i + len(a)] = a
                sf.write(sample_dir / f"as_heard_{arg('--voice', 'kokoro')}_{clip.stem}.wav", joined, rate)
        avg = sum(r["first_sound_s"] for r in rows) / len(rows)
        worst = max(r["first_sound_s"] for r in rows)
        gaps = sum(r["gaps_s"] for r in rows)
        summary[strategy] = {"avg_first_sound_s": round(avg, 2), "worst_first_sound_s": round(worst, 2),
                             "total_gaps_s": round(gaps, 2)}
        print(f"--> {strategy}: average first sound {avg:.2f} s, worst {worst:.2f} s, "
              f"total gaps {gaps:.2f} s", flush=True)
        with open(out_dir / "pipeline.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"when": datetime.now().isoformat(timespec="seconds"),
                                "strategy": strategy, "style": style, "model": MODEL, "llm_threads": llm_threads,
                                "tts_threads": tts_threads, "runs": rows,
                                **summary[strategy]}) + "\n")

    print("\nSummary:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

# Phase 1 benchmarks

> **Renamed on 6 Dec 2026:** this project was called *Desktop Buddy* until now and is called *Jarvis* from here on. This document is a dated record, so entries written before the rename still say "Buddy" (including the "Hey Buddy" wake word). File and folder paths have been updated to the new names.

Measured 4–5 December 2026 on the laptop (Intel i5-1035G1, 4 cores, 11.8 GB RAM, no NVIDIA GPU), everything on the CPU. The scripts are in [`bench/`](../bench) and the raw results in `bench/results/*.jsonl`. Re-run any of them with `uv run python bench/<script>.py`.

## Result in one line

**Measured on the real pipeline, from the end of your question to the buddy's first sound:**
- **Piper: 2.3 s**, and the speech flows smoothly.
- **Kokoro: 4.4 s**, and the speech stutters for about 2.5 s in total per reply.

The earlier estimates (3.8 s for Piper and 5.0 s for Kokoro) simply added up each part measured on its own. They were wrong in both directions, for the reasons below.

## The real pipeline (5 Dec 2026)

`bench/bench_pipeline.py` runs the actual chain on Kaylum's five recorded questions: Parakeet → Qwen3.5 4B (streaming) → voice. The model keeps writing while the voice speaks, exactly as it will in the buddy. The times include the 0.5 s of silence the buddy waits for to know you've finished.

| Setup | First sound (average / worst) | Stutter per reply (average) |
|---|---|---|
| **Piper**, first chunk at the first comma (or 6 words) | **2.3 s / 2.4 s** | **0.15 s** |
| Kokoro int8, first chunk at the first comma (or 6 words) | 4.4 s / 4.9 s | 2.5 s |
| Kokoro int8, first chunk at the first comma (or 10 words) | 5.7 s / 6.2 s | 1.4 s |
| Kokoro int8, whole first sentence | 9.7 s / 11.0 s | 0.7 s |

`bench/samples/as_heard_kokoro_voice_*.wav` and `as_heard_piper_voice_*.wav` are the replies laid out in real time from the moment you stop talking, so you can hear both the wait and the stutter.

**Why Kokoro is slower in the real pipeline than on its own:** the language model and Kokoro both want all four CPU cores at the same moment. Each one slows the other:
- Kokoro took 2.1–2.7 s to say a 6-word first chunk in the pipeline, against about 1.0 s on its own.
- A three-sentence reply needs roughly as much CPU time to write and voice as it takes to say out loud, so the voice keeps catching up with the text, which is the stutter.

Piper needs so little CPU that the model runs at full speed and the voice never falls behind. Piper also came out faster than its estimate, because the first chunk is now a short phrase rather than a whole sentence.

**Things tried that did not help Kokoro** (raw numbers in `bench/results/pipeline.jsonl`):

| Attempt | Result |
|---|---|
| Splitting the cores between the model and the voice (2+2, 3+1) | Worse: 8.2–8.6 s |
| Intel OpenVINO (CPU and built-in GPU) | No faster than the normal version; slower with the int8 model |
| DirectML (built-in GPU) | Crashes on Kokoro's model |
| Thread counts for Kokoro alone (2, 4, 8) | Makes almost no difference |
| Prompting the model to open with a short reaction ("Ooh!", "Sure!") | Slower: 6.8 s. The model took about 4 s to produce even that first word with the longer prompt |
| Lowering Ollama's process priority | Not a valid test. The model runs in a separate `llama-server` process that kept normal priority, and the run also overlapped with a leftover model in memory |

**One lesson for the buddy itself:** a second model left loaded in Ollama (the 2B one, from an earlier test) used 2 GB of memory. It left only 1.5 GB free, which slowed everything down. The buddy should only ever load one model, and should unload any other.

**Not yet tried with Kokoro:**
- Shorter replies (one or two sentences).
- Playing an instant pre-recorded "Hmm" while the model thinks. This hides the wait but does not shorten it, and does not fix the stutter.
- Kokoro's `speed` setting above 1.0.

## Speech to text

Five clips of 2–4 seconds each. The clips were made with Kokoro's synthetic voices, so they are clean and flatter every engine. Your own voice through the laptop microphone is the real test: `uv run python bench/make_clips.py --record` records them, then re-run `bench_stt.py`.

| Engine | Time per clip | Word errors | First-load time* |
|---|---|---|---|
| **Parakeet TDT 0.6B v3 (int8)** | **0.23 s** | 2% | 104 s |
| Whisper base.en (faster-whisper int8) | 0.69 s | 2% | 46 s |
| Moonshine (English, streaming) | 1.55 s | 2% | 187 s |
| Whisper small.en (faster-whisper int8) | 2.09 s | 2% | 85 s |
| Whisper large-v3 | not run | – | – |

\* First-load time includes downloading the model. Later loads take a few seconds.

- The 2% error was the same in every case and isn't a real mistake: every engine wrote "10 minutes" where the script said "ten minutes".

### Your own voice (5 Dec 2026)

Kaylum read the same five sentences into the laptop's built-in microphone (`make_clips.py --record`). The clips are 3.3–5.2 s long and fairly quiet, peaking at 12–27% of full volume.

| Engine | Time per clip | Real mistakes |
|---|---|---|
| **Parakeet TDT 0.6B v3 (int8)** | **0.23–0.37 s** | **None. All 5 word-perfect, and it even wrote "ten" as spoken** |
| Whisper base.en | 0.64–0.69 s | 1: "play some relaxing music" heard as "place some relaxing music" |
| Moonshine | 0.93–1.68 s | None (only the "10"/"ten" difference and missing punctuation) |
| Whisper small.en | 2.1 s | None (only "10"/"ten") |

**This confirms Parakeet as the speech-to-text engine:** it is the fastest and the most accurate on your real voice. Five sentences is a small test, though. Noisier rooms, longer questions and names will be tested as the buddy gets used.
- **Parakeet is 3× faster than the fastest Whisper with the same accuracy, so it is the pick.** Whisper base.en is a good fallback.
- Whisper large-v3 was skipped. small.en already takes 2 s per clip, and large-v3 is about 6× bigger, so it is far too slow on this CPU.
- Moonshine is built to transcribe *while* you are still talking, which this file-based test does not show. In a live setup most of its work would already be done when you stop speaking. It is worth a second look if Parakeet struggles with your real voice.

## Language model (Ollama, thinking turned off)

Three prompts, with a short "friendly desk robot" personality prompt.

| Model | First word | First full sentence | Speed | Download size |
|---|---|---|---|---|
| Qwen3.5 2B | 1.28 s | 2.46 s | 11.1 tokens/s | 2.7 GB |
| **Qwen3.5 4B** | 1.53 s | 2.84 s | 8.1 tokens/s | 3.3 GB |

**Quality, judged by reading the replies:**
- **2B** invented context ("while you wait for dinner to arrive") and added odd follow-up questions, including stray questions on new lines.
- **4B** stayed on topic and gave a correct, simple explanation of why the sky is blue.
- **Both got octopus facts wrong**, so neither can be trusted for facts from memory. That makes the Phase 3 web search tool important.

**Pick: 4B.** It is only about 0.4 s slower to the first sentence and gives clearly better replies.

## Text to speech

Three sentences of 7, 13 and 25 words. "Real-time factor" is the time to produce the audio divided by the length of the audio; under 1.0 means faster than speaking it.

| Voice | First (short) sentence | Real-time factor | Model size |
|---|---|---|---|
| Kokoro v1.0 (full) | 2.03 s | 0.54–0.91 | 326 MB |
| Kokoro v1.0 int8 | 1.45 s | 0.63–0.65 | 92 MB |
| **Piper** (en_US lessac medium) | **0.16 s** | **0.06** | 63 MB |

- Kokoro is faster than real time, so once it starts talking it never stalls. Its delay before the first word is what costs time.
- Piper is about 10× faster but sounds more robotic.
- **Listen and choose:** the same sentence in each voice is saved in `bench/samples/`.

## Setup notes from this phase

- **Ollama 0.40.21** is installed. Your VPN works as a local proxy at a local port. The copy of Ollama that starts on its own at login does not use that proxy, so `ollama pull` fails with a "TLS handshake timeout". I restarted Ollama's server with the proxy set, which fixed downloads for now. Running models never needs the internet, only downloading new ones does. If a download fails again, quit Ollama from the system tray and run `ollama serve` from a terminal that has the proxy set.
- `winget` could not download Ollama at all: it stalled at 0 bytes, probably because Windows' download service bypasses the proxy. I downloaded the installer with curl instead and checked its digital signature (signed by Ollama Inc.) before running it.
- The Python environment is `uv` with Python 3.11 (`pyproject.toml`, `.venv`). The benchmark-only packages (onnx-asr, moonshine-voice, piper-tts) are in a separate `bench` dependency group. That group is now installed by default (`[tool.uv] default-groups`), because `uv run` was removing those packages. Parakeet (onnx-asr) will move into the main dependencies when Phase 2 uses it.
- **Not done yet:** trying Hugging Face's `speech-to-speech` as a ready-made voice loop (Phase 1a). The benchmarks above gave the numbers needed to choose components, so that try can happen at the start of Phase 2.

## Pauses in longer replies (5 Dec 2026)

Kaylum noticed Buddy finishing a sentence and then going quiet for a few seconds before carrying on. `bench/bench_gaps.py` measures this with Buddy's real brain and voice, on four prompts that get longer replies: a story, study tips, cheering up, and rainbows (which uses a lookup). Audio playback is simulated silently, so the timing is the same without the sound. Pauses are the silence between spoken pieces of the answer, added up over the four replies.

**Cause:** the first spoken piece is short (a few words, about 1 second of audio). The next piece was a whole sentence, which the model has to finish writing and Kokoro has to turn into audio, about 3–5 s on this CPU. The biggest pause was nearly always right after the first piece.

| Setup | Pauses per run | Average across runs | First sound |
|---|---|---|---|
| Before: first piece up to 6 words, then whole sentences | 13.9 / 16.0 / 11.0 s | 13.6 s | about 5.7 s |
| Also cut at commas | 10.4 s | – | 6.8 s |
| Voice given higher CPU priority | 13.5 s | – | 5.4 s |
| Commas + priority | 8.6 / 10.5 s | 9.6 s | 5.7 s |
| Growing pieces (6, 12, 24 words) | 7.3 / 16.7 s | 12.0 s | 5.7 s |
| Growing + priority | 11.8 s | – | 5.9 s |
| **Growing pieces, first piece up to 8 words (now the default)** | **4.5 / 8.8 s** | **6.6 s** | **about 7.0 s** |

- Results vary by up to 2× between identical runs (heat and background load on the laptop), so only the averages are meaningful.
- **The default is now growing pieces with an 8-word first piece.** It halves the pauses in exchange for starting about 1.2 s later.
- Giving the voice higher CPU priority did not help reliably, so it is not used.
- Long replies (the 5-sentence story) still pause for 4–6 s in total. This is the CPU limit described above: while the model is still writing, Kokoro can't make speech as fast as it is spoken.

# Jarvis

A small desk robot you talk to. Say "Hey Jarvis" and ask a question, and Jarvis answers out loud while its face reacts. The body is a XIAO ESP32-S3 Sense with a round 1.28" GC9A01 display, a microphone and a camera. The brain is a laptop, with no cloud AI service and no GPU. It runs speech recognition, a language model and a text-to-speech voice on the CPU.

## What it can do

- **Wake word and hands-free talking.** Say "Hey Jarvis" on the laptop, or "Jarvis" on the XIAO. Pausing mid-sentence is fine, and follow-up questions don't need the wake word again. Push-to-talk (Right Ctrl) also works.
- **Speaks English and Mandarin.** Chinese is a setting that is currently off.
- **Looks things up.** Jarvis has seven tools and no other actions: web search, news, reading a page, weather, stock, crypto and currency prices, the time anywhere, and the camera ("what am I holding?"). It has no access to your files or a command line.
- **Has a face.** Four states (listening, thinking, speaking, idle) and seven moods, chosen by emotion tags in the model's replies. You can also ask for an expression: "show me your angry face".
- **Has a personality.** It is written as a cheerful, slightly cheeky desk companion that remembers the conversation.

## How it works

```
XIAO ESP32-S3 Sense  --Wi-Fi-->  laptop bridge  -->  speech-to-text  -->  language model  -->  voice
 mic, camera, display  <--------  (jarvis/bridge.py)      Parakeet          Qwen3.5 4B (Ollama)     Kokoro
```

| Part | Choice |
|---|---|
| Speech-to-text | Parakeet TDT 0.6B (English) and SenseVoice (Chinese), through onnx-asr and sherpa-onnx |
| Language model | Qwen3.5 4B, run by [Ollama](https://ollama.com) |
| Voice | Kokoro (int8), with Piper available as a setting |
| Wake word | sherpa-onnx keyword spotter |
| Body firmware | [XiaoZhi](https://github.com/78/xiaozhi-esp32) 2.6.0 with our own board definition, pointed at the laptop instead of XiaoZhi's cloud |

On a 4-core laptop with no GPU, the first word of a reply takes about 5 seconds, and longer replies can pause. The measurements and the reasons for each choice are in [docs/benchmarks.md](docs/benchmarks.md) and [docs/RESEARCH.md](docs/RESEARCH.md).

## Run it on the laptop

You need [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) with `qwen3.5:4b` pulled, and a microphone and speakers.

```powershell
ollama pull qwen3.5:4b
uv sync
uv run python -m jarvis
```

Download the speech models (about 200 MB; they are too big for git and go in `models/`):

```powershell
uv run python scripts/download_models.py             # English
uv run python scripts/download_models.py --chinese   # also Chinese (then see jarvis/README.md)
```

The Parakeet speech-to-text model downloads itself the first time Jarvis starts.

Put your own name, pronouns and home city in `jarvis/config.local.yaml` (git-ignored):

```yaml
user_name: Alex
user_pronouns: they/them
tools:
  home_city: London
```

Other modes, settings and the full list of what Jarvis can do are in [jarvis/README.md](jarvis/README.md).

## Build the body

The XIAO firmware, wiring and Wi-Fi setup are in [firmware/README.md](firmware/README.md). The bridge in `jarvis/bridge.py` is what the XIAO connects to.

## Repository layout

| Folder | What's in it |
|---|---|
| `jarvis/` | The laptop program: listening, thinking, speaking, tools and the face |
| `firmware/` | The XIAO board definition, build script and first display test |
| `bench/` | Benchmarks and tests for each stage of the pipeline |
| `scripts/` | `download_models.py`, which fetches the models |
| `docs/` | [PLAN.md](docs/PLAN.md) (design and progress log), [RESEARCH.md](docs/RESEARCH.md), [benchmarks.md](docs/benchmarks.md) |

## Licence and credits

[MIT](LICENSE). Built on other people's work: [XiaoZhi](https://github.com/78/xiaozhi-esp32) (MIT, the XIAO firmware), [Kokoro](https://github.com/thewh1teagle/kokoro-onnx), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [onnx-asr](https://github.com/istupakov/onnx-asr) with NVIDIA Parakeet, [Ollama](https://ollama.com) with Qwen3.5, and Silero VAD. Each model keeps its own licence, so check them before using Jarvis commercially. The design notes in [docs/RESEARCH.md](docs/RESEARCH.md) credit the projects that shaped it.

# What existing projects teach us

> **Renamed on 6 Dec 2026:** this project was called *Desktop Buddy* until now and is called *Jarvis* from here on. This document is a dated record, so entries written before the rename still say "Buddy" (including the "Hey Buddy" wake word). File and folder paths have been updated to the new names.

Research done 4 December 2026 by searching GitHub and reading the READMEs (and, for XiaoZhi, the protocol document) of about 20 projects. Star counts and dates are from that day. I read documentation, not source code, and ran none of these projects, so "it supports X" below means "its README says it supports X".

## The projects that matter most

| Project | Stars | What it is | Why it matters to us |
|---|---|---|---|
| [huggingface/speech-to-speech](https://github.com/huggingface/speech-to-speech) | 14k | A complete local voice agent: one `pip install`, one command, and you are talking to it. Voice detection → speech-to-text → Qwen3.5-4B → speech. Every stage can be swapped (faster-whisper, Kokoro, any OpenAI-compatible model server such as Ollama). It supports interrupting the assistant, echo cancellation, and a plug-in module for your own tools (it has web-search examples) | It is very close to the "brain" we were going to write by hand. **Catch:** Windows is not in its test matrix, so it may or may not run on your laptop. Worth a 30-minute try before we write our own |
| [KoljaB/RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) and [RealtimeTTS](https://github.com/KoljaB/RealtimeTTS) | 10k / 4k | Two Python libraries. RealtimeSTT handles the microphone, voice detection, wake words (openWakeWord) and transcription. RealtimeTTS takes the language model's words as they stream out and speaks them (Kokoro and Piper engines), and can be stopped mid-sentence | If speech-to-speech does not run on Windows, these two libraries replace most of the audio code we planned to write. Both say they support Windows |
| [78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) | 34k | The most popular ESP32 voice-buddy firmware. Offline wake word on the chip itself, streams compressed audio (Opus) over WebSocket, faces and emoji on many displays, camera support, battery display, Wi-Fi setup from your phone, and over-the-air updates. It has a step-by-step [breadboard guide for ESP32-S3](https://docs.xiaozhi.me/en/hardware/breadboard-esp32-s3.html). Its [WebSocket protocol is documented](https://github.com/78/xiaozhi-esp32/blob/main/docs/websocket.md) | Phase 6 (microphone and speaker in the body) is the hardest firmware we would write. If our laptop server speaks XiaoZhi's protocol, we can flash XiaoZhi onto an ESP32-S3 instead of writing that firmware ourselves |
| [dnhkng/GLaDOS](https://github.com/dnhkng/GLaDOS) | 5.8k | A polished local voice assistant with personality, animated face, memory, camera, web search and tools. Built for an NVIDIA GPU, but it has an Ollama + Parakeet + Kokoro profile | Too heavy to run on your laptop, but the best source of design ideas (listed below) |
| [moonshine-ai/moonshine](https://github.com/moonshine-ai/moonshine) | 11.7k | Speech-to-text built for live, on-device use. It claims higher accuracy than Whisper Large V3 on its biggest model, and very small models for weak hardware. MIT licence, runs on Windows | A candidate to beat Whisper on your CPU. Goes into the Phase 1 test |
| [FluxGarage/RoboEyes](https://github.com/FluxGarage/RoboEyes) | 1k | Arduino library for smoothly animated robot eyes: moods (happy, tired, angry), looking in 8 directions, blinking, laughing and confused animations | Saves us drawing the eyes from scratch. It is built on Adafruit GFX, which has a driver for the common round display (GC9A01). It was written for OLED screens, so colour support on a round TFT needs testing |
| [Pepperjack-svg/esp32-ollama](https://github.com/Pepperjack-svg/esp32-ollama) | small | ESP32-S3 + INMP441 microphone + MAX98357A amplifier, talking to faster-whisper and Ollama on a PC | A tested wiring table for exactly the parts on our Phase 6 shopping list |
| [skiokk/jarvis](https://github.com/skiokk/jarvis) | small | A desk robot with animated eyes on a round-ish AMOLED ESP32-S3 board, with a 3D-printed case | Its README lists many practical lessons (below) |

## The most useful single finding

XiaoZhi has a ready-made breadboard setup called **`bread-compact-wifi-s3cam`** (folder `main/boards/bread-compact-wifi-s3cam` in its repo). It uses an **ESP32-S3 camera board with an OV2640 camera**, an **INMP441 microphone**, a **MAX98357A amplifier** and an SPI screen. One of its screen options is **"GC9A01 240×240 Circle"**, the common round display. All the pin assignments are in that folder's `config.h`. Its README warns that the camera uses so many pins that the board's USB pins (19 and 20) get used too.

If your camera board is an ESP32-S3 camera board, your existing parts plus a microphone, amplifier and speaker match this setup almost exactly. The body's firmware would then already be written. If it is the older AI-Thinker ESP32-CAM, XiaoZhi also has breadboard setups for the classic ESP32 (`bread-compact-esp32`, `bread-compact-esp32-lcd`), but those have no camera, and the ESP32-CAM has too few free pins for camera, screen and audio together.

Building XiaoZhi yourself needs Espressif's ESP-IDF version 6 toolchain, not the Arduino IDE. Its README says Linux compiles faster and has fewer driver problems than Windows. I have not checked whether a ready-made firmware file exists for this breadboard setup, or how to point the firmware at our own server instead of xiaozhi.me. Both get checked at the start of Phase 6.

**Update, same day: the board is a Seeed XIAO ESP32-S3 Sense.** XiaoZhi has no ready-made definition for it (its only Seeed board is a XIAO with a ReSpeaker add-on). It does have a driver, `NoAudioCodecSimplexPdm`, for exactly this board's built-in PDM microphone paired with a MAX98357A speaker amplifier, and it supports the GC9A01 round display. [idevloop/AI_Pin-Wearable_Voice_Assistant_XIAO_ESP32S3_Sense](https://github.com/idevloop/AI_Pin-Wearable_Voice_Assistant_XIAO_ESP32S3_Sense) has already written a XiaoZhi board definition for this board (with a small OLED instead of a round display), including the microphone, amplifier and camera pins. That is our starting point.

## Lessons we are taking

### Speech-to-text

1. **Whisper may not be the best choice on a CPU.** Three separate projects (speech-to-speech, RealtimeSTT and GLaDOS) default to **NVIDIA Parakeet TDT 0.6B** instead of Whisper when no GPU is available. RealtimeSTT's authors say plainly that on a CPU, Parakeet beats repeatedly re-running Whisper. Moonshine makes a similar claim. We keep Whisper as the starting point, because you asked for it, but Phase 1 now tests Whisper, Parakeet and Moonshine side by side on your laptop and picks the winner. All three are free.
2. **Whisper invents text when it hears silence.** A common example is "Thank you for watching." The Jarvis project filters these phrases out. We will too.

### Taking turns in a conversation

3. **Use these settings for deciding when you have finished speaking.** Check for speech every 32 milliseconds. Treat about 0.4 to 0.7 seconds of silence as the end of your turn. Cap a question at 10 seconds. Give up if nobody speaks within 5 seconds of the wake word. If the buddy beeps to show it is listening, throw away the first quarter-second of recording so it does not hear its own beep. These numbers come from GLaDOS and Jarvis.
4. **The buddy will hear itself through the speakers.** This is called echo. Without echo cancellation it can interrupt itself, or trigger its own wake word. Jarvis deals with this by not listening while speaking (you tap to interrupt it). speech-to-speech has an echo-cancellation option. Plan: start with "the microphone is off while the buddy speaks", then add interrupting it by voice later.
5. **Turn the model's "thinking" off.** Every project using Qwen3.5 or Gemma 4 for conversation disables it, because it adds seconds of delay before the first word.

### Personality and the face

6. **The model chooses the face's expression.** GLaDOS has the model add short tags such as `[emotion:happy]` to its reply. The code strips the tags out before speaking and sends them to the face. This fits RoboEyes' moods directly.
7. **Give the personality prompt a couple of example exchanges.** One example in GLaDOS's config: the user asks "What do you think of my code?" and the assistant replies "It runs. We should preserve this moment for the historians." Example replies shape the tone more reliably than a description alone.
8. **Always tell the model the current date and time.** GLaDOS puts the live clock into every request. Small models otherwise guess the date wrongly, which breaks "what's on this week" questions.
9. **Tools are an allow-list, never a general command line.** GLaDOS gives its model specific safe actions, not a shell. We do the same.

### Developing it

10. **Make it work by typing before it works by talking.** GLaDOS has a text-input mode and a "just say this sentence" command. Testing the brain by typing is much faster than speaking every test aloud. We add both from Phase 2.
11. **Run the face on the laptop before it runs on the ESP32.** The cute-desktop-robot project runs the same face code on the board, in a desktop window and in a browser. We add a simple face window on the laptop in Phase 2, so the face logic is finished before any wiring.
12. **Keep settings in one config file, with personal overrides layered on top** (GLaDOS does this). For example, model, voice, wake word, city and personality.

### The device

13. **Copy XiaoZhi's protocol even before we use its firmware.** The device opens one WebSocket and says `hello`, including its audio format. Audio travels as binary messages and everything else as small JSON messages (`listen` start/stop/wake-word-detected, `abort`, speech start/stop, emotion). If our Phase 5 face firmware uses the same message names, the Phase 6 switch to XiaoZhi firmware needs no changes on the laptop.
14. **Compress audio between the ESP32 and the laptop.** XiaoZhi uses Opus, at 16 kHz going up and 24 kHz coming back.
15. **Set up Wi-Fi from your phone, not in the code.** Jarvis and XiaoZhi both start a temporary Wi-Fi network with a setup page when they have no saved network. Use `buddy.local` (mDNS) to find the laptop instead of a fixed IP address.
16. **Do not let the ESP32 host its own Wi-Fi network for the laptop to join.** OpenToys does this, and its README warns that the computer then loses internet, which would break our web lookups.
17. **Use over-the-air firmware updates.** Once the buddy is in a case, you do not want to open it to plug in USB.
18. **A small battery does not last long.** Jarvis gets about an hour with its screen on and treats USB power as normal. We should expect the same.

## Optional extras worth knowing about

- **Claude Desktop "Hardware Buddy" API** ([anthropics/claude-jarvis](https://github.com/anthropics/claude-jarvis), with an ESP-IDF SDK at [espressif/esp-jarvis](https://github.com/espressif/esp-jarvis)). Claude Desktop can talk over Bluetooth to a small device that shows Claude Code and Cowork activity and lets you approve or deny permission prompts with a button. Our buddy's ESP32 could do this as a side job in Phase 7.
- **Gemma 4 E4B can listen to audio directly**, skipping speech-to-text entirely. GLaDOS's default setup uses this. On your CPU it would probably be too slow, but it becomes interesting on a faster machine.
- **Stack-chan** ([stack-chan/stack-chan](https://github.com/stack-chan/stack-chan)) and **Jarvis** publish 3D-printable cases. Jarvis's case is parametric (CadQuery), so it can be resized for our display. These are useful starting points for an enclosure.
- **All-in-one boards** that XiaoZhi already supports, with a round or small screen, microphone, speaker and battery on one board: LILYGO T-Circle-S3, Espressif ESP-VoCat (360×360 round touch screen) and Waveshare ESP32-S3-Touch-AMOLED-1.8 (square). If you prefer no wiring for the body, one of these replaces the whole Phase 6 shopping list. The breadboard route is cheaper and uses parts you already have.

## Looked at and set aside

- **OpenToys / ElatoAI** ([akdeb/OpenToys](https://github.com/akdeb/OpenToys)): local voice toys, but Apple Silicon Macs only.
- **Open Interpreter 01** ([openinterpreter/01](https://github.com/openinterpreter/01)): ESP32 plus laptop server, but no updates since November 2024.
- **Willow** ([HeyWillow/willow](https://github.com/HeyWillow/willow)): ESP32-S3 voice assistant aimed at smart-home control. XiaoZhi is more active and better suited to a buddy.
- **xiaozhi-esp32-server** ([xinnan-tech/xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server)): XiaoZhi's own self-hosted server. Its local speech options are aimed at Chinese and its documentation is mostly Chinese. Writing our own server that speaks the same protocol is simpler for an English buddy with web lookups.
- **EchoKit** ([second-state/echokit_server](https://github.com/second-state/echokit_server)): a similar ESP32 + server design to XiaoZhi, with a much smaller community.
- **Pipecat** ([pipecat-ai/pipecat](https://github.com/pipecat-ai/pipecat)): a strong voice-agent framework, but aimed at phone and web calls. speech-to-speech or the Realtime libraries fit a single desk buddy better.

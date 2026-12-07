# Desktop Buddy: Architecture and Build Plan

> **Renamed on 6 Dec 2026:** this project was called *Desktop Buddy* until now and is called *Jarvis* from here on. This document is a dated record, so entries written before the rename still say "Buddy" (including the "Hey Buddy" wake word). File and folder paths have been updated to the new names.

Written 4 December 2026. This is the starting design. Update it as the benchmarks in Phase 1 come in.

## Progress

- **4 Dec 2026: display test passed.** [firmware/display_test](../firmware/display_test) shows the colour check and the animated eyes correctly on the XIAO ESP32S3 + 1.28" GC9A01 display, wired as in the pin plan below. The working display settings are: colour inversion on, normal red-green-blue order, 40 MHz SPI.
- **5 Dec 2026: Phase 0 done, Phase 1 benchmarks done.** Ollama, Qwen3.5 2B and 4B, and the Python environment are installed. Results are in [benchmarks.md](benchmarks.md). Picks so far: **Parakeet** for speech-to-text (3× faster than Whisper at the same accuracy) and **Qwen3.5 4B** for the language model. For the voice it's **Kokoro or Piper**. Measured on the real pipeline, Piper gives the first sound in 2.3 s and runs smoothly. Kokoro takes 4.4 s and stutters, because it competes with the model for the CPU (see benchmarks.md).
- **5 Dec 2026: voice decision. Kokoro (int8, voice `af_heart`), stutter accepted.** Kaylum chose Kokoro's more natural sound over Piper's speed, knowing it means about 4.4 s to the first sound and about 2.5 s of stutter per reply on this laptop. The voice engine will be a setting, so Piper or a faster computer stays an easy switch. Phase 2 starts the first chunk at the first comma (or 6 words), and also tries the cheap untested tweaks: shorter replies and Kokoro's speed setting.
- **5 Dec 2026: Phase 2 built** ([jarvis/](../jarvis), how to run it in [jarvis/README.md](../jarvis/README.md)). It has push-to-talk on Right Ctrl, plus typing, `say` and recording-input modes. The face window shows 4 states and 7 moods driven by emotion tags. Talking over Buddy interrupts it, and replies run on the first-comma chunking.
  - **Verified:** a 5-turn typed conversation with memory (it recalled the cat's name and favourite colour). Three recorded questions answered out loud, with the face window open. The Right Ctrl key opens and closes the microphone.
  - **Measured:** first sound about 5 s after letting go of the key. Stutter averaged 0.26 s per reply now that replies are 1–2 sentences, down from 2.5 s with 3-sentence replies. Kokoro speed 1.15 showed no clear gain, so it stays at 1.0.
  - **Found:** Qwen3.5 only reuses its earlier work when the prompt carries straight on. So Buddy says hello at start-up, which makes the first question take about 2 s to the first word instead of about 7. Memory is also trimmed in one big step rather than one message at a time.
  - **Fixed:** in Kaylum's own terminal, the VPN's system proxy caught calls to the local Ollama server and they failed with error 502. All Ollama connections now ignore proxy settings.
  - **Done:** Kaylum talked to Buddy live and it works, so Phase 2 is complete.
- **5 Dec 2026: Phase 3 built: lookups.** The tools are web search, news from the past week, reading a page and weather (Open-Meteo), in [jarvis/tools.py](../jarvis/tools.py). They are the only actions the model can take. Buddy says "Let me check." while a tool runs, and `--debug` shows what each lookup returned.
  - **Verified (by typing and by recorded voice):**
    - London weather for tomorrow: correct, matching Open-Meteo.
    - This week's Premier League news: the answer matched the search results (Chelsea v Liverpool on 5 Dec).
    - Octopus hearts: right after a search. The same question was wrong from memory.
    - Tallest building: the Burj Khalifa, 828 m, and a follow-up answered from the result, crediting Wikipedia.
    - No city given: Buddy asks which city.
    - Chit-chat and jokes: no lookup.
  - **Measured:** "Let me check." about 7 s after a lookup question, and the answer at about 12 s (weather) to 17–19 s (web search). Questions without a lookup: first word at about 2.5 s. Start-up is now 20–35 s, because the tool descriptions add about 640 tokens to the first read.
  - **Found:**
    - DuckDuckGo itself refuses this connection. The `ddgs` library falls back to Google, Bing or Yahoo, and the code tries them in turn, because single sources sometimes return nothing.
    - Search results were trimmed to 3 short results with page numbers instead of web addresses, which halves the model's reading time.
    - The 4B model only looked facts up once told firmly that its memory is often wrong.
  - **Not yet done:**
    - Kaylum's live test.
    - Setting `home_city` in `jarvis/config.local.yaml`.
    - Buddy doesn't always name its source, even though it's told to.
- **5 Dec 2026: fixes after Kaylum's live test of Phase 3.**
  - **Pauses mid-reply:** about halved. Speech now comes in growing pieces (about 8, 16, 32 words), so the next piece is usually ready in time; Buddy starts about 1.2 s later. Long replies can still pause. Details in benchmarks.md.
  - **Self-description:** Buddy said its memory was fuzzy so it double-checks facts, which sounded unreliable. Its instructions now present lookups as giving fresh, accurate answers, forbid talking about a fuzzy memory, and say it remembers everything since it was switched on. Tested: it now describes itself as able to chat, search the web and check the weather.
  - **Searches:** faster, at 1–6 s instead of 6–10 s and sometimes 30 s. Google is tried first for web search and Yahoo for news, with a 12-second limit.
  - **Still seen:** Buddy sometimes answers a fact from memory without looking it up (a fun fact about octopuses, once). It is told to always look facts up, but the 4B model doesn't follow this every time.
- **5 Dec 2026: fixes from Kaylum's second live test.**
  - **Expressions:**
    - *Problem:* asked to show its angry face, Buddy said it didn't have one, then promised and failed.
    - *Fix:* its instructions now list the 7 expressions and say to always act one out when asked, with two example answers. Buddy also spots requests like "show your angry face" itself (`requested_mood` in llm.py) and sets the face directly. The terminal shows the face used for each reply.
    - *Tested:* angry, angry, sad and surprised requests all showed the right face, with matching words.
  - **Made-up prices:** Buddy had said the Nasdaq-100 was "around 18,450" when no result contained a number. The real figure was about 26,988.
    - Buddy is now told to only state figures that appear in its tool results.
    - A new `get_price` tool uses Yahoo Finance (stocks, indexes, gold, crypto, currencies). Tested: the Nasdaq and gold prices were correct.
    - Yahoo only answers some of the time through the VPN and is blocked without it, so when it doesn't answer, Buddy says it couldn't get the price.
  - **Stage directions:** text like *eyes droop* in asterisks is no longer read aloud.
  - **Noticed, not fixed:** asked to repeat an answer in Chinese for a friend, Buddy answered in English. The voice is English-only, and Parakeet heard a Chinese question as garbled Polish-looking words. Chinese would need a Chinese speech-to-text model and Kokoro's Chinese voices.
- **5 Dec 2026: Chinese added** (details in jarvis/README.md, "Chinese").
  - **Hearing:** SenseVoice (sherpa-onnx, int8) runs alongside Parakeet; if it hears Chinese characters, its text is used. SenseVoice's own language detection was useless here: it called every clip Cantonese, English ones included.
  - **Voice:** Kokoro v1.1-zh (fp16) with Misaki for Chinese pronunciation, and English words inside Chinese text pronounced the English way. The int8 Chinese model is about 10× slower on this CPU, so it isn't used.
  - **Chunking:** now counts Chinese characters (2 ≈ 1 word) and cuts at Chinese punctuation.
  - **Prompt:** reply in the user's language, or the one asked for. A note is added to lookup results for Chinese questions, because English results had pulled the answer into English.
  - **Weather:** Chinese place names work (searched in Chinese), the most-populated match is chosen, the region is named, and day words such as 明天, "Sunday 06 December" and "6th December" are understood.
  - **Tested:**
    - SenseVoice understood Kokoro's Chinese speech almost word for word (4 sentences).
    - A spoken Chinese weather question was answered in Chinese with the Chinese voice.
    - "Say it in Chinese for my friend" gave a Chinese reply.
    - English questions still go through Parakeet.
    - The start-up greeting stays in English.
  - **Not tested:** Kaylum's own spoken Chinese. Only Kokoro's synthetic Chinese has been tried.
  - **Mistake:** one test sent Kaylum's home city (guessed from an order screenshot) to the weather service. Tests now use other cities.
- **5 Dec 2026: Phase 4 built: hands-free** ([jarvis/wake.py](../jarvis/wake.py), [jarvis/listen.py](../jarvis/listen.py)).
  - **Wake word:** sherpa-onnx keyword spotting with its bilingual English + Chinese model, using the phrases "Hey Buddy" and "你好巴迪". No training was needed: phrases are turned into sound units from the model's dictionary or pinyin, plus 4 alternative pronunciations of "Hey Buddy".
  - **End of question:** the Silero voice detector, via sherpa-onnx. After a reply there is a 4-second follow-up window, and push-to-talk still works.
  - **Tested** (`bench/bench_wake.py`, `bench/test_listener.py`):
    - 38 of 40 synthetic "Hey Buddy" clips and 4 of 4 Chinese clips were heard.
    - No false wake-ups from sound-alikes.
    - 0 false wake-ups in a 64-minute real presentation recording, against a goal of fewer than 1 an hour.
    - The listener passed its timeline test: wake word, question, follow-up without the wake word, then timing out back to waiting.
  - **Not tested:** live speech through the microphone. In the attempt, the laptop microphone recorded exact silence (rms 0.000) with Windows permissions allowed, probably because the mic was muted. Playing the phrase through the speakers produced only steady noise on the mic. Kaylum's live test is the "done" check for this phase. The `speech-to-speech` shortcut was not tried: our own pipeline already works with the chosen parts, and that project doesn't support Windows. Still to do from Phase 1: try the `speech-to-speech` shortcut.
- **5 Dec 2026: Kaylum's live hands-free test worked.** One problem found: asked to introduce itself to Kaylum's friend, Buddy said "your friendly desk robot", as if it belonged to the friend. Fixed in [jarvis/llm.py](../jarvis/llm.py) with a "Who you belong to" section in the personality and an example introduction to a friend. With the real model, all 7 test introductions (to friends, a sister, in Chinese, and as the first question) said "Kaylum's desk robot". The 4B model tends to repeat the example introduction nearly word for word.
- **5 Dec 2026: More personality, less repetition** ([jarvis/llm.py](../jarvis/llm.py), test: `bench/bench_personality.py`).
  - **Research:**
    - Qwen recommends presence_penalty 1.5 for this model, and Ollama's model file already sets it. A test with a fixed seed showed Ollama honours the penalties, but values above 2 garble the words. So sampling settings weren't the fix.
    - Character-card practice (SillyTavern, Open-LLM-VTuber, GLaDOS) and Anki's Vector design guided the rewrite: define the character first, then who it's a companion to, then small moods and habits. Small models copy example dialogue; the advice is to say the examples are for tone only.
  - **Changes:**
    - Buddy is now a companion with a character. It is cheeky, curious and has favourites; it remembers the day; it plays games when you're bored.
    - The examples are rewritten to be unlike everyday questions, and are marked as practice.
    - Questions resembling an earlier one get a reminder to use new words.
    - Chinese questions get a reply-in-Chinese note.
    - The timestamp says the part of the day.
    - A `user_pronouns` setting was added, and `home_city` already existed; both go in your own `config.local.yaml`.
  - **Results, 24-question conversation:**

    | Measure | Old prompt | New prompt (last 2 runs) |
    |---|---|---|
    | Answers copying an example | 1 | 0, then 1 (5 words: "I've never tasted anything") |
    | Pairs of answers sharing 6+ words in a row | 2 | 0, then 1 (8 words of "rest your eyes" advice) |
    | Wrong pronouns | 2 ("her") | 0 and 0 |
    | Invented likes | 1 ("Kaylum loves pizza") | 0 and 0 |
    | Introductions saying "Kaylum's" | 3 of 3 | 3 of 3 both times |

    - The biggest repeat ("What can you do?" and then "Tell my friend what you can do" sharing 18–27 words) is gone.
    - Chinese questions answered in Chinese went from 4 of 8 to 8 of 8 after the note was added.
    - First word after about 5 s, the same as before.
  - **Still imperfect:**
    - Replies are often two full sentences, sometimes three, so they take longer to say.
    - Buddy sometimes assumes things ("How was your trip?").
    - In games it can make up "facts". A polar-bear riddle claimed polar bears leave no footprints, because the lookup rule doesn't cover games.
    - The fresh-words reminder only covers similar questions. Advice can still repeat across different ones: "rest your eyes" came up after both "I'm tired" and "Thanks". Repeated tests while Kaylum ran Buddy live made both slow (70–90 s per reply): only one program can use the model at a time.
  - **Found, not fixed:** saying "Hey Buddy" during the follow-up window got transcribed as mixed nonsense ("嘿EY BY") and answered as a question.
- **5 Dec 2026: Wake word in the follow-up window, and lost first words: fixed** ([jarvis/listen.py](../jarvis/listen.py), [jarvis/wake.py](../jarvis/wake.py), [jarvis/stt.py](../jarvis/stt.py)).
  - **Follow-up window:** the wake word is now listened for while recording, so "Hey Buddy" inside the follow-up window restarts the recording instead of becoming part of the question.
  - **Transcript routing:** SenseVoice's transcript is used only when it is mostly Chinese, so "嘿EY BY" now goes to Parakeet, which hears "Hey buddy".
  - **Trimming:** a leftover "Hey Buddy" or "Buddy," at the start of a transcript is removed. A recording of only the wake word means "keep listening".
  - **Bigger bug found while testing:** the wake word is spotted 0.26–0.48 s after it ends, and that audio was thrown away. So "Hey Buddy, what's the weather…" lost "what's", and a short "Hey Buddy, what time is it?" was lost entirely. Buddy now keeps the last 0.6 s and starts the recording with it. Audio during the chime is kept too.
  - **Tests:** `bench/test_listener.py` (now with real transcription) passes. All four questions arrive complete and all three time-outs happen. Kaylum's own run-on recording comes through complete. The garbled phrases didn't crash Buddy; the sudden exits in the live session were most likely the window being closed during the 70–90 s waits.
  - **Not tested:** live through the microphone with the chime playing out loud. The test mutes the chime, and the chime's echo now goes into the recording.
- **5 Dec 2026: Pausing mid-sentence no longer ends the question** ([jarvis/turn.py](../jarvis/turn.py), [jarvis/listen.py](../jarvis/listen.py), test: `bench/bench_pauses.py`).
  - **The problem:** Kaylum's live test showed "Uh, my friend Sam over here." cut off at a breath, because about 0.75 s of silence always ended the question.
  - **The fix:** at each pause the words so far are transcribed (Parakeet/SenseVoice, about 0.3 s, reused for the answer) and judged:
    - a question ends after 0.5 s;
    - anything else after 1.0 s;
    - a sentence left hanging (on "to", "and", "um", 的, 因为…) after up to 2.0 s.
  - **Result** (7 questions × 4 pause lengths): whole sentences went from 13 of 28 to 23 of 28. The typical silence after the last word went from 0.88 s to 1.10 s.
  - **Smart Turn v3.2** (Pipecat, BSD licence, 8.7 MB, downloaded with Kaylum's OK):
    - **Input checked:** the numpy feature code matches faster-whisper's implementation exactly, and a check takes 73 ms on this CPU.
    - **Accuracy:** on Kaylum's laptop-mic recordings it was unreliable. It scored "...how long it takes to" 0.97 finished, and two of his complete questions 0.07 and 0.12.
    - **Decision:** using it to confirm questions kept no extra sentences and raised the typical wait to 1.46 s. It's off in config.yaml; the file and code are kept for trying with the XIAO's microphone.
  - **Not tested:** live with Kaylum's real mid-sentence breaths.
- **5 Dec 2026: The follow-up window is now visible and longer.**
  - **The problem:** Kaylum reported having to say "Hey Buddy" after every reply. The log showed follow-ups worked twice, then one was missed.
  - **The cause:** the 4 s window was invisible. The face went idle with the caption "Say hey buddy" while Buddy was still listening, and anything said after 4 s was silently lost. No code fault was found: speech output finishes before the microphone reopens.
  - **The fix:**
    - The window is 8 s.
    - The face shows "listening" with the caption "no need to say Hey Buddy".
    - The terminal says when the window opens and when it closes.
  - **Tests:** `bench/test_listener.py` passes, including a follow-up started 6 s after the reply.
- **5 Dec 2026: Pauses now also judged by punctuation.**
  - **The problem:** Kaylum was cut off live at "All right, so what we're gonna do is". "is" wasn't a hanging word, so a 1.25 s wait applied.
  - **The new signal:** Parakeet leaves off the final punctuation when a sentence sounds unfinished. In the live log, every punctuated transcript was complete; 1 of 4 unpunctuated ones was cut off.
  - **The fix:** a new "unsure" tier. With no full stop, Buddy waits 1.6 s. With no full stop and ending on words like is/so/gonna/with/that, it waits 2.5 s.
  - **Result:** the pause test (now 8 questions, pauses up to 1.5 s) keeps 30 of 40 sentences whole, against 15 of 40 before. Kaylum's case is kept at every pause length, and the typical wait is unchanged at 1.10 s.
- **5 Dec 2026: A few seconds of silence before every answer (Kaylum's choice).**
  - **The change:** Kaylum wants room to start a new sentence even after finishing one. Buddy now answers after about 2 s of silence (config 1.75 + ~0.25 s detector lag), or about 3 s when the words are clearly unfinished. One turn can last up to 30 s.
  - **Result:** the pause test keeps 40 of 40 sentences whole. The typical wait after the last word is 2.18 s.
  - **Bug found along the way:** closing the follow-up window wiped the wake-word spotter, losing a "Hey Buddy" said just then. Without the wipe, 30 of 30 such cases were heard (28 of 30 with it).
  - **Tests:** `bench/test_listener.py` passes.
- **5 Dec 2026: Project saved in git; Chinese switched off.**
  - **Git:** a local repository with no upload. Models, `.venv`, personal settings and Kaylum's voice recordings are left out.
  - **Chinese:** switched off until a Chinese speaker can review it. Settings only; everything is kept.
- **5 Dec 2026: Phase 5 started: Buddy's body on the XIAO** ([firmware/README.md](../firmware/README.md)).
  - **Hardware:** Kaylum has the Sense expansion board (microphone and camera).
  - **Firmware:**
    - XiaoZhi 2.6.0, built with ESP-IDF 6.1 (installed in `~\esp`, about 3 GB; Espressif's China mirror was used for the downloads).
    - Our own board, `firmware/jarvis-xiao-s3-sense`: round GC9A01 display, PDM microphone, camera, BOOT button, LED, and the speaker pins planned for Phase 6.
    - XiaoZhi's build script only offers ESP's built-in wake words, so we build with `idf.py` and `firmware/jarvis.sdkconfig`. The first build has no wake word: press BOOT to talk.
  - **Laptop:** `jarvis/bridge.py` (`python -m jarvis --xiao`) is Buddy's own server in XiaoZhi's protocol, with no XiaoZhi cloud account.
    - It decodes the XIAO's Opus audio into the same listener, pause handling and speech-to-text.
    - It sends the XIAO what was heard, Buddy's mood and its words.
    - Until Phase 6, Buddy's voice plays from the laptop speakers.
  - **Tests:** `bench/fake_xiao.py` (a pretend XIAO) passes end to end. `bench/test_listener.py`'s timings were widened for the 2 s pause; it passes.
  - **To do:** flash the real XIAO, then set up Wi-Fi, then a live conversation, then the "Hey Buddy" wake word on the XIAO (planned: XiaoZhi's custom wake word "hei ba di").
  - **Known risk:** the laptop was on a private 172.x address. If that network keeps devices apart (common on campus or office Wi-Fi), the XIAO can't reach the laptop.
- **5 Dec 2026: First conversation through the XIAO.**
  - **Build problems solved:**
    - Windows Defender scanning slowed the build to a crawl. Kaylum added folder exclusions.
    - The space in "Desktop Bot" broke the link step, so XiaoZhi now lives in `~\esp\xiaozhi-esp32`.
  - **Network:** the campus Wi-Fi blocks device-to-device traffic, as feared. A phone hotspot (2.4 GHz) works for both the laptop and the XIAO. The bridge now hands the XIAO the address it was reached on, so a changing laptop address doesn't break the connection.
  - **Live test:**
    - The round display, the Sense microphone, Wi-Fi setup, BOOT-to-talk and follow-ups all work.
    - Transcription was accurate, and the first sound came 5.4–6.5 s after Kaylum stopped speaking.
    - The XIAO shows XiaoZhi's emoji faces for now.
  - **Still to do in Phase 5:**
    - The "Hey Buddy" wake word on the XIAO.
    - The camera ("what am I holding?").
    - Buddy's own eyes instead of the emoji faces (possibly Phase 7).
- **6 Dec 2026: Wake word on the XIAO ("Jarvis"), and a reliable Wi-Fi link** (details in [firmware/README.md](../firmware/README.md)).
  - **Custom "Hey Buddy" didn't work well enough.** It used Espressif's English speech-command model (MultiNet 7).
    - The model needed Buddy's own flash layout, since it didn't fit XiaoZhi's.
    - It also needed a microphone boost: the mic was 15 dB too quiet, and is now boosted 10x.
    - Even so, it scored about 0.1 confidence on Kaylum's voice and woke about once in six tries.
  - **Kaylum chose Espressif's trained "Jarvis"** instead; it wakes after a try or two.
  - **Wi-Fi drop-outs:** through the phone hotspot, the XIAO lost 25–70% of pings to the laptop, got stuck on "Listening" and failed to connect after the wake word.
    - Keeping its Wi-Fi awake and switching off the camera didn't help.
    - Fix: the XIAO joins the laptop's own Mobile hotspot (2.4 GHz): 60/60 pings at about 5 ms.
    - `firmware/set_wifi.py` writes its Wi-Fi details over USB.
  - **Chinese** is back on (Kaylum's request).
  - **Buddy now does a lookup when it says it will:** a reply saying "I'm checking" without a lookup gets one more round, told to use its tools.
  - **Live test, 6 Dec:** four exchanges with follow-ups and price lookups, no stalls; first sound about 9–10 s after speaking.
  - **Still to do in Phase 5:** the camera ("what am I holding?"), and Buddy's own eyes instead of the emoji faces (possibly Phase 7).
- **6 Dec 2026: Buddy can see: "what am I holding?"** ([jarvis/camera.py](../jarvis/camera.py), `use_camera` in [jarvis/tools.py](../jarvis/tools.py) and [jarvis/llm.py](../jarvis/llm.py)).
  - **Camera on:** `CAMERA_ENABLED 1` and reflashed. Wi-Fi stayed at 60/60 pings. The sensor sits upside down on the Sense board, so the firmware turns the image 180 degrees.
  - **How a photo gets here:** when the XIAO connects, the bridge tells it an upload address (an MCP `initialize` with a vision URL). To look, the bridge sends `self.camera.take_photo`; the XIAO POSTs a JPEG and waits for the HTTP answer, so the laptop answers at once and does the slow thinking afterwards. A photo takes 1–2 s. The XIAO is only connected during a conversation (after "Jarvis"), so Buddy can only look then.
  - **Speed (measured):** the model reads an image at about 50 ms per image token: 5 s at 320 px wide, 8 s at 448, 16 s at the full 640, with good descriptions even when small. A call with a photo can't reuse the model's memory of the conversation, so inside the conversation it re-reads everything (about 21 s) on top of the image.
  - **Design:** the photo is shrunk to 320 px and sent to Qwen on its own with a short personality prompt, and the answer is spoken directly. A look takes about 11–13 s, with "Let me take a look." said straight away. Cost: the first normal question after a look takes about 35 s to its first word, because the conversation has to be re-read. A second vision model wasn't an option (2B not installed, 1 GB of RAM free). Untried fix: `OLLAMA_NUM_PARALLEL=2`.
  - **Found:** the 4B model doesn't reliably choose to use the camera: it once made up "it looks like a pen!" without looking. So, like `requested_mood()`, code spots look requests (`wants_camera`) and takes the photo itself. A broken or missing camera gets an honest "I can't see".
  - **Tests:** `bench/test_camera_link.py` (pretend XIAO, no models), `bench/test_look.py` (real model, saved photo: 22 phrase checks and 6 conversation scenarios, all pass), and `bench/snap_xiao.py` (real photos from the XIAO). Kaylum's live test on 6 Dec worked as expected. Photos from the tests go to `bench/snaps/`, which is ignored by git.
  - **Chinese switched off again** at Kaylum's request (config.yaml: hearing, voice and the "你好巴迪" wake phrase).
  - **Not done:** always-on face tracking and object detection (XIAO firmware only sends photos on request); the photos are dim and slightly green.
- **6 Dec 2026: Renamed to Jarvis, and the renamed firmware tested live.**
  - **Rename:** the package is `jarvis/`, the laptop wake word is "Hey Jarvis" (36 of 36 synthetic clips heard, 0 false wake-ups on 42 sentences), and the board is `jarvis-xiao-s3-sense`.
  - **Firmware:** rebuilt and flashed; the XIAO checked in as `jarvis-xiao-s3-sense/2.6.0`.
  - **Live test through the XIAO:** "Jarvis" woke it; seven exchanges with follow-ups, including a camera look ("Can you see me right now?"). First sound 5–9 s after speaking. Mic levels -6 to -14 dB when speaking normally.
  - **Seen, not yet fixed:**
    - The camera look took about 34 s instead of the 11–13 s measured earlier (the model spent 32 s reading a 242-token prompt with the photo).
    - Start-up took 105 s, against 20–35 s before; the model's first read took 84 s, probably because it was loading from disk after the firmware build.
  - **Not yet tested live:** "Hey Jarvis" through the laptop's own microphone.
- **6 Dec 2026: Jarvis's own eyes on the round display.**
  - `firmware/jarvis-xiao-s3-sense/jarvis_eyes.h` replaces XiaoZhi's emoji faces with the laptop face window's eyes, scaled to 240 px and drawn with plain LVGL objects (about 30 updates a second). Dark theme, so the eyes sit on black; the status text and subtitles stay.
  - States come from XiaoZhi's status (listening, speaking, standby) plus a "thinking" emotion from the bridge; moods arrive as their own names ("curious" is no longer sent as XiaoZhi's "thinking" face).
  - Built (26% of the app slot still free), flashed, booted without errors; Kaylum checked it on the screen and it looks right.
- **7 Dec 2026: the body is now a six-legged walker, not the two-legged one below.** Design: [BODY-v2.md](BODY-v2.md); parts and what each does: [PARTS-v2.md](PARTS-v2.md). It is built in two stages: an open frame first to test the mechanics, then an enclosed version. The 3D models are in [cad/](../cad/README-hexapod.md). The pin assignments below still hold, because the legs run through two servo boards on the same two I2C pins. One difference: the amplifier is powered from the hexapod's 5 V logic regulator rather than straight from the battery.
- **6 Dec 2026: two-legged body design drafted, then dropped on 7 Dec (kept for reference): [BODY.md](BODY.md).**
  - **Shape:** a walking desk robot about 20 cm tall.
  - **Servos (7, through a PCA9685 servo board):** 4 in the legs (Otto's layout, so XiaoZhi's `otto-robot` moves can be reused), 1 per arm, and 1 in the neck.
  - **Where things go:** the XIAO stays in the head; the battery, charger, boost board, servo board, amplifier and speaker go in the torso.
  - **Correction:** the amplifier can't take power from the XIAO's 5V pin, which is dead on battery. It runs from the battery instead (pin table below updated).
  - **Pins:** D2, D4 and D9 are now used: I2C to the servo board, and the battery level. The microSD card has to come out.
  - **Edge sensor added (Kaylum's request):** walking is blind, so a VL53L0X laser distance sensor in the front of the pelvis looks 45° down and stops Jarvis before a desk edge or an obstacle. It shares the servo board's I2C wires (address 0x29), so it needs no new pins. Dark or glossy desks may cause false stops; the walking test checks this.

## The short version

- **The laptop is the brain. The ESP32 is the body.** An ESP32 cannot run Whisper, a language model or a voice model. It can show a face, take photos, and later carry a microphone and speaker. Everything else runs on the laptop, which talks to the ESP32 over Wi-Fi.
- **The buddy works on the laptop before it gets a body.** Phases 1 to 4 use the laptop's own microphone and speakers and need no hardware. Phase 5 puts the face, camera and microphone on your XIAO ESP32-S3 Sense. Phase 6 adds a speaker and the battery. The only purchases are a small amplifier board and a speaker.
- **The software is all free and open source.** Whisper (through faster-whisper) turns speech into text. Ollama runs the language model (Qwen3.5 4B) on your laptop. DuckDuckGo search lets it look things up on the web with no API key. Kokoro speaks the reply.
- **Build on existing projects instead of starting from scratch.** [RESEARCH.md](RESEARCH.md) has the details. Hugging Face's `speech-to-speech` may give us a working voice loop in one command. If it does not run on Windows, the RealtimeSTT and RealtimeTTS libraries handle most of the audio code. The XiaoZhi firmware can run the body's microphone and speaker, and the RoboEyes library can draw the eyes.
- **On this laptop it will be slow.** Your laptop has no NVIDIA graphics card, so everything runs on the processor. Expect roughly 3 to 8 seconds between the end of your question and the start of the reply. Phase 1 measures the real number. The design does not depend on the machine, so moving the "brain" to a PC with an NVIDIA card later cuts the wait to around 1 second without changing any code.

## What I found on your machine

| Item | Finding | What it means |
|---|---|---|
| CPU | Intel Core i5-1035G1 (4 cores) | Everything AI-related runs here |
| RAM | 11.8 GB | Enough for a 2B to 4B model plus Whisper and the voice. Not enough for 7B+ alongside Windows and a browser |
| GPU | Intel UHD (built-in), no NVIDIA | No GPU speed-up for Whisper or the language model |
| Free disk | about 32 GB | Fine. The models need about 5 GB in total |
| Python | 3.14 (system) and 3.11 (via uv) | Use **3.11** for this project. Some AI packages do not ship builds for 3.14 yet |
| Whisper | The `faster-whisper-large-v3` model (2.9 GB) is downloaded in your Hugging Face cache, but I found **no Whisper Python package** in your main Python or conda environments | You will need to install `faster-whisper`. The large-v3 model is probably too slow on this CPU for conversation. Phase 1 checks this |
| Ollama | Not installed | Install it in Phase 0 |
| ffmpeg | Installed | Useful for audio tests |
| Arduino IDE | Installed | Use it for the ESP32 firmware |
| ESP32 | Seeed XIAO ESP32S3 (Sense kit), confirmed from photos | See "Hardware" |

## How it fits together

```
                         LAPTOP (the brain, Python)
 ┌──────────────────────────────────────────────────────────────────────┐
 │                                                                      │
 │  Microphone ──► Wake word ──► Voice detector ──► Whisper (speech→text)│
 │  (laptop mic,   "hey ..."     (knows when you    faster-whisper       │
 │   later ESP32)  openWakeWord   stop talking)                          │
 │                               Silero VAD               │              │
 │                                                        ▼              │
 │                                              Language model (Ollama)  │
 │                                              Qwen3.5 4B               │
 │                                                  │        ▲           │
 │                                     asks for a   ▼        │ results   │
 │                                     tool      Tools: web search,      │
 │                                               read web page, weather, │
 │                                               time, memory            │
 │                                                        │              │
 │                                       reply, sentence by sentence     │
 │                                                        ▼              │
 │  Speakers ◄─────────────────────────────── Kokoro (text→speech)       │
 │  (laptop,                                                             │
 │   later ESP32)        Bridge (WebSocket server) ◄──── state: idle /   │
 │                              │  ▲                listening / thinking │
 └──────────────────────────────┼──┼─────────────────── / speaking ──────┘
                        Wi-Fi   │  │  photo on request
                                ▼  │
                ┌───────────────────────────────┐
                │ XIAO ESP32-S3 Sense (the body)│
                │ round display: animated eyes  │
                │ camera: photo on request      │
                │ mic; later speaker + battery  │
                └───────────────────────────────┘
```

**One conversation turn:**

1. The wake word detector listens continuously, using very little CPU. When it hears the wake word, the buddy's eyes switch to "listening".
2. Audio is recorded until the voice detector hears about 0.7 seconds of silence.
3. Whisper turns the recording into text.
4. The text, the recent conversation and a short personality prompt go to the language model. If the question needs current information, the model asks for a tool (for example `web_search("Proteas score today")`). The Python code runs the tool and gives the results back to the model.
5. The model's reply streams out word by word. As soon as one sentence is complete, Kokoro turns it into audio and it starts playing while the next sentence is still being written. This trick is the main thing that makes a slow laptop feel responsive.
6. The eyes show "thinking" during step 4 and "speaking" during step 5, then return to idle.

## Software components

| Job | Pick | Why this one | Fallback |
|---|---|---|---|
| Voice loop (glue) | **speech-to-speech** ([huggingface/speech-to-speech](https://github.com/huggingface/speech-to-speech)) if it runs on Windows; otherwise **RealtimeSTT** + **RealtimeTTS** ([KoljaB](https://github.com/KoljaB/RealtimeSTT)) | Already handles voice detection, streaming, interrupting and echo, which is the hardest code to get right | Our own code, as originally planned |
| Speech to text | **faster-whisper** ([SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper)), model `small.en` or `base.en`, int8, **tested against Parakeet TDT 0.6B and Moonshine** | Whisper is what you asked for. Three projects found Parakeet faster on a CPU, so Phase 1 races all three and we keep the winner | `large-v3-turbo` if you later have a GPU |
| Language model | **Qwen3.5 4B** through **Ollama** (`ollama pull qwen3.5:4b`, about 3.4 GB) | Supports tool calling (needed for web lookups) and images (for the camera later). A good size for 12 GB RAM. Turn its "thinking" mode off for speed | `qwen3.5:2b` if 4B is too slow; `gemma4:e4b` as a second opinion |
| Model runner | **Ollama** ([ollama.com](https://ollama.com)) | One-click Windows install, runs models on the CPU, has a Python library with tool calling | llama.cpp directly |
| Web access | **ddgs** (DuckDuckGo search, no key), **httpx** + **trafilatura** to read pages, **Open-Meteo** for weather (no key) | Free, no sign-ups or keys | SearXNG if DuckDuckGo starts rate-limiting |
| Text to speech | **Kokoro** through **kokoro-onnx** ([thewh1teagle/kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx)) | Natural-sounding voices, small (82M parameters), Apache-2.0 licence, faster than real time on a CPU | **Piper** ([OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl)): lighter and more robotic. GPL-3.0 licence |
| Wake word | **openWakeWord** ([dscripka/openWakeWord](https://github.com/dscripka/openWakeWord)) | Free, runs on a CPU, ships with ready-made words like "hey jarvis". You can train a custom name later | A push-to-talk key, which is what Phase 2 starts with |
| End of speech | **Silero VAD** | Small and accurate | webrtcvad |
| Audio in/out | **sounddevice** + numpy | Simple, works on Windows | PyAudio |
| Laptop ↔ ESP32 | **websockets** (Python), speaking **XiaoZhi's protocol** (`hello`, `listen`, `abort`, emotion, binary Opus audio) | The XIAO runs XiaoZhi firmware, so the laptop just has to speak its language over one connection | MQTT |
| Body firmware | **XiaoZhi** ([78/xiaozhi-esp32](https://github.com/78/xiaozhi-esp32)) on the XIAO ESP32-S3 Sense, with our own board definition (PDM microphone, GC9A01 round display, camera, later the MAX98357A). Pointed at our laptop server | 34k stars. Already does Wi-Fi setup, wake word on the chip, faces, camera and audio streaming. Has a ready-made driver for this microphone + amplifier pairing | Our own Arduino firmware with **RoboEyes** ([FluxGarage/RoboEyes](https://github.com/FluxGarage/RoboEyes)) for the eyes, using [esp32-ollama](https://github.com/Pepperjack-svg/esp32-ollama) as an audio reference |

The other platforms I looked at, and why I set them aside, are in [RESEARCH.md](RESEARCH.md).

## Hardware

### Your board: Seeed XIAO ESP32-S3 Sense

This is a better board for the job than I had assumed. It already has most of what the body needs:

| Built in | What it means for us |
|---|---|
| ESP32-S3 with 8 MB PSRAM | Enough memory for audio buffers, the camera and a full-screen face |
| Camera (OV2640 or OV3660, on the plug-on "Sense" board) | The buddy's eye. The camera uses its own connector, not the header pins |
| Digital (PDM) microphone on the Sense board (GPIO 41 data, GPIO 42 clock) | The buddy's ears. **No INMP441 needed** |
| Lithium battery charger (battery pads on the underside) | Charges a single 3.7 V cell directly. **No TP4056 or boost converter needed** |
| USB-C | Flash it directly. **No programmer board needed** |
| microSD slot, external antenna, heatsinks (in your order) | Attach the antenna, or Wi-Fi range will be poor. Fit the heatsinks: this board is known to get hot with the camera and Wi-Fi both running |

The only thing missing is a speaker. Body v1 and body v2 now both run on this one board.

### What you have, and where it goes

| Part | Use |
|---|---|
| XIAO ESP32-S3 Sense | The whole body: face, camera, microphone, and later the speaker |
| Round display (1.28", GC9A01, 240×240) | The face |
| Breadboard and wires | Prototyping |
| Lithium-ion battery | Soldered to the XIAO's battery pads. It must be a **single cell (3.7 V) with a protection circuit** |

### Shopping list (needed for Phase 6, nothing needed to start)

> **7 Dec 2026:** the hexapod's parts list in [PARTS-v2.md](PARTS-v2.md) replaces this one. (On 6 Dec the two-legged design's list in [BODY.md](BODY.md) had replaced it.) It includes the amplifier and speaker, and swaps the slide switch for a 2-pole rocker switch, because slide switches can't carry the servos' current.

| Part | Purpose |
|---|---|
| MAX98357A I2S amplifier module | Drives the speaker from 3 header pins |
| Small speaker, 4 Ω or 8 Ω, about 2 to 3 W, 28 to 40 mm | The buddy's mouth |
| Slide switch, and a JST connector for the battery (optional) | Power on/off. A connector lets you unplug the battery without desoldering |

All three are cheap and common. **Optional now:** a USB microphone or headset for Phases 1 to 4. The laptop's built-in microphone picks up fan noise, which hurts accuracy. Try without one first.

### Pin plan (display confirmed: 1.28" GC9A01, 240×240, 7 pins)

The display's pins are VCC, GND, SCL, SDA, DC, CS and RST. It has no backlight pin, so the backlight is always on. The text printed on its back says CS has a pull-down resistor (R8) and that the module can work without CS and RST connected. We connect them anyway, because that is more reliable and we have enough pins.

The XIAO has 11 header pins (D0 to D10). The camera and microphone use internal pins, so all 11 are free.

| Display / amplifier pin | XIAO pin | GPIO | Notes |
|---|---|---|---|
| Display VCC | 3V3 | – | |
| Display GND | GND | – | |
| Display SCL (clock) | D8 | 7 | The XIAO's hardware SPI clock |
| Display SDA (data) | D10 | 9 | The XIAO's hardware SPI data out (MOSI) |
| Display DC | D3 | 4 | |
| Display CS | D1 | 2 | Optional on this module |
| Display RST | D0 | 1 | Optional on this module |
| Amplifier BCLK (Phase 6) | D6 | 43 | |
| Amplifier LRC (Phase 6) | D7 | 44 | |
| Amplifier DIN (Phase 6) | D5 | 6 | |
| Amplifier VIN / GND (Phase 6) | Battery (switched) / GND | – | Not the XIAO's 5V pin: it has no power on battery. See [BODY.md](BODY.md) |
| Servo board I2C SCL / SDA (body) | D2 / D4 | 3 / 5 | PCA9685; see [BODY.md](BODY.md) |
| Battery level (body) | D9 | 8 | Shared with the microSD card, so the card comes out |

D6 and D7 are normally the serial port, but this board logs over USB-C, so they are free. The [AI Pin project](https://github.com/idevloop/AI_Pin-Wearable_Voice_Assistant_XIAO_ESP32S3_Sense) used a different, working pin set for the same microphone and amplifier on this board (amplifier on GPIO 43, 5 and 7), which is a useful cross-check.

**Wiring notes from the photos:**
- Some of the wires soldered to the display have loose, frayed strands close to the next pad (around SDA, DC and CS). Stray strands bridging two pads is a common cause of a blank screen. Trim and re-solder them, or better, solder a 7-pin header onto the display so it plugs into the breadboard.
- The board is a standard **XIAO ESP32S3** (the label does not say "Plus"), with header pins already soldered. The camera, the microphone and the microSD slot are on the separate small **Sense expansion board**, which clips onto the XIAO. Without it there is no microphone.

## Build phases

Each phase has a test that proves it works. A phase is done only when its test passes.

| # | Phase | What gets built | Done when |
|---|---|---|---|
| 0 | **Setup** | Python 3.11 virtual environment (with uv), Ollama installed, model pulled, packages installed, project folders created | `ollama run qwen3.5:4b` answers a question, and a script imports faster-whisper, kokoro-onnx and sounddevice without errors |
| 1 | **Try the shortcut, then benchmark (do this first, it is the biggest risk)** | (a) Install `speech-to-speech` with faster-whisper, Kokoro and Ollama as its backends, and see whether it runs on Windows (allow about 30 minutes). (b) Time each piece on this laptop: Whisper `base.en` / `small.en` / `large-v3` vs Parakeet TDT 0.6B vs Moonshine on the same recorded clips; Qwen3.5 2B and 4B words per second with thinking off; Kokoro speed | We know whether speech-to-speech is our base or we use RealtimeSTT/RealtimeTTS. Speed numbers and word accuracy are recorded in `docs/benchmarks.md`, and the models are chosen. **Goal: under 4 seconds from the end of speech to the first spoken word.** If it cannot be reached, we decide then between smaller models or different hardware |
| 2 | **Voice loop** | Hold a key, speak, release → speech-to-text → model → Kokoro → speakers, with sentence-by-sentence streaming. A typing mode and a "just say this" command for testing. A personality prompt with example replies and the live date and time. `[emotion:…]` tags in replies, shown on a simple face window on the laptop. The microphone is off while the buddy speaks | A 5-turn spoken conversation in which the buddy remembers what was said earlier, and the face window changes expression to match |
| 3 | **Tools and web** | `web_search`, `read_page`, `get_weather`, `get_time`. Only these allowed tools, never a command line | It correctly answers "What's the weather in [your city] tomorrow?" and a question about something from this week's news, citing what it found |
| 4 | **Hands-free** | Wake word + voice detector replace the key, using the turn-taking timings in RESEARCH.md. A filter for Whisper's made-up phrases on silence | Wake word → question → answer with no keyboard. Fewer than 1 false wake-up per hour with normal room noise |
| 5 | **Body v1: face, eye and ears** (parts you have) | XiaoZhi firmware on the XIAO with a custom board definition: the PDM microphone, the round display and the camera. Our laptop server speaks XiaoZhi's protocol. The firmware handles Wi-Fi setup from your phone, wake word and faces. Laptop speakers still do the talking | Say the wake word to the XIAO and the laptop answers. The face changes state and mood within about 0.2 seconds. "What am I holding?" takes a photo and the model describes it (slow on this CPU, but it works) |
| 6 | **Body v2: mouth and battery** (needs the amplifier and speaker) | Add the MAX98357A and speaker to the board definition. Battery on the XIAO's pads | A full conversation with the laptop's microphone and speakers off, running on battery |
| 7 | **Polish** | Long-term memory (a small local file of facts about you), interrupting it by voice (needs echo cancellation), choice of voice, over-the-air firmware updates, a 3D-printed case (Jarvis and Stack-chan publish cases to start from). Optional: show Claude Code permission prompts through Claude Desktop's Hardware Buddy API | Up to you |

## Planned project layout

```
Desktop Bot/
├── jarvis/                  Python app (runs on the laptop); how to run it: jarvis/README.md
│   ├── __main__.py         Talk / text / say / recording modes, and the conversation loop
│   ├── config.yaml         Model, voice, talk key, memory length, etc. (config.local.yaml overrides)
│   ├── audio_in.py         Push-to-talk recording (wake word comes in Phase 4)
│   ├── stt.py              Parakeet speech-to-text
│   ├── llm.py              Ollama chat, personality, memory and emotion tags
│   ├── tts.py              Kokoro (or Piper), chunking and playback
│   ├── face_sim.py         Face window on the laptop, for testing before the hardware
│   ├── listen.py, wake.py, turn.py   Hands-free listening: wake word, pauses, turn-taking (Phase 4)
│   ├── bridge.py           (Phase 5) WebSocket server for the XIAO, XiaoZhi message format
│   ├── camera.py           (Phase 5) Photos from the XIAO
│   └── tools.py            (Phase 3) web_search, news, read_page, weather, time, price, camera
├── firmware/
│   ├── display_test/       Round display test sketch (passed 4 Dec 2026)
│   └── jarvis-xiao-s3-sense/   (Phase 5) XiaoZhi board definition for the XIAO ESP32-S3 Sense
├── bench/                  Benchmarks (Phase 1) and tests
├── scripts/                download_models.py: fetches the models into models/
├── models/                 Downloaded voice/wake-word models (not committed)
└── docs/
    ├── PLAN.md             This file
    └── benchmarks.md       Phase 1 results
```

## Risks and how we handle them

| Risk | How we handle it |
|---|---|
| Too slow on this laptop | Measured first (Phase 1). Options: the 2B model, a smaller Whisper, shorter replies, or moving the brain to a stronger PC later |
| 12 GB RAM gets tight with a browser open | Load each model once and keep it loaded. Use 4-bit models. Close heavy apps while testing |
| Small models sometimes make up facts or call the wrong tool | Keep the tool list short and clearly described. Tell it in the prompt to search when unsure |
| DuckDuckGo rate-limits automated searches | Cache results. Switch to a self-hosted SearXNG if it becomes a problem |
| XiaoZhi has no ready-made definition for the XIAO Sense | We write one. XiaoZhi has a guide for custom boards and a ready-made microphone + amplifier driver (`NoAudioCodecSimplexPdm`) for exactly this pairing, and the AI Pin project has already done it for an OLED version. The fallback is our own Arduino firmware using RoboEyes |
| XiaoZhi needs the ESP-IDF 6 toolchain, which is slower to set up on Windows | Install it once at the start of Phase 5 |
| The XIAO overheats with the camera and Wi-Fi running | Heatsinks fitted. Only switch the camera on when a photo is asked for |
| Web search may not work from your network without a VPN | DuckDuckGo and Hugging Face are not reliably reachable everywhere. Phase 3 tests the search tool on your connection. SearXNG with Bing as its source is the fallback |
| Lithium-ion safety | Use a protected single cell. Never charge it unattended on the breadboard |

## Open questions

1. ~~Which ESP32 board?~~ Answered: a standard Seeed XIAO ESP32S3 (not the "Plus"), bought as the Sense kit.
2. ~~Which round display?~~ Answered: a generic 1.28" GC9A01 240×240 module with 7 pins (not Seeed's plug-on one).
3. **Did the Sense expansion board come in the box?** It is a small board, about the size of the XIAO, with the camera attached. It also carries the microphone and microSD slot.
4. **What should the buddy be called?** That becomes the wake word. The free ready-made words are things like "hey jarvis" and "alexa". A custom name needs a training run (about an hour on free Google Colab).

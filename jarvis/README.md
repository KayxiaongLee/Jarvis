# Jarvis (laptop version)

Talk to Jarvis on the laptop: say "Hey Jarvis" (or hold a key), ask your question, and Jarvis answers out loud while its face reacts in a small window. Everything runs on this laptop. The internet is only needed to download models and for Jarvis's lookups (search, news and weather).

## Before you start

Ollama must be running, with `qwen3.5:4b` downloaded. It starts by itself at login; you'll see the llama icon in the system tray. Check with:

```powershell
ollama list
```

## Run it

Run these from the project folder (`Desktop Bot`).

| Command | What it does |
|---|---|
| `uv run python -m jarvis` | **Talk.** Say **"Hey Jarvis"**, then your question. Or hold **Right Ctrl**, speak, let go |
| `uv run python -m jarvis --text` | Type instead of talking. Replies are still spoken |
| `uv run python -m jarvis --text --mute` | Type, and read the replies instead of hearing them |
| `uv run python -m jarvis say "Hello!"` | Say one sentence in Jarvis's voice |
| `uv run python -m jarvis --wav file.wav` | Feed in a recording as if you'd said it (for testing) |

- Add `--no-face` to any of these to run without the face window.
- Add `--debug` to print exactly what each lookup returned, to check Jarvis's answer against its source.
- In text mode, type `/reset` to wipe Jarvis's memory of the conversation, or `quit` to stop.
- In talk mode, close the face window to stop.
- **Interrupting:** pressing the talk key while Jarvis is speaking stops it and starts listening.

At start-up Jarvis loads for 20–35 seconds, then says hello. The hello isn't just manners: it does the model's slow first read of its personality and tools before you ask anything, so your first question is quick.

## Hands-free

1. Say **"Hey Jarvis"**. A short chime plays and the face shows "listening".
2. Ask your question. You can say it all in one go: "Hey Jarvis, what's the weather in London?"
3. **Pausing is fine, even between sentences.** Jarvis only answers after **about 2 seconds of silence**, so you can stop for breath or start a new sentence after finishing one. When you go quiet, Jarvis transcribes what you've said so far. If it's clearly unfinished ("So what we're gonna do is…", "…how long it takes to", "um", 因为), Jarvis waits **about 3 seconds**. (The English recogniser adds a full stop when a sentence sounds finished and leaves it off when you trail off; that's one of the clues.)

   Start talking again within that time and the recording simply carries on. The transcript made during the pause is reused for the answer, so no time is lost transcribing twice. If you say nothing within 5 s of the wake word, Jarvis goes back to waiting.
4. **Follow-ups:** after each reply, Jarvis keeps listening for 8 seconds without needing "Hey Jarvis". While it does, the face shows "listening" with the caption "no need to say Hey Jarvis". So you can just answer, or ask "And what about tomorrow?". When the 8 seconds pass with nothing said, the face goes idle and the terminal says `[stopped listening: say "Hey Jarvis" to talk again]`. Saying "Hey Jarvis" during the window also works: Jarvis starts listening afresh, and the wake word isn't treated as part of the question. The window used to be 4 s and invisible (the face looked idle), so it seemed as if the wake word was needed every time.
5. While Jarvis is thinking or talking, the microphone is ignored, so it doesn't hear itself. Hold the talk key to interrupt.

**No lost words.** The wake word is spotted 0.3–0.5 s after you finish saying it. Jarvis keeps the last 0.6 s of audio, so a question said straight after "Hey Jarvis" keeps its first words. Before this fix, "Hey Jarvis, what's the weather in London tomorrow?" arrived as "the weather in London tomorrow", and a short "Hey Jarvis, what time is it?" was lost completely. A leftover "Hey Jarvis" or "Jarvis," at the start of what was heard is removed. If a recording held only "Hey Jarvis", Jarvis keeps listening for the question instead of answering it.

**How well it works:**
- **"Hey Jarvis" (re-tested on 6 Dec 2026 after the rename):** heard in 36 of 36 clips spoken by six synthetic voices at different speeds, and 0 false wake-ups on 42 ordinary sentences and sound-alikes ("Travis", "Harvey", "service", "hey Siri" and others). The Chinese wake phrase wasn't re-tested because Chinese is off.
- **Earlier results were for the original phrase "Hey Buddy" (5 Dec 2026):** 38 of 40 clips heard, and zero false wake-ups in 64 minutes of a real recorded presentation. That long false-wake test has not been re-run for "Hey Jarvis". `bench/bench_wake.py --long FILE` repeats it on any recording.
- Kaylum's live test through the laptop microphone worked with "Hey Buddy". His recorded "Hey, buddy, what's the weather going to be like tomorrow afternoon?" came through as the complete question. A live test with "Hey Jarvis" is still to do.
- `bench/test_listener.py` plays four situations through the listener and checks that every question arrives complete: a question straight after the wake word, a follow-up, the wake word inside the follow-up window, and a pause after the wake word.
- **Quiet speech is the weak spot.** Your recording (peak level 0.12) was spotted with background hiss up to 0.0015 but missed with 0.002. Speak up, or sit closer, if it misses you.

**Pause test** (`uv run python bench/bench_pauses.py`): eight questions (your five recordings, plus three synthetic ones that trail off, including your live "So what we're gonna do is…") are played with a pause of 0.6, 0.9, 1.2 or 1.5 s mid-sentence.

| | Whole sentence kept | Typical wait after your last word |
|---|---|---|
| Originally (0.75 s silence) | 15 of 40 | 0.88 s |
| Judging the words, short waits | 30 of 40 | 1.10 s |
| Now (2 s, or 3 s when unfinished) | 40 of 40 | 2.18 s |

The short-wait version still cut pauses after a complete sentence ("Set a timer for ten minutes." before "and then play some music"). Kaylum preferred the 2-second wait, which keeps every test sentence whole at the cost of about 1 s more before each reply. For quicker replies, lower `silence_to_end_s`, `statement_pause_s` and `unsure_pause_s` (the old values were 0.5, 1.0 and 1.6). The terminal shows `[you might not have finished, so I waited 0.4 s longer]` when Jarvis waited for you.

**Tried and switched off:** Pipecat's [Smart Turn v3.2](https://github.com/pipecat-ai/smart-turn), a model that judges from intonation whether you've finished. On your laptop-mic recordings it was unreliable: it scored "Can you tell me how long it takes to" 0.97 finished, and your complete football question 0.07. Using it to confirm questions made replies slower (1.46 s typical wait) without keeping any extra sentences. The code is in [turn.py](turn.py) and the model file is in `models/turn/`. Set `hands_free: turn_model:` to try it again, for example with the XIAO's microphone.

**Settings** (`wake:` and `hands_free:` in `jarvis/config.yaml`):
- Pauses: `silence_to_end_s` (questions), `statement_pause_s` (finished statements) and `unsure_pause_s` (no full stop) are all 1.75, and `max_pause_s` (clearly mid-sentence) is 2.75. One turn can last up to `max_question_s` (30 s). Each gets about 0.25 s extra while the voice detector decides it's silence. Raise `statement_pause_s` if Jarvis still cuts you off; lower it if it feels slow to answer.
- Change the wake phrase: any English words in the model's dictionary, or Chinese characters, with no training needed.
- Make it wake more easily: lower `threshold`.
- Turn off follow-ups: `follow_up_s: 0`.
- Turn off the chime: `chime: false`.
- Turn off hands-free and use the key only: `wake: enabled: false`.

**If Jarvis never hears "Hey Jarvis":** check the microphone isn't muted. Many laptops have a mic-mute key, often F4 with a small light.

## What you'll see in the terminal

```
You: Tell me a fun fact about octopuses.   [speech-to-text 0.26 s]
Jarvis: Let me check.
   [looking up: web_search({"query": "fun facts about octopuses"})]
 Octopuses have three hearts! Two pump blood to their gills, while the third...
   [first sound after 7.32 s, answer after 18.68 s, pauses 0.0 s | model read 1423 tokens in 4.87 s, wrote 46 at 5.2/s]
```

| Measure | Meaning |
|---|---|
| first sound | Time from letting go of the key to hearing Jarvis |
| answer | With a lookup: time until the real answer starts, after "Let me check." |
| pauses | Silence in the middle of the answer while the next part was still being made (the wait after "Let me check." is not counted) |
| model read / wrote | How much the model had to read and how fast it wrote |

## Looking things up

Jarvis has five tools, and these are the only actions it can take. It has no access to your files or a command line.

| Tool | Used for | Source |
|---|---|---|
| `web_search` | Facts: science, people, places, numbers | Free web search (Google, Bing or Yahoo, tried in turn) |
| `news` | Anything from the past week: sport, events, releases | News search, past 7 days |
| `read_page` | Reading one of the search results in full | The page itself (first 1,500 characters) |
| `get_weather` | Weather now and for the next 7 days | Open-Meteo (no account needed) |
| `get_price` | Stocks, indexes, gold, oil, crypto, exchange rates | Yahoo Finance's free price service. Works only some of the time through your VPN; if it doesn't answer within about 10 s, Jarvis says it couldn't get the live price |

**How it works:** when Jarvis decides to look something up, it says "Let me check." and the face shows "thinking". When the result is in, it answers, and it usually says where the answer came from. Before stating any real-world fact it is told to look it up, because its own memory gets facts wrong (in testing it got octopus hearts wrong from memory and right after a search). The current date and time are given to it with every message, so it doesn't need a tool for those.

**Set your home city** in `jarvis/config.local.yaml`, so "what's the weather tomorrow?" works without naming a place:

```yaml
tools:
  home_city: London
```

**Speed:** "Let me check." comes about 7 seconds after a lookup question, and the answer about 12 seconds (weather) to 18 seconds (web search). Most of that is the search site itself (2–10 s) and the model reading the results (about 50 tokens, roughly 35 words, a second). Questions that need no lookup still get their first word in about 2.5 seconds.

## The face

| State | What the face does |
|---|---|
| Listening | Eyes grow, and a ring pulses under them |
| Thinking | Eyes look up to the side, and three dots count |
| Speaking | Eyes bob gently |
| Idle | Blinks and glances around |

The model starts every reply with an emotion tag, such as `[happy]` or `[curious]`, that sets the eyes. The tag is never spoken. The moods are neutral, happy, sad, surprised, curious, sleepy and angry. A mood fades back to neutral after about 12 seconds of quiet. To preview every state and mood, run:

```powershell
uv run python -m jarvis.face_sim
```

## Chinese

> **Off by default** (it was switched off on 5 Dec 2026 until a Chinese speaker can review it).
> While it's off, the Chinese speech recogniser and voice don't load, "你好贾维斯" doesn't wake
> Jarvis, and Jarvis answers any Chinese message in English, saying it only speaks English for now.
>
> To switch it on:
> - download the Chinese models: `uv run python scripts/download_models.py --chinese`;
> - in `jarvis/config.local.yaml`, set `stt: chinese: true` and `tts: chinese: true`;
> - add `"你好贾维斯"` back to `wake: phrases`.
>
> The XIAO's wake word is always "Jarvis"; once awake, it understands and answers Chinese
> too when this is on. Everything below describes how it works when on.

Jarvis understands and speaks Mandarin Chinese as well as English. Talk to it in Chinese and it answers in Chinese. Ask in English for something "in Chinese for my friend" and it switches for that reply.

| Part | English | Chinese |
|---|---|---|
| Hearing | Parakeet | SenseVoice. Both run on every question. SenseVoice's text is used when it is mostly Chinese: at least twice as many Chinese characters as English words, so "今天NBA比赛怎么样" counts. Otherwise Parakeet's text is used. This adds about 0.2 s. One stray character isn't enough: English "Hey Jarvis" once came back from SenseVoice as "嘿EY BY" |
| Voice | Kokoro v1.0, `af_heart` | Kokoro v1.1-zh, `zf_001`. Each spoken piece goes to whichever voice matches its language |
| "Let me check" | Let me check. | 我查一下。 |

- **Choose a different Chinese voice:** set `tts: zh_voice:` in `jarvis/config.local.yaml`. Voices `zf_001`–`zf_099` are female and `zm_009`–`zm_100` are male.
- **Names:** in Chinese, Jarvis writes "Kaylum" in English letters and calls itself 贾维斯, as in the wake word. Without this rule it made up a different Chinese spelling of Kaylum each time. Chinese questions also get a short "please answer in Chinese" note, because the long English personality otherwise pulled half of the replies into English.
- **Chinese place names** work for weather (北京, 上海), as do 明天 and 后天.
- **Use the fp16 Chinese model, not the int8 one.** The int8 version took 23 s to make 4 s of speech on this laptop; fp16 takes 2.4 s.
- **Chinese off** (the default) makes start-up about 15 s quicker.

## Personality

Jarvis is written as a desk companion more than an assistant. It is Kaylum's robot, cheerful, curious and a little cheeky, and it has its own favourites and hobbies: collecting odd facts, people-watching from the desk, practising expressions. It remembers what you said earlier the same day and brings it back. It notices the time of day, and when you're bored it suggests a game rather than a web search. When you ask it to talk to a visitor, it speaks to them and calls itself Kaylum's robot.

- **Where it lives:** `PERSONALITY` and `EXAMPLES` at the top of [llm.py](llm.py). Edit the text there to change Jarvis's character.
- **Your pronouns:** set `user_pronouns` in `jarvis/config.local.yaml`, for example `he/him`. If it's empty, Jarvis uses your name instead. In testing, the model otherwise sometimes guessed wrongly.
- **Not repeating itself:** the example conversations are kept unlike everyday questions, because the 4B model copies an example almost word for word when a question matches it. When you ask something resembling an earlier question, such as "What can you do?" and later "Tell my friend what you can do", Jarvis is reminded to answer in new words. Without that reminder it repeated up to 27 words of its earlier answer.
- **Testing changes:** `uv run python bench/bench_personality.py --runs 2` plays a 24-question conversation and counts copied examples, repeated wording, repeated openings, introductions that don't say "Kaylum's", and wrong pronouns. Don't run it while Jarvis is running: both use the same model, and each one ruins the other's speed.

## Asking for an expression

Ask "show me your angry face", "can you look surprised?" or "make a sad face", and Jarvis shows it. Jarvis also spots these requests itself and sets the face directly, because in testing the model sometimes refused ("I don't have an angry face"). The terminal shows the face used for each reply, for example `[face: angry | ...]`. Words like *mad*, *smile*, *shocked* and *tired* also work.

## Settings

Settings are in `jarvis/config.yaml`: model, voice, voice speed, talk key, memory length and so on. To change something just for yourself, create `jarvis/config.local.yaml` with only the keys you want to change. For example, to make F8 the talk key:

```yaml
audio:
  push_to_talk_key: f8
```

## Known limits

- **About 6–7 seconds** from letting go of the key to the first word, and **pauses in longer replies**. This laptop has to run the model and Kokoro on the same 4 CPU cores, and producing Kokoro speech takes about as long as saying it. Speech is cut into pieces that grow (about 8, 16, then 32 words), which halved the pauses in testing at the cost of starting about 1 second later. Long replies such as stories can still pause for a few seconds (see `docs/benchmarks.md`).
- **Memory holds the last 20 exchanges.** When it fills up, the oldest half is dropped in one go, and that one reply is slower because the model re-reads everything. `/reset` causes the same one-off slowdown.
- **Lookups are slow** (12–18 s to the answer) and depend on free search sources, which sometimes return nothing. If every source fails, Jarvis says it couldn't find an answer. Search quality varies: news results sometimes mix in fantasy football or other off-topic items.
- **Start-up takes 25–50 seconds** (talk mode with Chinese on is the slowest), because three speech models load and the model reads its personality and tool descriptions before saying hello.
- **Echo:** while Jarvis is speaking, it isn't listening, unless you press the key. Saying "Hey Jarvis" over it doesn't interrupt it.
- **One Jarvis at a time.** Two programs using the model at once (two Jarviss, or Jarvis and a test) take turns with its memory of the conversation, so every reply re-reads everything: 70–90 s to the first word instead of about 5 s.
- **The personality makes replies a little longer** (often two full sentences, sometimes three), so they take longer to say. The prompt is about 600 tokens longer (about 3,100 in all). Start-up time didn't change measurably in testing (55 s with the model loading from disk, both before and after), and time to the first word stayed about the same (4.5–5 s, typed questions).

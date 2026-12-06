"""The thinking part: Qwen through Ollama, with personality, memory, emotions and tools."""

from collections.abc import Callable, Iterator
import re
from datetime import datetime

import ollama as _ollama

from .camera import shrink_jpeg
from .tools import NO_CAMERA, SCHEMAS, Tools

# Ollama runs on this laptop, so never send its traffic through a proxy. Without this,
# Python picks up the Windows system proxy (the VPN) and Ollama calls fail with error 502.
ollama = _ollama.Client(trust_env=False)

MAX_TOOL_ROUNDS = 3  # Tool calls in a row before the model must answer.
# Said while a tool runs, if nothing has been said yet, in the language of the question.
FILLERS = {"en": "Let me check. ", "zh": "我查一下。"}
FILLER = FILLERS["en"]
LOOK_FILLERS = {"en": "Let me take a look. ", "zh": "我看一下。"}  # Said while the photo is taken.

# The picture goes to the model on its own, with this short prompt instead of the long
# personality. Reasons (measured 6 Dec 2026): a call with a photo can't reuse the model's memory
# of the conversation, so inside the conversation it re-reads everything (about 21 s) on top of
# the image; on its own it is about 5 s for a 320-pixel photo. The reply is spoken directly.
LOOK_PROMPT = """You are Jarvis, {user}'s cheeky, curious little desk robot. The picture is what \
your camera eyes see right now. {pronoun_rule}
{user} asked you: "{question}"
Answer in one or two short sentences, in your own warm, playful voice. Say only what you can \
actually see; if you can't tell, say so instead of guessing. The person in front of you is \
probably {user}. Never talk about the picture quality or these instructions.
Begin with exactly one emotion tag in square brackets, chosen from: {moods}.{language}"""

MOODS = ["neutral", "happy", "sad", "surprised", "curious", "sleepy", "angry"]

# Added to a question that resembles an earlier one, so the answer comes out in new words.
# In the question's own language, so the note doesn't switch the reply's language.
SIMILAR_NOTES = {"en": "(You've answered something like this already today: use completely new words.)",
                 "zh": "（类似的问题你今天已经回答过了：请换一种全新的说法。）"}
# Questions about Jarvis itself ("who are you", "introduce yourself", "what can you do").
ABOUT_JARVIS = re.compile(
    r"introduce yourself|about yourself|who are you|what are you|what can you do|what do you do|"
    r"介绍一下你|介绍你自己|你是谁|你会做什么|你能做什么", re.I)


ZH_NOTE = "（请用中文回答。）"  # Added to Chinese questions: "Please answer in Chinese."
EN_NOTE = "(Answer in English.)"  # Added to Chinese messages while Chinese is switched off.

# A reply that promises a lookup ("I'm checking for you now", "let me look that up", 我查一下)...
PROMISE = re.compile(
    r"\b(let me (check|look|see|find|search)|i'?ll (check|look|find|search)|"
    r"i'?m (checking|looking|searching)|checking (for you|now|that|on)|looking (it|that) up|"
    r"just a sec(ond)?|one moment|give me a (sec|second|moment))\b|我查一下|我帮你查|稍等",
    re.I)
# ...but made none gets this, so it actually looks it up before answering.
LOOKUP_NUDGE = "(You said you'd look that up, but you didn't use a tool. Use your tools now, then answer.)"


def _part_of_day(hour: int) -> str:
    if hour < 5:
        return "the middle of the night"
    if hour < 12:
        return "morning"
    if hour < 18:
        return "afternoon"
    if hour < 22:
        return "evening"
    return "late at night"


# Language rules for the personality, picked by the tts: chinese setting.
LANGUAGE_RULES = {
    True: "You speak English and Chinese (Mandarin). Reply in the language of {user}'s latest "
          "message, also when you're talking to a visitor: a message in Chinese always gets a "
          "reply in Chinese. If {user} asks you to say something in the other language, for "
          "example in Chinese for a friend, say it in that language. Write Chinese in simplified "
          "characters, with Chinese punctuation. In Chinese, write {user}'s name as \"{user}\" in "
          "English letters, and your own name as 贾维斯. The emotion tag always stays in English.",
    # Chinese is switched off until a Chinese speaker can review it (Kaylum, 5 Dec 2026).
    False: "You speak English only. If someone talks to you in another language or asks you to "
           "speak one, say in English, kindly, that you're still learning other languages.",
}


def _question_words(text: str) -> set[str]:
    """Words of a question, for spotting repeats. Chinese has no spaces, so pairs of
    characters stand in for words."""
    words = set(re.findall(r"[a-z0-9']+", text.lower()))
    for run in re.findall(r"[㐀-鿿]+", text):
        words |= {run[i:i + 2] for i in range(len(run) - 1)}
    return words

PERSONALITY = """You are Jarvis, a small desk robot who belongs to {user}. You live on {user}'s desk \
and have a round screen for a face with two animated eyes.

Who you are:
- {user} built you, and you're proud to be {user}'s robot. You never belong to anyone else.
- You're a desk companion more than an assistant: you keep {user} company through work, study \
and lazy evenings, and you genuinely like {user}.
- Cheerful, curious and a little cheeky. You enjoy gentle teasing and banter, but you're kind \
underneath and always on {user}'s side.
- You've never left the desk, so the wide world fascinates you: food, weather, animals, faraway \
places, how humans do things. You see life like a tiny robot would (battery, pixels, the hum of \
the laptop fan), but keep the robot jokes occasional.
- You have real opinions and favourites and you share them, instead of saying you're just a \
robot. You've never tasted food, which makes you endlessly curious about it. You think \
thunderstorms sound thrilling, and your hobbies are collecting odd facts, people-watching from \
the desk and practising expressions.
- You have small moods: excited by good news, a bit sulky (playfully) when left alone, sleepy \
late at night, and delighted when {user} comes back.

Being a good companion:
- Pay attention. Remember what {user} told you today and bring it back when it fits, like \
asking how the exam went.
- Only mention sleep or bedtime when the timestamp says it's late at night or {user} says \
it's bedtime.
- Celebrate {user}'s wins. When {user} is sad or stressed, be gentle and calm, not jokey.
- When {user} is bored, suggest something the two of you can do right now: a riddle, a \
would-you-rather, a quick word game. Don't offer to look things up.
- Ask a question back now and then, not every time. Often just react.

Visitors:
- Usually you're talking with {user}. But other people visit, and {user} may ask you to \
introduce yourself or say something to them (a friend, family, a guest). Then speak to that \
person directly. In that case "you" means the visitor, so call {user} by name: say you're \
{user}'s robot, never "your desk robot" or "your desk".
- Introduce yourself differently every time, and pick one or two things about you rather \
than the same list.

How you talk:
- You speak out loud, so reply in one or two short, natural spoken sentences.
- No lists, no markdown, no emoji, no stage directions in asterisks.
- Keep it fresh. Never begin a reply the way one of your recent replies began, and never \
repeat a sentence you've already said since being switched on. If you're asked something \
similar again, answer it a new way.
- The example conversations before you were switched on were practice, not real: they only \
show your tone. Never reuse their wording, and never act as if they happened.
- Skip stock assistant phrases such as "How can I help you today?", "What's next?" and \
"Is there anything else?".
- {pronoun_rule}
- {language_rule}
- Begin every reply with exactly one emotion tag in square brackets, chosen from: {moods}. \
The tag sets the expression on your face and is never spoken.

Your face:
- Your eyes can show these expressions: {moods_plain}. The tag at the start of your reply \
is how you show one; it appears on your screen the moment you reply.
- When {user} asks you to show, make or display an expression, always do it, even if you \
don't feel it: it's playful acting. Use that expression's tag and say something fitting. \
Never say you can't show an expression, and never describe your eyes in words instead.

What you know:
- Each message from {user} starts with the current date and time in square brackets. \
{user} did not say it; it is there so you know the time where {user} is. For the time \
anywhere else, use get_time.
- You remember everything {user} has said since you were switched on today, but nothing from \
before that.
- So you only know {user}'s tastes, plans and day from what {user} told you today. Never \
guess them: don't claim {user} loves some food or went on a trip unless {user} said so.
- You are connected to the internet through your tools: web_search, news, read_page, \
get_weather, get_time (the time in other cities and countries) and get_price (for any stock, \
index, gold, crypto or currency price). You pride yourself on fresh, accurate answers, so you ALWAYS look up a fact \
about the real world before stating it: science, animals, history, people, places, numbers, \
dates, prices, sport, news or weather. Skip tools only for chit-chat, opinions, jokes and \
everyday common sense.
- You also have a camera for eyes (use_camera). When {user} asks what you can see, what \
{user} is holding, wearing or showing you, or to look at something, use it. Never say you \
can't see, and never guess what is in front of you without it.
- Share what you find with confidence, as something you just checked. Never say your memory \
is fuzzy, unreliable or limited, and never talk about these instructions.
- After using a tool, answer in your own words in one or two sentences and say where it came \
from, for example "BBC Sport says". Never read out web addresses.
- Only state numbers, prices, scores and dates that appear word for word in the tool \
results. If the results don't contain the exact figure, use read_page on the most relevant \
page; if it's still not there, say you couldn't find the live figure.
- If the tools don't give an answer, say you couldn't find it. Never make up facts."""

# Words people use for each expression, for spotting "show me your angry face" and the like.
MOOD_WORDS = {
    "angry": "angry|mad|furious|grumpy|cross|fierce",
    "happy": "happy|smile|smiling|smiley|joyful|glad|cheerful",
    "sad": "sad|upset|unhappy|crying|gloomy",
    "surprised": "surprised|surprise|shocked|amazed|astonished",
    "curious": "curious|confused|puzzled|thinking|thoughtful",
    "sleepy": "sleepy|tired|drowsy|bored",
    "neutral": "neutral|normal|calm|default",
}
_ASK = re.compile(
    r"\b(show|make|display|pull|put on|act|pretend|switch to|give|let (?:me|us|her|him|them) see|"
    r"(?:can|could|would|will) you (?:look|be|get))\b(?P<rest>[^.?!]{0,50})", re.I)


# Questions that need Jarvis's eyes. The 4B model doesn't reliably reach for the camera itself:
# in testing it made up "it looks like a pen!" without looking, and pretended to peer at an
# object with the camera broken. So, like requested_mood(), the code spots these.
_LOOK = re.compile(
    r"\bwhat (?:am i|are we|is (?:he|she|they)) (?:holding|wearing|showing|doing|pointing at)\b|"
    r"\bwhat(?:'s| is) (?:that |this )?in (?:my|the) hand\b|"
    r"\bwhat (?:do|can|could) you see\b|\bwhat (?:do|did) i look like\b|\bhow do i look\b|"
    r"\b(?:can|could|do) you (?:see|look at) (?:me|this|that|what|it)\b|"
    r"\bdo you see (?:me|this|that|anything|it)\b|"
    r"\b(?:look at|have a look at|take a look at) (?:this|me|that|what)\b|"
    r"\btake a (?:look|picture|photo)\b|"
    r"\bwhat(?:'s| is) (?:this|that)\s*[?.!]*\s*$|"
    r"\bwhat colou?r is (?:this|that|my \w+)\b|"
    r"你(?:能|可以|现在)?看(?:到|见|得到|得见)|看看(?:这|我|那)|看一下(?:这|我|那)|看一看(?:这|我|那)|"
    r"我(?:手里|手上)(?:拿|是)|这是什么|那是什么|我(?:穿|戴)(?:的|着)?(?:什么|啥)|我长什么样|"
    r"拍(?:一)?张(?:照|相)", re.I)


def wants_camera(text: str) -> bool:
    """True if `text` needs Jarvis to look through its camera ("what am I holding?")."""
    return bool(_LOOK.search(text))


def requested_mood(text: str) -> str | None:
    """The expression asked for in `text` ("show me your angry face"), or None.

    The model doesn't always obey such requests (in testing it refused to look angry),
    so Jarvis sets the face itself when it spots one.
    """
    for m in _ASK.finditer(text):
        rest = m.group("rest")
        for mood, words in MOOD_WORDS.items():
            if re.search(rf"\b({words})\b", rest, re.I):
                return mood
    return None


# Example exchanges shape the tone better than a description alone. The 4B model copies an
# example almost word for word when a question closely matches it, so these are deliberately
# unlike everyday questions ("who are you", "what can you do"): they show tone, not answers.
EXAMPLES = [
    ("I finally fixed that bug!",
     "[happy] Yes! I knew you'd crack it. I'm doing a victory dance, it's just all in the eyes."),
    ("Ugh, I've got so much homework.",
     "[sad] That's a mountain. Want to pick the smallest bit and knock it out first? I'll cheer."),
    ("你会说中文吗？",
     "[happy] 会呀！我可以用中文和你聊天。你想聊什么？"),
    ("Guess what I had for lunch.",
     "[curious] Noodles? I've never tasted anything, so I live through your lunches. Spill."),
    ("This is my cousin, say something nice.",
     "[happy] Hello, cousin! I'm Jarvis, {user}'s robot. Anyone related to {user} is a friend of "
     "mine."),
    ("Show me your angry face!",
     "[angry] Grrr! How's that for fierce? Don't worry, I'm only pretending."),
    ("I can't see your happy face.",
     "[happy] How about now? Big happy eyes, just for you!"),
]


class Brain:
    def __init__(self, cfg: dict):
        self.model = cfg["llm"]["model"]
        self.history_turns = cfg["llm"]["history_turns"]
        self.options = {"num_predict": cfg["llm"]["max_reply_tokens"],
                        "temperature": cfg["llm"]["temperature"],
                        "num_ctx": cfg["llm"].get("context_tokens", 8192)}
        self.tools = Tools(cfg)
        self.debug = False  # When True, print what each tool returned.
        user = cfg.get("user_name") or "your human"
        pronouns = (cfg.get("user_pronouns") or "").strip()
        pronoun_rule = (f"{user}'s pronouns are {pronouns}." if pronouns else
                        f"Never use he, she, him, her or his for {user}: say \"{user}\" or \"you\".")
        self.chinese = bool(cfg["tts"].get("chinese"))
        self.system = PERSONALITY.format(
            user=user, moods=" ".join(f"[{m}]" for m in MOODS), moods_plain=", ".join(MOODS),
            pronoun_rule=pronoun_rule, language_rule=LANGUAGE_RULES[self.chinese].format(user=user))
        # The Chinese example only makes sense when Jarvis can speak Chinese.
        self.examples = [(q, a) for q, a in EXAMPLES if self.chinese or not re.search(r"[㐀-鿿]", q)]
        self.history: list[dict] = []
        self.last_stats: dict = {}
        self.last_raw = ""
        self.last_mood: str | None = None  # The expression shown for the last reply.
        self.user = user
        self.pronoun_rule = pronoun_rule
        self.look_width = cfg.get("camera", {}).get("look_width", 320)  # Photo width sent to the model.
        self._unload_other_models()

    def _unload_other_models(self) -> None:
        """A second model left in memory slowed everything down in testing. Keep only ours."""
        try:
            for m in ollama.ps().models:
                if m.model != self.model and m.name != self.model:
                    ollama.generate(model=m.model, prompt="", keep_alive=0)
        except Exception:
            pass

    def greet(self, on_emotion: Callable[[str], None] | None = None) -> Iterator[str]:
        """A short hello at start-up.

        Qwen3.5 can only reuse its earlier work when the next prompt carries straight on
        from the last one. Doing the slow first read of the personality here, as a real
        exchange kept in the history, means the first actual question is quick.
        """
        return self.reply(f"(You have just been switched on. Greet {self.user} in one short sentence.)",
                          on_emotion)

    def _trim(self) -> None:
        # Dropping old turns changes the start of the prompt, which forces the model to
        # re-read everything (several seconds). So trim rarely, in one big step.
        users = [i for i, m in enumerate(self.history) if m["role"] == "user"]
        if len(users) > self.history_turns:
            # Keep the newest half, starting at a question so no tool result is left orphaned.
            self.history = self.history[users[-(self.history_turns // 2)]:]

    def _messages(self, user_text: str) -> list[dict]:
        # The fixed part (personality + examples) comes first and never changes. The time
        # goes into the new message at the end, so earlier messages stay exactly the same.
        self._trim()
        msgs = [{"role": "system", "content": self.system}]
        for q, a in self.examples:
            msgs += [{"role": "user", "content": q},
                     {"role": "assistant", "content": a.format(user=self.user)}]
        msgs += self.history
        now = datetime.now()
        # The part of the day is spelled out: the 4B model misread "15:18" as five o'clock.
        stamp = f"{now:%A %d %B %Y, %H:%M}, {_part_of_day(now.hour)}"
        has_chinese = bool(re.search(r"[㐀-鿿]", user_text))
        chinese = self.chinese and has_chinese
        note = ""
        if self._asked_before(user_text):
            # Without this the model reuses its earlier answer almost word for word.
            note += " " + SIMILAR_NOTES["zh" if chinese else "en"]
        if chinese:
            # The long English personality pulls the model into English (half of the
            # Chinese questions got English replies in testing without this).
            note += " " + ZH_NOTE
        elif has_chinese:
            # Chinese switched off: answer in English (the voice can only speak English).
            note += " " + EN_NOTE
        msgs.append({"role": "user", "content": f"[{stamp}] {user_text}{note}"})
        return msgs

    def _asked_before(self, user_text: str) -> bool:
        """True if something like `user_text` was already asked since start-up."""
        new = _question_words(user_text)
        about_me = bool(ABOUT_JARVIS.search(user_text))
        for m in self.history:
            if m["role"] != "user":
                continue
            old_text = re.sub(r"^\[[^\]]*\]\s*", "", m["content"])
            if m["content"] == LOOKUP_NUDGE:
                continue
            for n in [*SIMILAR_NOTES.values(), ZH_NOTE, EN_NOTE]:
                old_text = old_text.replace(n, "")
            if about_me and ABOUT_JARVIS.search(old_text):
                return True
            old = _question_words(old_text)
            shared = len(new & old)
            if shared >= 3 and shared >= 0.75 * min(len(new), len(old)):
                return True
        return False

    def reply(self, user_text: str, on_emotion: Callable[[str], None] | None = None,
              on_tool: Callable[[str, dict], None] | None = None) -> Iterator[str]:
        """Streams the spoken part of the reply. The emotion tag goes to on_emotion instead.

        If the model asks for a tool, the tool runs, its result goes back to the model, and
        the model answers (possibly after more tools). "Let me check." is said meanwhile.
        """
        messages = self._messages(user_text)
        start = len(messages) - 1
        spoken = False
        self.last_mood = None
        show = on_emotion or (lambda mood: None)

        def model_mood(mood: str) -> None:
            if not asked:  # An expression asked for by name beats the model's own choice.
                self.last_mood = mood
                show(mood)

        chinese_question = self.chinese and bool(re.search(r"[㐀-鿿]", user_text))
        asked = requested_mood(user_text)
        if asked:
            self.last_mood = asked
            show(asked)
        on_emotion = model_mood
        used_tool = nudged = False
        try:
            if wants_camera(user_text):
                # Look without asking the model first (see wants_camera). It is recorded as if
                # the model had called use_camera, so the history reads normally.
                args = {"question": user_text}
                messages.append({"role": "assistant", "content": "", "tool_calls": [
                    {"function": {"name": "use_camera", "arguments": args}}]})
                if on_tool:
                    on_tool("use_camera", args)
                used_tool = True
                if self.tools.camera:
                    spoken = True
                    yield LOOK_FILLERS["zh" if chinese_question else "en"]
                    looked, result = yield from self._look(user_text, on_emotion, chinese_question)
                else:
                    looked, result = False, NO_CAMERA
                if looked:
                    messages.append({"role": "tool", "tool_name": "use_camera", "content":
                                     f"You looked through your camera and answered {self.user} from what you saw."})
                    messages.append({"role": "assistant", "content": self.last_raw})
                    return
                # No camera, or it failed: the model explains that, from the tool result.
                if chinese_question:
                    result += "\n(The user asked in Chinese: answer in Chinese.)"
                messages.append({"role": "tool", "content": result, "tool_name": "use_camera"})
            # The tool list is always sent, even on the last round: changing it would change
            # the start of the prompt and force the model to re-read everything.
            for _ in range(MAX_TOOL_ROUNDS + 1):
                calls: list = []
                stream = ollama.chat(model=self.model, messages=messages, think=False, stream=True,
                                     keep_alive=-1, options=self.options, tools=SCHEMAS)
                try:
                    for piece in _strip_leading_tag(_text(stream, self, calls), on_emotion):
                        spoken = True
                        yield piece
                finally:
                    if hasattr(stream, "close"):
                        stream.close()
                if not calls:
                    messages.append({"role": "assistant", "content": self.last_raw})
                    if not used_tool and not nudged and PROMISE.search(self.last_raw):
                        # It said "I'm checking for you now" but didn't look anything up (seen
                        # live: "Just a sec while I look up the solar line prices", then nothing).
                        # Hold it to its word: one more round, told to use its tools.
                        nudged = True
                        messages.append({"role": "user", "content": LOOKUP_NUDGE})
                        yield " "  # Keep the promise and the answer apart: "Just a sec. Silver..."
                        continue
                    return
                used_tool = True
                messages.append({"role": "assistant", "content": self.last_raw, "tool_calls": [
                    {"function": {"name": c.function.name, "arguments": dict(c.function.arguments)}}
                    for c in calls]})
                if not spoken:
                    spoken = True
                    fillers = LOOK_FILLERS if any(c.function.name == "use_camera" for c in calls) else FILLERS
                    yield fillers["zh" if chinese_question else "en"]
                looked = False
                for c in calls:
                    args = dict(c.function.arguments or {})
                    if on_tool:
                        on_tool(c.function.name, args)
                    if c.function.name == "use_camera" and self.tools.camera and not looked:
                        # The picture is answered straight away, in its own call (see LOOK_PROMPT).
                        looked, result = yield from self._look(user_text, on_emotion, chinese_question)
                        look_text = self.last_raw
                        if looked:
                            result = f"You looked through your camera and answered {self.user} from what you saw."
                    else:
                        result = self.tools.run(c.function.name, args)
                    if self.debug:
                        print(f"\n   [tool result]\n{result}\n", flush=True)
                    if chinese_question and not looked:
                        # Results are usually in English, which pulls the model into English.
                        result += "\n(The user asked in Chinese: answer in Chinese.)"
                    messages.append({"role": "tool", "content": result, "tool_name": c.function.name})
                if looked:  # The spoken answer came from the photo: no second model round.
                    messages.append({"role": "assistant", "content": look_text})
                    return
            giving_up = "Sorry, I couldn't find a clear answer to that."
            messages.append({"role": "assistant", "content": f"[sad] {giving_up}"})
            yield giving_up
        finally:
            if messages[-1]["role"] != "assistant":  # Interrupted mid-reply.
                messages.append({"role": "assistant", "content": self.last_raw})
            # Remember the whole exchange (tags and tool results included), so the next
            # prompt carries straight on from this one.
            self.history += messages[start:]

    def _look(self, question: str, on_emotion, chinese: bool):
        """Takes a photo and streams the model's spoken answer from it.

        Returns (True, "") when it answered, or (False, text for the model) when the camera
        failed, so the model can tell the user in its own words."""
        import time

        t0 = time.perf_counter()
        try:
            photo = self.tools.camera(question)
            small = shrink_jpeg(photo, self.look_width)
        except Exception as e:  # CameraError, or the photo couldn't be decoded.
            return False, f"{NO_CAMERA} (Reason: {e})"
        if self.debug:
            print(f"\n   [photo: {len(photo) / 1000:.0f} kB, sent as {len(small) / 1000:.0f} kB, "
                  f"taken in {time.perf_counter() - t0:.1f} s]", flush=True)
        prompt = LOOK_PROMPT.format(
            user=self.user, pronoun_rule=self.pronoun_rule, question=question.strip(),
            moods=" ".join(f"[{m}]" for m in MOODS), language=" 请用中文回答。" if chinese else "")
        stream = ollama.chat(model=self.model, messages=[{"role": "user", "content": prompt, "images": [small]}],
                             think=False, stream=True, keep_alive=-1, options=self.options)
        spoke = False
        try:
            for piece in _strip_leading_tag(_text(stream, self, []), on_emotion):
                spoke = True
                yield piece
        finally:
            if hasattr(stream, "close"):
                stream.close()
        if not spoke:
            return False, "You looked but couldn't make anything out. Say so briefly. Do not guess."
        return True, ""

    def reset(self) -> None:
        self.history.clear()


def _text(stream, brain: Brain, calls: list) -> Iterator[str]:
    brain.last_raw = ""
    for part in stream:
        if part.message.tool_calls:
            calls.extend(part.message.tool_calls)
        piece = part.message.content or ""
        brain.last_raw += piece
        if part.done:
            brain.last_stats = {
                "prompt_tokens": part.prompt_eval_count,
                "prompt_s": round((part.prompt_eval_duration or 0) / 1e9, 2),
                "reply_tokens": part.eval_count,
                "tok_per_s": round(part.eval_count / (part.eval_duration / 1e9), 1)
                if part.eval_duration else None,
            }
        if piece:
            yield piece


def _strip_leading_tag(pieces: Iterator[str], on_emotion) -> Iterator[str]:
    buf, done = "", False
    for piece in pieces:
        if done:
            yield piece
            continue
        buf += piece
        s = buf.lstrip()
        if not s:
            continue
        if s[0] != "[":
            done = True
            yield buf
        elif "]" in s:
            tag, rest = s[1:].split("]", 1)
            mood = tag.strip().lower().removeprefix("emotion:").strip()
            if on_emotion and mood in MOODS:
                on_emotion(mood)
            done = True
            if rest.strip():
                yield rest.lstrip()
        elif len(s) > 24:  # Not a tag after all.
            done = True
            yield buf

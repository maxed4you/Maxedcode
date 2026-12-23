"""What was said and what to say: pure functions, no audio, no models (tests/test_voice.py).

The recognizer writes Russian and English, so the few fixed words here (stop, yes, no) are in these two languages.
They are only for what must work without a model: stopping it and answering an approval. Everything else is the
agent's to understand.
"""
import re
from difflib import SequenceMatcher

STOP = {"стоп", "стой", "хватит", "отмена", "отмени", "замолчи", "тихо", "остановись", "прекрати", "достаточно",
        "stop", "cancel", "quiet", "enough", "abort", "топ", "top"}      # "топ": how "стоп" is heard over the voice
BYE = {"спасибо", "все", "всё", "пока", "свободен", "спи", "отбой", "thanks", "bye", "goodbye", "sleep"}
# no "okay" and "yeah": the recognizer writes them for a cough or a word it could not make out
YES = {"да", "давай", "разрешаю", "можно", "подтверждаю", "yes", "allow", "approve"}
NODS = YES | {"ага", "угу", "ок", "окей", "ok", "okay", "yeah", "yep", "mhm", "понятно", "ясно", "хорошо"}      # said along, not to stop it
NO = {"нет", "неа", "не", "нельзя", "запрещаю", "no", "nope", "deny", "don't", "dont"}
FILLER = {"ну", "а", "э", "эм", "мм", "эй", "так", "вот", "хей", "please", "пожалуйста", "hey", "uh", "um", "oh", "ой",
          "большое", "very", "much", "you", "thank", "на", "этом", "сегодня", "конечно", "sure", "надо", "it", "that"}


def words(text):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)?", str(text or "").lower().replace("’", "'"))


def _near(a, b):
    """The same word as heard: "жарвис" is "джарвис"; "сервис" is not."""
    if a == b:
        return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 2:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def wake(text, names):
    """(called, the rest): was it called by name in the first words, and what was said besides the name."""
    said = list(re.finditer(r"[^\W_]+", str(text or "")))
    wanted = [words(n) for n in str(names).split(",") if words(n)]
    for i in range(min(4, len(said))):
        for name in wanted:
            part = [m.group().lower() for m in said[i:i + len(name)]]
            if len(part) == len(name) and all(_near(a, b) for a, b in zip(part, name)):
                before = [m.group().lower() for m in said[:i]]
                if any(w not in FILLER for w in before):     # "я смотрел про Джарвис": spoken about, not to
                    continue
                rest = text[said[i + len(name) - 1].end():]
                return True, rest.lstrip(" ,.!?:;-—…").strip()
    # "Открой браузер, Джарвис": the name closes the sentence
    for name in wanted:
        tail = [m.group().lower() for m in said[-len(name):]]
        if len(said) > len(name) and len(tail) == len(name) and all(_near(a, b) for a, b in zip(tail, name)):
            head = text[:said[-len(name)].start()]
            if head.rstrip().endswith(","):
                return True, head.rstrip(" ,").strip()
    return False, text


def _only(text, wanted):
    """The whole phrase is one of these words (with fillers): "стоп" yes, "стоп кадр из видео сохрани" no."""
    w = [x for x in words(text) if x not in FILLER]
    return bool(w) and len(w) <= 3 and all(x in wanted for x in w)


def is_stop(text):
    return _only(text, STOP)


def is_bye(text):
    return _only(text, BYE)


def yes_no(text):
    """True / False for a clear yes or no, None for anything else. A phrase with both, or a longer sentence, is
    neither: an action is approved only by a plain yes."""
    w = words(text)
    if not w or len(w) > 4:
        return None
    yes, no = any(x in YES for x in w), any(x in NO or x in STOP for x in w)
    if no:
        return False
    rest = [x for x in w if x not in YES and x not in FILLER]
    return True if yes and not rest else None


def is_echo(heard, spoken):
    """Is it the program's own voice from the speakers? Most of the heard words, in order, are in what it is saying."""
    h, s = words(heard), words(spoken)
    if not h or not s:
        return False
    if len(h) == 1:
        return any(_near(h[0], x) for x in s)
    same = sum(b.size for b in SequenceMatcher(None, h, s, autojunk=False).get_matching_blocks())
    if same / len(h) >= 0.6:
        return True
    a, b = "".join(h), "".join(s)        # words cut differently: compare the letters
    m = sum(x.size for x in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if x.size >= 4)
    return m / len(a) >= 0.7


def finished(text):
    """Does the phrase sound complete? The recognizer writes punctuation: no mark at the end, or a comma, means the
    speaker is still thinking."""
    return bool(re.search(r"[.!?…]\s*$", str(text or ""))) and not str(text).rstrip().endswith("...")


# ── The answer as speech ──
_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|~[\\/]|\.{0,2}/)?(?:[\w.\-]+[\\/])+([\w.\-]+)")
_URL = re.compile(r"https?://(?:www\.)?([^\s/)\]>]+)[^\s)\]>]*")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u20E3]")


def to_speech(md):
    """Markdown as one says it: no code, no tables, no link targets, a path by its last name."""
    t = re.sub(r"<(think|tool_call|function|invoke)\b[\s\S]*?</\1>", " ", str(md or ""))
    t = re.sub(r"(```|~~~)[\s\S]*?(?:\1|$)", "\n", t)
    lines = []
    for line in t.splitlines():
        s = line.strip()
        if not s or s.startswith("|") or re.fullmatch(r"[-*_=\s]{3,}", s):
            continue
        s = re.sub(r"^(?:#{1,6}|>+|[-*+]|\d{1,2}[.)])\s+", "", s)
        s = re.sub(r"^\[[ xX]\]\s*", "", s)
        if s and not re.search(r"[.!?…:;,]$", s):
            s += "."
        lines.append(s)
    t = " ".join(lines)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = _URL.sub(r"\1", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = _PATH.sub(r"\1", t)
    t = re.sub(r"(\*\*|__|~~)(.+?)\1", r"\2", t)
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"\1", t)
    t = _EMOJI.sub(" ", t)
    t = re.sub(r"(?<=[A-Za-zА-Яа-яё\d])[._](?=[A-Za-z])", " ", t)      # config.json, my_file: two words
    t = re.sub(r"\s*(?:->|→|=>)\s*", ", ", t)
    t = re.sub(r"[*_#`|<>{}\[\]\\^~]", " ", t)
    return re.sub(r"\s+", " ", t).replace(" .", ".").replace(" ,", ",").strip(" ,")


class Sentences:
    """Cuts a streamed answer into pieces to say as soon as they are whole. The first piece may end at a comma:
    the voice starts sooner. Code blocks and tool calls written as text are never said."""

    def __init__(self, first=28, size=220):
        self.first, self.size, self.buf, self.said = first, size, "", 0

    def feed(self, piece):
        self.buf += str(piece or "")
        out = []
        while True:
            cut = self._cut()
            if cut is None:
                return out
            part, self.buf = self.buf[:cut], self.buf[cut:]
            out += self._say(part)

    def _say(self, part):
        t = to_speech(part)
        if not words(t):
            return []
        self.said += 1
        return [t]

    def _cut(self):
        b = self.buf
        fence = re.search(r"```|~~~", b)
        tag = re.search(r"<(?:think|tool_call|function|invoke)\b", b)
        for m, end in ((fence, None), (tag, None)):
            if m and m.start() == 0:
                if m is fence:
                    close = b.find(m.group(), 3)
                    return close + 3 if close > 0 else None
                close = re.search(r"</(?:think|tool_call|function|invoke)>", b)
                return close.end() if close else None
        limit = min([m.start() for m in (fence, tag) if m] or [len(b)])
        if limit < len(b):
            return self._sentence(b[:limit]) or limit
        return self._sentence(b)

    def _sentence(self, b):
        m = re.search(r"(?:[.!?…]+[\"»)*_]*(?=\s)|\n)\s*", b)
        if m:
            # "1. ", "т. е.", "v. 2": a point after one or two signs does not end a sentence
            while m and re.search(r"(?:^|[\s(])[^\W_]{1,2}\.\s*$", b[:m.end()]) and "\n" not in m.group():
                m = re.compile(r"(?:[.!?…]+[\"»)*_]*(?=\s)|\n)\s*").search(b, m.end())
            if m:
                return m.end()
        if not self.said:
            m = re.search(r"[,;:—]\s", b[self.first:])
            if m:
                return self.first + m.end()
        if len(b) > self.size:
            at = max(b.rfind(", ", 0, self.size), b.rfind(" ", 0, self.size))
            return at + 1 if at > 40 else self.size
        return None

    def end(self):
        rest, self.buf = self.buf, ""
        rest = re.sub(r"<(?:tool_call|function|invoke|think)\b[\s\S]*$", "", rest)
        out = self._say(rest) if rest.strip() else []
        self.said = 0
        return out


def cyrillic(text):
    ru, en = len(re.findall(r"[а-яё]", text, re.I)), len(re.findall(r"[a-z]", text, re.I))
    return ru >= en * 0.3 and ru > 0


def decide(text, *, names, awake, busy, speaking="", approval=False, barge="any"):
    """What one heard phrase means: (what, the words).

    speaking: what the program is saying right now ("" = silent). busy: a turn runs. awake: it was called, or has
    just answered or got its job, so no name is needed. What: ignore, wake, command, stop, hush (only the voice), sleep, yes, no.
    """
    if not words(text):
        return "ignore", ""
    if speaking and is_echo(text, speaking):
        return "ignore", ""
    called, rest = wake(text, names)
    said = rest if called else text
    if called and not words(rest):
        return "wake", ""
    if approval:
        answer = yes_no(said)
        if answer and speaking:
            return "ignore", ""          # only in silence: over the voice a word is easily misheard
        if answer is not None:
            return ("yes" if answer else "no"), said
    if is_stop(said) and (called or awake or busy or speaking):
        return "stop", said
    if speaking and not called:
        if barge != "any" or _only(text, NODS):
            return "ignore", ""
        if len(words(text)) < 2:
            return "hush", ""            # one word it did not make out: quiet, and listen on
        return "command", said
    if busy and not called and not awake:
        return "ignore", ""              # someone in the room talks while it works
    if is_bye(said) and (called or awake):
        return "sleep", said
    if called or awake:
        return "command", said
    return "ignore", ""

"""What was said and what to say: pure functions, no audio, no models (tests/test_voice.py).

The few fixed words here (stop, yes, no) come from the spoken language's own list plus the English one
(languages.py, phrases.json). They are only for what must work at once and without a model: stopping it and answering
an approval. Everything else is the agent's to understand, whatever the language.
"""
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

from . import languages

_CJK = "\u3005-\u30ff\u3400-\u9fff"           # written without spaces: every sign counts as a word
_MARKS = "\u0300-\u036f\u064b-\u065f\u0900-\u0903\u093a-\u094f\u0962\u0963"      # vowel signs: part of the word, not \\w for Python
_WORD = re.compile(f"[{_CJK}]|(?:[^\\W_{_CJK}]|[{_MARKS}])+(?:'[^\\W_]+)?")
_LATIN = {**dict(zip("абвгдезийклмнопрстуфхыэіґ", "abvgdezijklmnoprstufhyeig")), "ё": "e", "ж": "zh", "ц": "c", "ч": "ch", "ш": "sh",
          "щ": "sch", "ъ": "", "ь": "", "ю": "ju", "я": "ja", "є": "je", "ї": "ji"}


def words(text):
    return _WORD.findall(str(text or "").lower().replace("’", "'"))


def _plain(word):
    """Cyrillic as Latin and no accents: Parakeet writes a short Polish "tak" as "так", a Slovak "áno" as "ano"."""
    latin = "".join(_LATIN.get(c, c) for c in word)
    return unicodedata.normalize("NFC", re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", latin)))


def _sound(word):
    """A name as it sounds: "Jaarwis", "Jarwis" and "Ja wiss" are Jarvis."""
    return re.sub(r"(.)\1+", r"\1", _plain(word).replace("w", "v").replace("z", "s"))


class Lexicon:
    """The fixed words of the spoken language and of English."""

    def __init__(self, lang):
        packs = [languages.pack(lang), languages.pack("en")]
        heard = languages.HEARD.get(lang, {})
        self.stop, self.bye, self.yes, self.nod, self.no = (
            self._set([w for p in packs for w in p[k]] + heard.get(k, [])) for k in ("stop", "bye", "yes", "nod", "no"))
        self.fill = {_plain(w) for p in packs for f in p["fill"] for w in words(f)}
        self.names = [n for p in packs for n in p["names"]]
        self.lead = {tuple(words(w)) for p in packs for w in p["lead"]} - {()}
        self.nod |= self.yes

    @staticmethod
    def _set(phrases):
        return {tuple(_plain(w) for w in words(p)) for p in phrases} - {()}

    def split(self, text, *sets):
        """The text as phrases of these sets, fillers skipped: a list with the index of the set each is from, None when
        anything else is in it."""
        w, out, i = [_plain(x) for x in words(text)], [], 0
        longest = max((len(p) for s in sets for p in s), default=1)
        while i < len(w):
            for n in range(min(longest, len(w) - i), 0, -1):
                part = tuple(w[i:i + n])
                at = next((k for k, s in enumerate(sets) if part in s), None)
                if at is not None:
                    out.append(at)
                    i += n
                    break
            else:
                if w[i] not in self.fill:
                    return None
                i += 1
        return out

    def only(self, text, phrases):
        """The whole text is one of these phrases (up to three, with fillers): "стоп" yes, "стоп кадр сохрани" no."""
        got = self.split(text, phrases)
        return bool(got) and len(got) <= 3


@lru_cache(maxsize=8)
def lexicon(lang="ru"):
    return Lexicon(lang)


def _near(a, b):
    """The same word as heard: "жарвис" is "джарвис"; "сервис" is not."""
    if a == b:
        return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 2:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def wake(text, names, lex=None):
    """(called, the rest): was it called by name in the first words, and what was said besides the name."""
    lex, text = lex or lexicon(), str(text or "")
    said = list(_WORD.finditer(text.lower().replace("’", "'")))
    wanted = [words(n) for n in str(names).split(",") if words(n)]

    def named(i, name, n):
        part = [m.group() for m in said[i:i + n]]
        return len(part) == n and _near(_sound("".join(part)), _sound("".join(name)))
    for i in range(min(6, len(said))):
        for name in wanted:
            # the name itself, or cut in two: "Ja vis, ..."
            n = next((n for n in (len(name), len(name) + 1) if named(i, name, n) and (n == len(name) or len(name) == 1)), 0)
            if n and all(_plain(m.group()) in lex.fill for m in said[:i]):    # else spoken about, not to
                return True, text[said[i + n - 1].end():].lstrip(" ,.!?:;-—…、。，！？،؟।").strip()
    for name in wanted:                  # "Открой браузер, Джарвис": the name closes the sentence
        if len(said) > len(name) and named(len(said) - len(name), name, len(name)):
            head = text[:said[-len(name)].start()].rstrip()
            if head.endswith((",", "、", "，", "،")):
                return True, head.rstrip(" ,、，،").strip()
    return False, text


def is_stop(text, lex=None):
    lex = lex or lexicon()
    return lex.only(text, lex.stop)


def is_bye(text, lex=None):
    lex = lex or lexicon()
    return lex.only(text, lex.bye)


def yes_no(text, lex=None):
    """True / False for a clear yes or no, None for anything else. A phrase with both, or a longer sentence, is
    neither: an action is approved only by a plain yes."""
    lex = lex or lexicon()
    w = [_plain(x) for x in words(text)]
    if not w or len(w) > (4 if not re.search(f"[{_CJK}]", str(text)) else 12):
        return None
    got = lex.split(text, lex.yes, lex.no, lex.stop)
    if got and all(k == 0 for k in got):
        return True
    no = lex.no | lex.stop
    if any(tuple(w[i:i + n]) in no for n in range(1, max(map(len, no)) + 1) for i in range(len(w) - n + 1)):
        return False
    return None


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


def finished(text, lex=None):
    """Does the phrase sound complete? The recognizer writes punctuation: no mark at the end, or a comma, means the
    speaker is still thinking. So does a point after a word that only leads on ("open the file and."): it is written at
    every pause. A wrong guess costs a second of waiting (the idea: Freefall, MIT)."""
    text = str(text or "").rstrip()
    if not re.search(r"[.!?…。！？।؟;]$", text) or text.endswith("..."):
        return False
    if text[-1] not in ".。।":
        return True
    said, lead = words(text), (lex or lexicon()).lead
    return not any(tuple(said[-n:]) in lead for n in range(1, max(map(len, lead), default=0) + 1) if len(said) > n)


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
        if s and not re.search(r"[.!?…:;,。！？、，।؟،]$", s):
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

    END = re.compile(r"(?:[.!?…]+[\"»)*_]*(?=\s)|[。！？।؟]+[」』”)]*|\n)\s*")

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
        m = self.END.search(b)
        if m:
            # "1. ", "т. е.", "v. 2": a point after one or two signs does not end a sentence
            while m and re.search(r"(?:^|[\s(])[^\W_]{1,2}\.\s*$", b[:m.end()]) and "\n" not in m.group():
                m = self.END.search(b, m.end())
            if m:
                return m.end()
        if not self.said:
            dense = re.search(f"[{_CJK}]", b)              # Japanese and Chinese say more in fewer signs
            first = self.first // 3 if dense else self.first
            m = re.search(r"[,;:—]\s|[、，،]", b[first:])
            if m:
                return first + m.end()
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


def decide(text, *, names, awake, busy, speaking="", approval=False, barge="any", lex=None):
    """What one heard phrase means: (what, the words).

    speaking: what the program is saying right now ("" = silent). busy: a turn runs. awake: it was called, or has
    just answered or got its job, so no name is needed. What: ignore, wake, command, stop, hush (only the voice), sleep, yes, no.
    """
    lex = lex or lexicon()
    if not words(text):
        return "ignore", ""
    if speaking and is_echo(text, speaking):
        return "ignore", ""
    called, rest = wake(text, names, lex)
    said = rest if called else text
    if called and not words(rest):
        return "wake", ""
    if approval:
        answer = yes_no(said, lex)
        if answer and speaking:
            return "ignore", ""          # only in silence: over the voice a word is easily misheard
        if answer is not None:
            return ("yes" if answer else "no"), said
    if is_stop(said, lex) and (called or awake or busy or speaking):
        return "stop", said
    if speaking and not called:
        if barge != "any" or lex.only(text, lex.nod):
            return "ignore", ""
        if len(words(text)) < 2:
            return "hush", ""            # one word it did not make out: quiet, and listen on
        return "command", said
    if busy and not called and not awake:
        return "ignore", ""              # someone in the room talks while it works
    if is_bye(said, lex) and (called or awake):
        return "sleep", said
    if called or awake:
        return "command", said
    return "ignore", ""

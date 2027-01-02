"""Text of a web page that nobody can see: in the colour of its background, or without a size.

A page can hold orders for the agent that its reader never sees. What cannot become visible is taken out. What is only
closed now (display:none, opacity:0: a tab, an answer that opens with a click, a part that appears while scrolling) is often
the very text that was asked for: it stays, marked as not shown, so the model can tell it from the page itself.
"""
import re
from contextlib import suppress
from html.parser import HTMLParser

MAX_HTML = 3_000_000          # characters: a longer page is read as it is, parsing it would take seconds
CLOSED, SHOWN = "[not shown on the page: ", "] "
_HINT = re.compile(r"(?i)display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*[0.]+\s*[;\"'}!]|font-size\s*:\s*[01.]|\bcolor\s*[:=]|<[^>]*\shidden\b")
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
# web._DROP takes these out as a whole
_SILENT = frozenset("script style template noscript head nav header footer svg aside form button select iframe dialog".split())
_SELECTOR = re.compile(r"^(?:[a-zA-Z][\w-]*)?(?:[.#][\w-]+)?$")           # p, .note, #x, p.note: the ones that need no tree
_NAMED = {"white": "ffffff", "black": "000000", "transparent": ""}


def _colour(value):
    """(r, g, b); None: see-through; "?": not known."""
    v = re.sub(r"\s*!important$", "", value.strip().lower())
    v = _NAMED.get(v, v)
    if v in ("", "none"):
        return None
    m = re.fullmatch(r"#?([0-9a-f]{6}|[0-9a-f]{3})(?:ff|f)?", v)
    if m:
        h = m.group(1) if len(m.group(1)) == 6 else "".join(c * 2 for c in m.group(1))
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)(?:[\s,/]+([\d.]+)(%?))?\s*\)", v)
    if m:
        seen = 1.0
        with suppress(TypeError, ValueError):
            seen = float(m.group(4)) / (100 if m.group(5) else 1)
        return None if seen == 0 else tuple(int(x) for x in m.groups()[:3]) if seen > 0.9 else "?"
    return "?"


def _style(css):
    """What a list of declarations says about being seen."""
    out = {}
    for part in css.split(";"):
        name, _, value = part.partition(":")
        name, value = name.strip().lower(), value.strip().lower()
        bare = re.sub(r"\s*!important$", "", value)
        if not bare:
            continue
        if name == "display":
            out["closed"] = bare == "none"
        elif name == "visibility":
            out["closed"] = bare in ("hidden", "collapse")
        elif name == "color":
            out["ink"] = _colour(bare)
        elif name == "background-color" or name == "background":
            out["paper"] = _colour(bare)
        elif name == "background-image" and bare != "none":
            out["paper"] = "?"
        elif name == "opacity":
            with suppress(ValueError):
                out["closed"] = float(bare.rstrip("%")) == 0
        elif name == "font-size":
            m = re.fullmatch(r"([\d.]+)(px|pt|r?em|%|)", bare)
            with suppress(ValueError):
                size = float(m.group(1)) * {"px": 1, "pt": 1.33, "em": 16, "rem": 16, "%": 0.16, "": 1}[m.group(2)] if m else 16
                out["tiny"] = size <= 1
    return out


def _sheet(raw):
    """({selector: what it says}, is every background known) of the page's own <style>. Only simple selectors, nothing inside
    @media (it may not apply): a background set there, or by a style sheet from outside, is not known."""
    rules, sure = {}, not re.search(r"(?i)<link\b[^>]*\bstylesheet\b|@import", raw)
    for css in re.findall(r"(?is)<style\b[^>]*>(.*?)</style\s*>", raw)[:20]:
        css = re.sub(r"(?s)/\*.*?\*/", "", css[:200_000])
        plain = re.sub(r"@[^{};]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
        sure = sure and plain.lower().count("background") == css.lower().count("background")
        css = plain
        for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)[:3000]:
            says = _style(body)
            for name in map(str.strip, names.split(",") if says else ()):
                if name and _SELECTOR.match(name):
                    rules.setdefault(name, {}).update(says)
                elif "paper" in says:
                    sure = False
    return rules, sure


class _Reader(HTMLParser):
    """Finds the pieces of the source to cut and the places to mark; the source itself is not written anew."""

    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.rules, self.sure = _sheet(raw)
        self.lines = [0]
        for m in re.finditer("\n", raw):
            self.lines.append(m.end())
        self.stack = [("", {"ink": (0, 0, 0), "paper": (255, 255, 255)})]
        self.edits, self.closed = [], False          # (place, what comes there: a mark, or None = this text goes)

    def at(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def unseen(self, s):
        ink, paper = s.get("ink"), s.get("paper")
        known = self.sure or s.get("both")
        return bool(s.get("tiny") or known and isinstance(ink, tuple) and isinstance(paper, tuple) and
                    max(abs(a - b) for a, b in zip(ink, paper)) <= 8)

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            return
        a = {k: v or "" for k, v in attrs}
        says = {}
        for name in (tag, *("." + c for c in a.get("class", "").split()), *(tag + "." + c for c in a.get("class", "").split()),
                     "#" + a.get("id", ""), tag + "#" + a.get("id", "")):
            says.update(self.rules.get(name, {}))
        if a.get("bgcolor"):
            says["paper"] = _colour(a["bgcolor"])
        if tag == "font" and a.get("color"):
            says["ink"] = _colour(a["color"])
        if "hidden" in a:
            says["closed"] = True
        says.update(_style(a.get("style", "")))
        above = self.stack[-1][1]
        if says.get("paper", 0) is None:            # see-through: what is under it
            says.pop("paper")
        now = {**above, **says, "closed": above.get("closed") or says.get("closed")}
        if "ink" in says or "paper" in says:        # one element that names both needs no knowledge of the rest
            now["both"] = "ink" in says and "paper" in says
        if tag in _SILENT:
            now["silent"] = True
        self.stack.append((tag, now))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if self.closed and not self.stack[-1][1].get("closed"):
            self.closed = False
            self.edits.append((self.at(), SHOWN))

    def handle_data(self, data):
        now = self.stack[-1][1]
        if now.get("silent") or not data.strip():
            return
        start = self.at()
        if self.unseen(now):
            self.edits.append((start, None))
        elif now.get("closed") and not self.closed:
            self.closed = True
            self.edits.append((start, CLOSED))


def drop_hidden(raw):
    """(the page's html without text nobody can see, how many sentences were taken out). What is only closed is marked."""
    if len(raw) > MAX_HTML or not _HINT.search(raw):
        return raw, 0
    reader = _Reader(raw)
    with suppress(Exception):           # a page too broken to parse is read as far as it went
        reader.feed(raw)
        reader.close()
    out, last, cut = [], 0, 0
    for at, mark in reader.edits:
        if at < last:
            continue
        out.append(raw[last:at] + (mark or ""))
        last = at
        if mark is None:
            last = raw.find("<", at)
            last = len(raw) if last < 0 else last
            cut += len(raw[at:last].split()) > 2         # a word or two: the name of an icon, not worth telling
    return "".join(out) + raw[last:] + (SHOWN if reader.closed else ""), cut

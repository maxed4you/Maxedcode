"""Which reasoning levels a model really has, whatever server runs it.

Every server says it in its own way, and a level the model lacks is not harmless: the Qwen4 template raises on "medium",
the Qwen 3.8 one on "high", a cloud answers 400. Asked in this order, the first answer wins:

1. what the server itself said when it refused a level (request_compat keeps it for a week);
2. the model's entry in /v1/models: Basalt, OpenRouter (reasoning.supported_efforts), Claude (capabilities.effort) ...;
3. LM Studio /api/v1/models, Ollama /api/show, llama.cpp /props (chat_template_caps.reasoning_effort_levels);
4. the chat template of /props: the words it compares reasoning_effort with (Strata, older llama.cpp);
5. the model's name, for the clouds that list nothing (OpenAI, Gemini, xAI, DeepSeek) and for bare servers (vLLM).

Levels are the words of the request, from the shallowest: "none" = thinking can be switched off, "on" = it can only be
on or off. None = nobody knows. Stdlib only."""
import re
from contextlib import suppress

ORDER = ("none", "on", "minimal", "low", "medium", "high", "xhigh", "max")
_SAME = {"off": "none", "false": "none", "disabled": "none", "true": "on"}
_WORD = re.compile(r"(?<![\w-])(none|off|minimal|low|medium|high|xhigh|max)(?![\w-])", re.I)

# Only for models whose server does not say it; the first match wins.
_NAMES = [(re.compile(p, re.I), v.split()) for p, v in (
    (r"qwen-?4", "none low high xhigh"),
    (r"qwen-?3\.8-(?:\d+b|flash)", "none low medium xhigh"),
    (r"gpt-oss", "low medium high"),
    (r"muse-glimmer", "low medium high xhigh"),
    (r"gpt-5\.6", "none low medium high xhigh max"),
    (r"gpt-5\.[2-5]-pro", "medium high xhigh"),
    (r"gpt-5\.2-codex|gpt-5\.1-codex-max", "low medium high xhigh"),
    (r"gpt-5\.[2-5]", "none low medium high xhigh"),
    (r"gpt-5\.1-codex", "low medium high"),
    (r"gpt-5\.1", "none low medium high"),
    (r"gpt-5(?![.\d])", "minimal low medium high"),
    (r"^o\d(?![\d.])", "low medium high"),
    (r"gemini-3\.1-flash-lite(?!-image)|gemini-3-flash", "none minimal low medium high"),
    (r"gemini-3\.[56]-flash", "minimal low medium high"),
    (r"gemini-3\.(?:1-pro|[78]-)", "low medium high"),
    (r"grok-4\.[67]", "low medium high xhigh"),
    (r"grok-4\.5", "low medium high"),
    (r"grok-4\.3", "none low medium high"),
    (r"deepseek-v4\.1", "none low high max"),
)]


def clean(raw):
    """A server's list as our words, in order and without repeats; None when it holds no level."""
    out = []
    for x in raw if isinstance(raw, (list, tuple)) else ():
        if not isinstance(x, (str, bool, int)):
            continue
        word = str(x).strip().lower()
        word = _SAME.get(word, word)
        # a short word is a level, a longer string is prose
        if word and len(word) <= 12 and re.fullmatch(r"[a-z0-9_-]+", word) and word not in out:
            out.append(word)
    if len(out) > 2 and "on" in out:        # "on" next to real levels says nothing more
        out.remove("on")
    return [x for x in ORDER if x in out] + [x for x in out if x not in ORDER] or None


def _dig(d, *path):
    for k in path:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def _plus_off(levels, off):
    return clean(["none", *levels]) if levels and off else levels


def from_entry(m):
    """The levels one entry of a model list names, or None."""
    for path in (("supported_reasoning_efforts",), ("reasoning_efforts",), ("supported_reasoning_levels",), ("efforts",),
                 ("reasoning", "supported_efforts"), ("reasoning", "allowed_options"),
                 ("capabilities", "reasoning", "allowed_options"), ("thinking", "values")):
        levels = clean(_dig(m, *path))
        if levels:
            return levels
    effort = _dig(m, "capabilities", "effort")
    if isinstance(effort, dict):            # Claude: {"supported": true, "low": {"supported": true}, ...}
        levels = clean([k for k in ORDER if _dig(effort, k, "supported") is True])
        return _plus_off(levels, _dig(m, "capabilities", "thinking", "types", "disabled", "supported") is True)
    return None


_VAR = r"\b\w*effort\b"        # the field, or the variable a template puts it in ("resolved_reasoning_effort")
_LIST = re.compile(_VAR + r"\s+(?:not\s+)?in\s+(?:[(\[]([^)\]]*)[)\]](?:\s+else\s+['\"](\w+)['\"])?|(\w+))")
_EQUAL = re.compile(_VAR + r"""\s*[!=]=\s*(['"])(.*?)\1""")
_PAIR = re.compile(r"""(['"])([^'"]+)\1\s*:\s*([^,}]+)""")
_PLAIN = ("high", "low", "max", "medium", "xhigh", "minimal", "none")     # which of several names of one level is shown


def _map_words(body):
    """The keys of a template's level map, one per value: DeepSeek takes seven words for three levels."""
    by_value = {}
    for _, word, value in _PAIR.findall(body):
        by_value.setdefault(value.strip(), []).append(word)
    return [min(ws, key=lambda w: _PLAIN.index(w) if w in _PLAIN else 99) for ws in by_value.values()]


def from_template(text):
    """The levels a chat template (jinja) tells apart, or None when it takes any word.

    The words are read from its own comparisons with reasoning_effort: a list (`in ('low', 'high')`), the keys of a
    map, an equality. A template that only knows enable_thinking is on / off; one without a word about thinking is off."""
    text = re.sub(r"\{#.*?#\}", "", str(text or ""), flags=re.S)
    if not text.strip():
        return None
    maps = {m.group(1): m.group(2) for m in re.finditer(r"(\w+)\s*=\s*\{([^{}]*)\}", text)}
    words = [m.group(2) for m in _EQUAL.finditer(text)]
    for m in _LIST.finditer(text):
        if m.group(1) is not None:
            words += [w for _, w in re.findall(r"""(['"])(.*?)\1""", m.group(1))] + [m.group(2) or ""]
        else:
            words += _map_words(maps.get(m.group(3), ""))
    levels = clean([w for w in words if _SAME.get(w.lower(), w.lower()) in ORDER])
    switch = bool(re.search(r"\benable_thinking\b", text))
    if levels and levels != ["none"]:
        return _plus_off(levels, switch)
    if re.search(r"\breasoning_effort\b", text):
        return None                         # any word goes into the prompt as it is (gpt-oss): the name may know
    if switch:
        return ["none", "on"]
    return None if re.search(r"think|reason", text, re.I) else ["none"]


def from_name(model):
    name = str(model or "").replace("\\", "/").rsplit("/", 1)[-1]
    return next((list(levels) for rx, levels in _NAMES if rx.search(name)), None)


def from_error(text, sent=""):
    """The levels a refusal names ("Supported values are: 'low', 'medium' and 'high'"), or None when it is about
    something else. Whether thinking can be off is only known when that was the level refused."""
    text = str(text or "")
    if not re.search(r"effort|thinking.level", text, re.I):
        return None
    sent = _SAME.get(str(sent).lower(), str(sent).lower())
    found = {_SAME.get(w.lower(), w.lower()) for w in _WORD.findall(text)} - {sent}
    if len(found - {"none"}) < 2:
        return None
    return clean([*found, *([] if sent == "none" else ["none"])])


def _entry(data, model):
    items = data.get("data", data.get("models")) if isinstance(data, dict) else None
    items = [m for m in items if isinstance(m, dict)] if isinstance(items, list) else []

    def names(m):
        return [str(m.get(k) or "") for k in ("id", "key", "name", "model")] + \
               [str(_dig(x, "id") or "") for x in m.get("loaded_instances") or () if isinstance(x, dict)]
    hit = next((m for m in items if model and str(model) in names(m)), None)
    # one model served under another name is that model; in a list of many the first one is a stranger
    return hit or (items[0] if items and (len(items) == 1 or not model) else {})


def detect(base, key="", model="", kind="", props=None, timeout=3):
    """The levels of `model` on the server at `base` (see the module text), or None."""
    from . import request_compat, servers
    told = clean(request_compat.learned(base, model).get("_efforts"))
    if told:
        return told
    cloud = kind in servers.CLOUD_KINDS or bool(servers.cloud_kind(base))
    if cloud or not servers.port_down(base):
        levels = _ask(servers, base, key, model, kind, props, timeout, cloud)
        if levels:
            return levels
    return from_name(model)


def _ask(servers, base, key, model, kind, props, timeout, cloud):
    root = servers.root(base)
    if kind == "ollama" and model:
        with suppress(Exception):
            return from_entry(servers.http(root + "/api/show", key, {"model": model}, timeout))
        return None
    if kind == "lmstudio":
        return from_entry(_entry(servers.get(root + "/api/v1/models", key, timeout), model))
    url = str(base).rstrip("/") + "/models" + ("?limit=1000" if servers.cloud_kind(base) == "anthropic" else "")
    levels = from_entry(_entry(servers.get(url, key, timeout), model))
    if levels or cloud:
        return levels
    props = servers.get(root + "/props", key, timeout) if props is None else props
    template = str(_dig(props, "chat_template") or "")
    levels = clean(_dig(props, "chat_template_caps", "reasoning_effort_levels"))
    return _plus_off(levels, "enable_thinking" in template) or from_template(template)


def fit(effort, levels):
    """The level of `levels` closest to the wanted one: itself, else the next deeper, else the deepest there is."""
    if not levels or effort in levels or effort not in ORDER:
        return effort
    if effort == "none":
        return levels[0]                    # this model always thinks: its shallowest level
    ranks = [x for x in ORDER if x in levels and x != "none"]
    deeper = [x for x in ranks if x == "on" or ORDER.index(x) > ORDER.index(effort)]
    return deeper[0] if deeper else ranks[-1] if ranks else levels[-1]

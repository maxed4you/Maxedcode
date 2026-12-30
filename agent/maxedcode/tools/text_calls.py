"""Tool calls a server left in the reply text, in the format of the model's own chat template.

Known formats: `<tool_call><function=..><parameter=..>` (Qwen, Nemotron, LFM), JSON in `<tool_call>` (Hermes), `<arg_key>`
pairs (GLM), `<invoke name=..>` with any prefix (Claude style, MiniMax, Muse, DeepSeek DSML), `[TOOL_CALLS]` (Mistral),
DeepSeek V3, Kimi, Gemma and gpt-oss markers.

What runs here writes files and runs commands, so reading is strict where a mistake would act:
* a call shown in a code block or in `code` is an example, unless the reply is nothing but that block;
* a parameter ends at the closing tag that the next parameter or the end of the call follows, so a file that itself
  contains `</parameter>` is not cut there; when it cannot be told where the text ends, there is no call and the model
  is asked again;
* a value keeps the type of the tool's schema: the text of a .json file stays text;
* a format without its own `<tool_call>` tag counts only for a tool the model was offered.
Stdlib only."""
import json
import re
from contextlib import suppress

_NS = r"(?:[\w-]+:|[|｜]DSML[|｜]\s?)?"
_TOKEN = re.compile(
    r"(?P<fence>^[ \t]{0,3}(?:`{3,}|~{3,}))"
    r"|(?P<code>(?<!`)`[^`\n]+`(?!`))"
    r"|(?P<qwen>(?:<tool_call>\s*)?<function=\s*(?P<qname>[^>\s]+)\s*>)"
    r"|(?P<glm><tool_call>\s*(?P<gname>[\w.:-]+)\s*(?=<arg_key>|</tool_call>))"
    r"|(?P<json><tool_call>\s*(?=[\[{]))"
    rf"|(?P<invoke><{_NS}invoke\s+name=[\"'](?P<iname>[^\"'>]+)[\"'][^>]*>)"
    r"|(?P<mistral>\[TOOL_CALLS\]\s*)"
    r"|(?P<deepseek><｜tool▁call▁begin｜>\s*)"
    r"|(?P<kimi><\|tool_call_begin\|>\s*)"
    r"|(?P<gemma><\|tool_call>\s*call:(?P<mname>[\w.:-]+)\s*(?=\{))"
    r"|(?P<harmony>functions\.(?P<hname>[\w-]+)[^{}\n`]{0,80}<\|message\|>\s*(?=\{))", re.M)
_ANY = re.compile(rf"<tool_call\b|<function=|</function>|<parameter=|<{_NS}invoke\s+name=|\[TOOL_CALLS\]|<｜tool▁call"
                  r"|<\|tool_call|<arg_key>|functions\.[\w-]+[^{}\n`]{0,80}<\|message\|>", re.I)
_WRAPPER = re.compile(rf"</?{_NS}(?:function_calls|tool_calls|calls)>|</?tool_call>|<｜tool▁calls▁(?:begin|end)｜>|\[/TOOL_CALLS\]"
                      r"|<\|tool_calls_section_(?:begin|end)\|>|<\|call\|>|<\|start\|>assistant|<\|channel\|>commentary(?: to=)?")
_CLOSING = re.compile(rf"</{_NS}(?:parameter|function|invoke)>")
_LONE_FENCE = re.compile(r"^(`{3,}|~{3,})[\w-]*[ \t]*\n(.*)\n[ \t]*\1$", re.S)
_THINK = re.compile(r"<think>.*?(?:</think>|$)", re.S)
_WS = re.compile(r"\s*")

_QWEN = (re.compile(r"<parameter=\s*(?P<key>[^>\s]+)\s*>"), re.compile(r"</parameter>"),
         re.compile(r"</function>\s*(?:</tool_call>)?"))
_INVOKE = (re.compile(rf"<{_NS}parameter\s+name=[\"'](?P<key>[^\"'>]+)[\"'](?:\s+string=[\"'](?P<str>\w+)[\"'])?[^>]*>"),
           re.compile(rf"</{_NS}parameter>"), re.compile(rf"</{_NS}invoke>"))
_GLM = (re.compile(r"<arg_key>\s*(?P<key>[^<]+?)\s*</arg_key>\s*<arg_value>"), re.compile(r"</arg_value>"),
        re.compile(r"</tool_call>"))
_JSON = json.JSONDecoder(strict=False)


def _skip(text, pos):
    return _WS.match(text, pos).end()


def code_spans(text):
    """(start, end) of the code blocks and `code` of a text, but not of those inside a tool call."""
    return [(a, b) for kind, a, b, _ in _walk(text, {}, None) if kind == "code"]


def outside_code(text):
    """The text without its code: what is left is said, not shown."""
    out, pos = [], 0
    for a, b in code_spans(text):
        out.append(text[pos:a])
        pos = b
    return "".join([*out, text[pos:]])


def has_markup(text):
    """The text (outside its code) carries marks of a tool call, read or not."""
    return bool(text and _ANY.search(text) and _ANY.search(outside_code(text)))


def _types(schemas, tool, key):
    """The JSON types the tool's schema gives a parameter, or None when it does not say."""
    prop = (schemas.get(tool) or {}).get(key)
    kind = prop.get("type") if isinstance(prop, dict) else None
    return {kind} if isinstance(kind, str) else set(kind) if isinstance(kind, list) else None


def typed(value, types=None):
    """A parameter's text as the value the schema wants; without a schema JSON-looking text is the JSON it is."""
    if types and types <= {"string", "null"}:
        return value
    if types or value.strip()[:1] in ("{", "[") or value.strip() in ("true", "false", "null"):
        with suppress(ValueError):
            return json.loads(value, strict=False)
    return value


def _value_end(text, start, tags, keys, seen):
    """(end of the value, end of its closing tag), or None: the closing tag after which the call goes on."""
    open_, close, end = tags
    both = re.compile(f"(?P<o>{re.sub('[?]P<[a-z]+>', '?:', open_.pattern)})|(?P<c>{close.pattern})")
    for nested in (True, False):        # a file about this very format pairs its tags; a stray opening one does not
        depth = 0
        for m in both.finditer(text, start):
            if m.group("o"):
                depth += nested
            elif depth:
                depth -= 1
            else:
                at = _skip(text, m.end())
                nxt = open_.match(text, at)
                if end.match(text, at) or nxt and nxt["key"] not in seen and (not keys or nxt["key"] in keys):
                    return m.start(), m.end()
    return None


def _tagged(text, pos, tags, tool, schemas, trim):
    """The parameters from `pos` to the end of the call: (args, end), or None when they cannot be read safely."""
    open_, _, end = tags
    args, keys = {}, schemas.get(tool) or {}
    while True:
        pos = _skip(text, pos)
        done = end.match(text, pos)
        if done:
            return args, done.end()
        m = open_.match(text, pos)
        found = m and _value_end(text, m.end(), tags, keys, {*args, m["key"]})
        if not found:
            return None
        value = text[m.end():found[0]]
        if trim:                        # the template puts the value on lines of its own
            value = re.sub(r"\A\r?\n|\r?\n\Z", "", value)
        types = {"string"} if m.groupdict().get("str") == "true" else _types(schemas, tool, m["key"])
        args[m["key"]] = typed(value, types)
        pos = found[1]


def _object(text, pos):
    """(value, end) of the JSON at pos, or None."""
    with suppress(ValueError):
        return _JSON.raw_decode(text, _skip(text, pos))
    return None


def _named(obj):
    """{"name", "arguments"|"parameters"} or {"function": {...}} -> (name, args); None for other JSON."""
    if not isinstance(obj, dict):
        return None
    if isinstance(obj.get("function"), dict):
        obj = obj["function"]
    name, args = obj.get("name"), obj.get("arguments", obj.get("parameters", {}))
    if isinstance(args, str):
        from ..util import repair_json
        args = repair_json(args) if args.strip() else {}
    return (name, args) if isinstance(name, str) and name and isinstance(args, dict) else None


def _named_list(obj):
    found = [_named(x) for x in (obj if isinstance(obj, list) else [obj])]
    return found if found and all(found) else None


def _hermes(text, pos):
    """JSON in <tool_call>: ([(name, args)], end). Broken JSON is repaired only when its text values are whole."""
    from .tool_validation import _ends_inside_string
    from ..util import repair_json
    got = _object(text, pos)
    if got:
        calls, end = _named_list(got[0]), got[1]
    else:
        end = text.find("</tool_call>", pos)
        raw = text[pos:end if end >= 0 else len(text)].strip()
        end = end if end >= 0 else len(text)
        calls = None if not raw.endswith("}") or _ends_inside_string(raw) else _named_list(repair_json(raw))
    close = re.compile(r"\s*</tool_call>").match(text, end)
    return (calls, close.end() if close else end) if calls else None


def _json_after(text, m, end=None):
    """A call written as a name (group "n") and a JSON object after it."""
    got = m and _object(text, m.end())
    if not got or not isinstance(got[0], dict):
        return None
    tail = end and re.compile(end).match(text, got[1])
    return [(m["n"], got[0])], tail.end() if tail else got[1]


def _mistral(text, pos):
    got = _object(text, pos) if text[pos:pos + 1] in ("[", "{") else None
    if got:
        calls = _named_list(got[0])
        return (calls, got[1]) if calls else None
    return _json_after(text, re.compile(r"(?P<n>[\w.-]+)\s*(?:\[CALL_ID\]\s*[\w-]+\s*)?(?:\[ARGS\])?\s*(?=\{)").match(text, pos))


def _deepseek(text, pos):
    m = re.compile(r"(?:function\s*<｜tool▁sep｜>\s*)?(?P<n>[\w.-]+)\s*(?:<｜tool▁sep｜>)?\s*(?:```(?:json)?\s*)?(?=\{)").match(text, pos)
    return _json_after(text, m, r"\s*(?:```)?\s*<｜tool▁call▁end｜>")


def _kimi(text, pos):
    m = re.compile(r"(?P<n>[\w.-]+)(?::\d+)?\s*<\|tool_call_argument_begin\|>\s*(?=\{)").match(text, pos)
    return _json_after(text, m, r"\s*<\|tool_call_end\|>")


def _gemma_value(text, pos):
    """Gemma's own notation: {key:<|"|>text<|"|>,n:1}; -> (value, end), ValueError when it is something else."""
    quote = '<|"|>'
    pos = _skip(text, pos)
    if text.startswith(quote, pos):
        end = text.index(quote, pos + len(quote))
        return text[pos + len(quote):end], end + len(quote)
    if text[pos:pos + 1] in ("{", "["):
        close = "}" if text[pos] == "{" else "]"
        out, pos = ({} if close == "}" else []), _skip(text, pos + 1)
        while not text.startswith(close, pos):
            if close == "}":
                if text.startswith(quote, pos):
                    key, pos = _gemma_value(text, pos)
                else:
                    m = re.compile(r"[\w.$-]+").match(text, pos)
                    if not m:
                        raise ValueError(pos)
                    key, pos = m.group(), m.end()
                pos = text.index(":", pos) + 1 if text.startswith(":", _skip(text, pos)) else len(text) + 1
                out[key], pos = _gemma_value(text, pos)
            else:
                value, pos = _gemma_value(text, pos)
                out.append(value)
            pos = _skip(text, pos)
            if text.startswith(",", pos):
                pos = _skip(text, pos + 1)
            elif not text.startswith(close, pos):
                raise ValueError(pos)
        return out, pos + 1
    m = re.compile(r"true|false|null|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?").match(text, pos)
    if not m:
        raise ValueError(pos)
    return json.loads(m.group()), m.end()


def _gemma(text, pos, name):
    with suppress(ValueError, RecursionError):
        args, end = _gemma_value(text, pos)
        tail = re.compile(r"\s*<tool_call\|>").match(text, end)
        return [(name, args)], tail.end() if tail else end
    return None


def _walk(text, schemas, names):
    """The text's parts in order: ("code", start, end, None), ("call", start, end, [(name, args)]) and, for marks of
    a call that could not be read, ("broken", start, end, None). names: the offered tools (None = nobody said)."""
    pos = 0
    while True:
        m = _TOKEN.search(text, pos)
        if not m:
            return
        kind, start, pos = m.lastgroup, m.start(), m.end()
        kind = next(k for k in ("fence", "code", "qwen", "glm", "json", "invoke", "mistral", "deepseek", "kimi", "gemma", "harmony") if m[k])
        if kind == "fence":
            mark = m["fence"].strip()
            close = re.compile(rf"^[ \t]{{0,3}}{re.escape(mark[0])}{{{len(mark)},}}[ \t]*$", re.M).search(text, pos)
            pos = close.end() if close else len(text)
        if kind in ("fence", "code"):
            yield "code", start, pos, None
            continue
        own = text.startswith("<tool_call>", start)        # the mark says it is a call; the others need a known tool
        if kind in ("qwen", "glm", "invoke"):
            name = m["qname"] or m["gname"] or m["iname"]
            tool = _offered(name, names)
            got = _tagged(text, pos, {"qwen": _QWEN, "glm": _GLM, "invoke": _INVOKE}[kind], tool, schemas, kind == "qwen")
            got = got and ([(tool, got[0])], got[1])
        elif kind == "json":
            got = _hermes(text, pos)
        elif kind == "gemma":
            got = _gemma(text, pos, m["mname"])
        elif kind == "harmony":
            obj = _object(text, pos)
            got = obj and isinstance(obj[0], dict) and ([(m["hname"], obj[0])], obj[1])
        else:
            got = {"mistral": _mistral, "deepseek": _deepseek, "kimi": _kimi}[kind](text, pos)
        calls = got and [(_offered(n, names), a) for n, a in got[0]]
        if not calls or not own and not all(n in (names or ()) for n, _ in calls):
            yield "broken", start, pos, None
            continue
        pos = got[1]
        yield "call", start, pos, calls


def _offered(name, names):
    """The offered tool behind a name with a namespace ("functions.read_file", "tools.read_file:0")."""
    if names and name not in names:
        short = re.sub(r":\d+$", "", name).rsplit(".", 1)[-1]
        return short if short in names else name
    return name


def _read(text, schemas, names):
    """(calls, text without them) of one text; no calls when a file's text may have been cut at a quoted tag."""
    calls, rest, pos = [], [], 0
    for kind, start, end, found in _walk(text, schemas, names):
        if kind == "call":
            calls += found
            rest.append(text[pos:start])
            pos = end
    if not calls:
        return [], text
    rest.append(text[pos:])
    for part in rest[1:]:
        # closing tags with other text before them, after a call has ended: that call's value was longer than read
        last = list(_CLOSING.finditer(part))
        if last and _WRAPPER.sub("", _CLOSING.sub("", part[:last[-1].start()])).strip() and not _ANY.search(part[:last[0].start()]):
            return [], text
    return calls, _WRAPPER.sub("", "".join(rest)).strip()


def read(text, specs=None, canonical=None):
    """Calls in a reply -> ([(name, args)], the text without them). specs: the tools the model was offered;
    canonical(name) -> the offered name behind a near miss ("Read" -> read_file)."""
    if not text or not _ANY.search(text):
        return [], text or ""
    functions = [s.get("function", {}) for s in specs or []]
    schemas = {f.get("name"): (f.get("parameters") or {}).get("properties") or {} for f in functions}
    names = set(schemas) or None
    if canonical and names:
        for name in {m[k] for m in _TOKEN.finditer(text) for k in ("qname", "gname", "iname", "mname", "hname") if m[k]} - names:
            real = canonical(_offered(name, names))
            if real in schemas:
                schemas[name] = schemas[real]
                names = names | {name}
    said = _THINK.sub("", text)
    for part in ((said, text) if said.strip() and said != text else (text,)):
        calls, rest = _read(part, schemas, names)
        lone = None if calls else _LONE_FENCE.match(part.strip())
        if lone:                                # nothing but one block: the call itself, wrapped
            calls, rest = _read(lone.group(2), schemas, names)
        if calls:
            return calls, rest if part is text else "".join(t.group() for t in _THINK.finditer(text)) + rest
        if part is said and said != text:
            break                               # it answered: a call it only thought about does not run
    return [], text

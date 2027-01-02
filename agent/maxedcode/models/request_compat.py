"""What a model server takes in a request: every client goes through adapt_client(), so a step, a summary, a subagent,
/btw and /cloud all send the same accepted fields.

* a known cloud (servers.CLOUD) gets the request in its own shape at once (_shape): no local-server fields, no sampling
  for models that refuse it, the marks it wants back in the history;
* a field a server refuses by name (400 / 422) is left out and remembered per server and model, for later runs too
  (the window starts a new process every turn and learned it again each time).

A generic HTTP 400 is not evidence that sampling or cache parameters are unsupported: only an error that describes an
unsupported or unexpected field counts, or a bare "Bad Request" with nothing else in it. Prompt-cache affinity is never
dropped because a tool-history request is malformed.
"""
import json
import re
import time
from contextlib import suppress

from . import efforts, servers, warmup
from ..settings import config

_REJECTION = re.compile(
    r"unrecognized|unknown (?:request )?(?:argument|parameter|field|name)|unsupported|unexpected|"
    r"extra[_ ]forbidden|extra (?:field|inputs)|additional propert|not permitted|not allowed|cannot find field|"
    r"does not support|(?:is|are|argument) not supported|invalid (?:parameter|value)|cannot both|deprecated|only the default",
    re.IGNORECASE,
)
# Some cloud gateways answer a rejected field with a bare "Bad Request" and no field name
# (NVIDIA NIM: min_p -> {"message": "Bad Request"}). The generation extras are tried without first.
# The whole text, not a part of it: the SDK starts the text of every 400 with "Error code: 400".
_OPAQUE_400 = re.compile(r"^\W*(?:error code:\s*4\d\d\W*)?(?:\{\W*(?:'error'\W*)?'?message'?\W*)?(?:bad request|unprocessable entity)?"
                         r"[^a-z]*(?:'?(?:type|code|param|status|object)'?\W*(?:bad_request\w*|invalid_request_error|error|none|null|\d+)?\W*)*$",
                         re.IGNORECASE)
_UNKNOWN_FIELD = re.compile(r"unrecognized|unknown|unsupported|unexpected|extra|not permitted|not supported|bad request|cannot find", re.I)
_SAMPLING_FIELDS = {"temperature", "top_p", "presence_penalty", "frequency_penalty"}
_KNOWN_FIELDS = {
    "cache_prompt", "promptCacheKey", "prompt_cache_key", "strata_prefix",
    "top_k", "min_p", "reasoning_effort", "reasoning_budget_tokens",
    "chat_template_kwargs", "stream_options", *_SAMPLING_FIELDS,
}
_GENERATION_FIELDS = {
    "top_k", "min_p", "reasoning_effort", "reasoning_budget_tokens", "chat_template_kwargs",
}


def unsupported_optional_fields(message, candidates):
    """Return only explicitly rejected fields, or None if the error isn't a parameter rejection.

    Some OpenAI-compatible servers emit a generic "unsupported parameter" error without naming
    the field. In that case remove generation/sampling extras first, preserving cache controls.
    """
    message = str(message or "")
    if not (_REJECTION.search(message) or _OPAQUE_400.search(message)):
        return None
    candidate_names = {str(name).lower(): str(name) for name in candidates}
    named = set()
    lowered = message.lower()
    for field in _KNOWN_FIELDS:
        canonical = candidate_names.get(field.lower())
        # xAI answers in camelCase: "Argument not supported on this model: presencePenalty"
        names = "|".join({re.escape(field.lower()), re.escape(field.lower().replace("_", ""))})
        if canonical and re.search(r"(?<![a-z0-9_])(?:" + names + r")(?![a-z0-9_])", lowered):
            named.add(canonical)
    if named:
        return named
    # Generic compatibility errors should not evict the cache affinity/prefix parameters.
    fallback = {candidate_names[field.lower()] for field in _GENERATION_FIELDS
                if field.lower() in candidate_names}
    return fallback or None


# ---------- one client for every request ----------

# fields of local servers: a cloud refuses them or, at best, ignores them
_LOCAL_FIELDS = ("reasoning_budget_tokens", "chat_template_kwargs", "cache_prompt", "promptCacheKey", "strata_prefix", "top_k", "min_p")
_TAKES = {"openrouter": {"top_k", "min_p"}, "together": {"top_k", "min_p", "chat_template_kwargs"}, "nvidia": {"chat_template_kwargs"}}
_OPENAI_REASONING = re.compile(r"^(?:o\d|gpt-(?:[5-9]|\d\d))", re.I)
NO_SIGNATURE = "skip_thought_signature_validator"     # Gemini: a call it did not write (another model's, an older chat's)
LEARNED_DAYS = 7                                      # a provider may take the field one day
_LEARNED = {}                                         # "base|model" -> {field: None (leave out) | value to send}


def _file():
    return config.HOME / "request_fields.json"


def learned(base, model):
    """{field: None | value} this server refused for this model, from this run or an earlier one."""
    key = f"{base}|{model}"
    if key not in _LEARNED:
        old = config.load_json(_file()).get(key)
        fresh = isinstance(old, dict) and isinstance(old.get("fields"), dict) and \
            isinstance(old.get("ts"), (int, float)) and time.time() - old["ts"] < LEARNED_DAYS * 86400
        _LEARNED[key] = dict(old["fields"]) if fresh else {}
    return _LEARNED[key]


def _learn(base, model, fields):
    learned(base, model).update(fields)
    with suppress(OSError, TypeError, ValueError):
        data = config.load_json(_file())
        data[f"{base}|{model}"] = {"ts": time.time(), "fields": learned(base, model)}
        _file().parent.mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _signed(messages):
    """Gemini 3+ wants the first call of every tool step back with the thought signature it came with, a 400 without."""
    out = []
    for m in messages:
        calls = m.get("tool_calls") if isinstance(m, dict) else None
        if calls and not ((calls[0].get("extra_content") or {}).get("google") or {}).get("thought_signature"):
            m = {**m, "tool_calls": [{**calls[0], "extra_content": {"google": {"thought_signature": NO_SIGNATURE}}}, *calls[1:]]}
        out.append(m)
    return out


def _unsigned(messages):
    return [{**m, "tool_calls": [{k: v for k, v in c.items() if k != "extra_content"} for c in m["tool_calls"]]}
            if isinstance(m, dict) and any("extra_content" in c for c in m.get("tool_calls") or []) else m for m in messages]


# these refuse the model's own reasoning in the history (Groq, Mistral: 400 / 422) or have no place for it
_NO_REASONING_BACK = {"openai", "anthropic", "gemini", "mistral", "groq", "xai", "cerebras"}


def _shape(kw, kind):
    """The request as this cloud takes it. kind "" (a local or unknown server): as it is."""
    if not kind:
        return kw
    kw, model = dict(kw), str(kw.get("model") or "")
    body = {k: v for k, v in (kw.get("extra_body") or {}).items() if k not in _LOCAL_FIELDS or k in _TAKES.get(kind, ())}
    kw["extra_body"] = body
    for k in ("presence_penalty", "frequency_penalty"):       # 0 is the default everywhere; xAI refuses the field itself
        if not kw.get(k):
            kw.pop(k, None)
    if kind == "anthropic" or kind == "openai" and _OPENAI_REASONING.match(model):
        for k in _SAMPLING_FIELDS:                            # a 400 for anything but the default
            kw.pop(k, None)
    if kind == "openai" and "max_tokens" in kw:               # deprecated, refused by the reasoning models
        kw["max_completion_tokens"] = kw.pop("max_tokens")
    if "messages" in kw:
        kw["messages"] = _signed(kw["messages"]) if kind == "gemini" else _unsigned(kw["messages"])
        if kind in _NO_REASONING_BACK:
            kw["messages"] = [{k: v for k, v in m.items() if k != "reasoning_content"} if isinstance(m, dict) else m
                              for m in kw["messages"]]
        if kind == "deepseek":      # thinking mode wants reasoning_content with every message once tools are used
            kw["messages"] = [{**m, "reasoning_content": m.get("reasoning_content") or ""}
                              if isinstance(m, dict) and m.get("role") == "assistant" else m for m in kw["messages"]]
    if not kw.get("tools"):
        kw.pop("tools", None)                                 # an empty list is refused by most of them
    return kw


def _without(kw, fields):
    if not fields:
        return kw
    kw = {**kw, "extra_body": dict(kw.get("extra_body") or {})}
    for k, v in fields.items():
        for where in (kw, kw["extra_body"]):
            if k in where:
                if v is None:
                    del where[k]
                else:
                    where[k] = v
    return kw


def _fitted(kw, levels):
    """The request with a reasoning level the model has, when a refusal named the levels (efforts.from_error)."""
    if not levels:
        return kw
    kw, body = dict(kw), dict(kw.get("extra_body") or {})
    if "extra_body" in kw:
        kw["extra_body"] = body
    for where in (kw, body):
        sent = where.get("reasoning_effort")
        if not sent or sent in levels:
            continue
        where["reasoning_effort"] = efforts.fit(sent, levels)
        if sent == "none":                      # thinking cannot be off here: the switch goes with the level
            body.pop("chat_template_kwargs", None)
    return kw


def refused(exc, kw):
    """{field: None | value} for the fields of this request a 400 / 422 refuses, {} when it is about something else."""
    text = str(exc)
    with suppress(TypeError, ValueError):       # the SDK keeps only a text "message" in str(): the names are in the body
        body = getattr(exc, "body", None)
        text += "\n" + (json.dumps(body, ensure_ascii=False)[:4000] if body else "")
    sent = set(kw) | set(kw.get("extra_body") or {})
    if re.search(r"reasoning_effort", text) and re.search(r"""reasoning_effort\W+(?:to|=|:)\s*\W?none\b""", text) \
            and (kw.get("extra_body") or {}).get("reasoning_effort", kw.get("reasoning_effort")) != "none":
        # OpenAI: "Function tools with reasoning_effort are not supported ... set reasoning_effort to 'none'": left
        # out, the model's default level is refused the same way
        return {"reasoning_effort": "none"}
    fields = set(unsupported_optional_fields(text, sent & _KNOWN_FIELDS) or ())
    if not _UNKNOWN_FIELD.search(text):         # "the thinking budget is too big": the caller halves it, the field stays
        fields.discard("reasoning_budget_tokens")
    return {k: None for k in fields}


def adapt_client(client, base=None, waits=True):
    """The client with a create() that sends what the server takes (see the module text). base: another server than
    the agent's own (/cloud). waits: a server that was just started is let finish reading the instructions (warmup)."""
    try:
        completions = client.chat.completions
        send = completions.create
    except AttributeError:
        return client

    async def create(**kw):
        url = base or config.BASE_URL
        kind = servers.cloud_kind(url) or ("" if base else config.SERVER_KIND if config.SERVER_KIND in servers.CLOUD_KINDS else "")
        kw = _shape(kw, kind)
        model = kw.get("model")
        if waits and not base:
            await warmup.ready(url)
        for _ in range(8):
            now = _fitted(_without(kw, learned(url, model)), learned(url, model).get("_efforts"))
            try:
                return await send(**now)
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                asked = (now.get("extra_body") or {}).get("reasoning_effort", now.get("reasoning_effort"))
                # older llama.cpp answers 500 when the chat template raises on a level
                levels = efforts.from_error(f"{exc} {getattr(exc, 'body', '') or ''}", asked) if asked and status in (400, 422, 500) else None
                if levels and asked not in levels and learned(url, model).get("_efforts") != levels:
                    _learn(url, model, {"_efforts": levels})
                    if not base:
                        config.detect_server_efforts()      # the menus and the next steps use them at once
                    continue
                if status not in (400, 422):
                    raise
                sent = set(now) | set(now.get("extra_body") or {})
                new = {k: v for k, v in refused(exc, now).items() if k in sent}
                if not new:
                    raise
                _learn(url, model, new)
        return await send(**_fitted(_without(kw, learned(url, model)), learned(url, model).get("_efforts")))

    with suppress(AttributeError, TypeError):
        completions.create = create
    return client

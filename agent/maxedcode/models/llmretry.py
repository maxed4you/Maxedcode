"""Model requests that survive a server failure: one retry policy for the TUI, headless and subagents.

The OpenAI SDK defaults were in use: 2 quiet retries within ~8 s, and a 600 s read timeout after which the
SDK silently sent the whole request again. A local server (Strata) that crashed and restarted took longer
than 8 s, so a turn ended in "Error: APIConnectionError" and a subagent lost all its steps. DeepSeek Harness
classifies such failures (transport, 5xx, timeout, rate limit, a stream that ended without a finish reason)
and retries them with backoff (`llm-pi-ai/src/stream.ts`, `llm-retry`). The same here:

* the SDK does not retry (max_retries=0); this module does, with the same request bytes, so a server that
  comes back still finds the cached prefix;
* only failures retry: a 400 (the server refused the request) goes to the caller's own handling as before;
* waits 2, 5, 10, 20, 40 s (Retry-After for 429), so a restart of up to ~1.5 min is survived;
* a cancel (Esc) during a wait stops at once.
"""
import asyncio
import json
import os

try:     # both come with the openai package; offline test environments stub openai and have neither
    import httpx
except ImportError:
    try:     # newer openai packages bring their own httpx2 instead
        import httpx2 as httpx
    except ImportError:
        httpx = None
try:
    import openai
except ImportError:
    openai = None

RETRIES = int(os.environ.get("AGENT_LLM_RETRIES", "5"))
DELAYS = (2, 5, 10, 20, 40)
# Without streaming the server sends nothing until the reply is complete: a long prefill plus a long
# reasoning on a slow local server can take many minutes. Silence is limited, not the whole request.
READ_TIMEOUT = float(os.environ.get("AGENT_READ_TIMEOUT", "1800"))
FINISH_SEEN = [False]    # this server has ended a stream with a finish reason: a stream without one is a cut


class StreamCut(Exception):
    """The stream ended without a finish reason on a server that normally sends one: the connection broke."""


class BadReply(StreamCut):
    """A 200 answer that is no model reply: no choices, or a body that is not JSON (a proxy's error page)."""


RETRYABLE = tuple(x for x in (getattr(openai, "APIConnectionError", None), getattr(openai, "InternalServerError", None),
                               getattr(openai, "RateLimitError", None), getattr(httpx, "TransportError", None),
                               StreamCut)
                  if isinstance(x, type))


# the server refused the request itself: 400, and 422 from Mistral and other FastAPI servers
REFUSED = tuple(x for x in (getattr(openai, "BadRequestError", None), getattr(openai, "UnprocessableEntityError", None))
                if isinstance(x, type))


class ServerError(StreamCut):
    """An error the server sent inside a running stream (OpenRouter: the provider disconnected)."""


def _in_stream(exc):
    """The SDK raises a bare APIError for an error event in a stream: a failure to retry, unless the server
    refuses the request or the key that way (400-404)."""
    if openai is None or type(exc) is not getattr(openai, "APIError", None):
        return None
    body = getattr(exc, "body", None)
    code = str((body.get("code") if isinstance(body, dict) else None) or getattr(exc, "code", None) or "")
    if code in ("400", "401", "402", "403", "404", "insufficient_quota", "context_length_exceeded", "invalid_api_key"):
        return None
    return ServerError(str(exc))


def out_of_money(exc):
    """A 429 that no waiting cures: the account has no quota left (OpenAI insufficient_quota)."""
    if type(exc).__name__ != "RateLimitError":
        return False
    return "insufficient_quota" in f"{getattr(exc, 'code', '')} {getattr(exc, 'body', '')} {exc}"


def client_options():
    """AsyncOpenAI keyword arguments for the local model: no SDK retries (they are done here), long read timeout."""
    timeout = httpx.Timeout(READ_TIMEOUT, connect=10.0) if httpx else READ_TIMEOUT
    return {"max_retries": 0, "timeout": timeout}


def stream_ended(finish):
    """Call when a stream is over: raises StreamCut when it ended without a finish reason after the server
    has shown that it sends one (a server that never sends it is not punished)."""
    if finish:
        FINISH_SEEN[0] = True
    elif FINISH_SEEN[0]:
        raise StreamCut("the stream ended without a finish reason")


def reply(response):
    """A complete response, checked: one without choices is a server failure to retry, not an empty answer."""
    if not getattr(response, "choices", None):
        raise BadReply("the server answered without any choice")
    return response


def _delay(exc, attempt):
    if type(exc).__name__ == "RateLimitError":
        try:
            return min(60.0, float(exc.response.headers.get("retry-after")))
        except (AttributeError, TypeError, ValueError):
            pass
    return DELAYS[min(attempt, len(DELAYS) - 1)]


def describe(exc):
    return f"{type(exc).__name__}: {str(exc)[:160]}"


async def call(fn, on_retry=None):
    """await fn() and repeat it on a server failure. on_retry(exc, attempt, wait) may be sync or async."""
    for attempt in range(RETRIES + 1):
        try:
            try:
                return await fn()
            except json.JSONDecodeError as exc:    # the SDK parses a 200 body that is not JSON
                raise BadReply(f"the server's answer is not JSON ({exc})") from None
            except Exception as exc:
                broken = _in_stream(exc)
                if broken is None:
                    raise
                raise broken from exc
        except RETRYABLE as exc:
            if attempt >= RETRIES or out_of_money(exc):
                raise
            wait = _delay(exc, attempt)
            if on_retry:
                note = on_retry(exc, attempt + 1, wait)
                if asyncio.iscoroutine(note):
                    await note
            await asyncio.sleep(wait)

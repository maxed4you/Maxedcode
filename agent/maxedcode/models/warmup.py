"""A model that was just started reads the agent's instructions and tools before the first message comes.

Every chat begins with the same system turn (about 10 000 tokens with the tools), and a server keeps what it has read. Read at
the first message, it is waiting time of the person who wrote it; read right after the start, nobody waits for it. A process
of its own sends one request for one token with exactly that beginning (launch's window process ends, the terminal goes on).

A message sent meanwhile waits for it (ready): the same text read twice at once, in two slots, takes longer than once. Only
after a start from here: in a server that runs already, the request could push out the conversation it holds.
"""
import asyncio
import json
import os
import sys
import threading
import time
from contextlib import suppress

from ..settings import config

MARK = config.HOME / "warmup.json"     # {"base"}: which server reads now; touched every second while it does
DEAD = 8.0          # seconds without a touch: the process was ended (or never began)
LONGEST = 600.0     # seconds: a slow computer with a big model


def _same(a, b):
    return str(a or "").rstrip("/").lower() == str(b or "").rstrip("/").lower()


def wanted(base):
    from . import launch, servers
    return config.SETTINGS.get("warm_up", True) is not False and not servers.offline() and launch.is_local(base)


def begin(base):
    """Starts the reading in the background, after a model server was started at base."""
    from . import launch
    if not wanted(base):
        return None
    with suppress(OSError):
        MARK.parent.mkdir(parents=True, exist_ok=True)
        MARK.write_text(json.dumps({"base": base}), encoding="utf-8")
        from ..settings.configs import PROGRAM
        env = {**os.environ, "PYTHONPATH": str(PROGRAM) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        return launch.spawn([sys.executable, "-m", "maxedcode.models.warmup", base], env=env, cwd=str(config.HOME))
    return None


def running(base):
    with suppress(OSError, ValueError):
        if time.time() - MARK.stat().st_mtime < DEAD:
            return _same(json.loads(MARK.read_text(encoding="utf-8")).get("base"), base)
    return False


async def ready(base):
    """Waits while the model at base reads the beginning every request shares."""
    until = time.monotonic() + LONGEST
    while running(base) and time.monotonic() < until:
        await asyncio.sleep(0.2)


def request():
    """The first request of a chat without what differs from chat to chat (memory, folder, the message)."""
    from ..tools.catalog import session_catalog
    from ..turn import state
    from . import cachekey
    return {"model": config.MODEL, "max_tokens": 1, "tools": session_catalog(None, allowed=None, include_search=True),
            "messages": [{"role": "system", "content": config.SYSTEM}, {"role": "user", "content": "hi"}],
            "extra_body": {**cachekey.extra_body(None, "warmup"), **config.effort_body(config.norm_effort(state.S["effort"]))}}


async def read(base):
    from openai import AsyncOpenAI
    from .request_compat import adapt_client
    await asyncio.to_thread(config.resolve_server)
    if not _same(config.BASE_URL, base):         # other settings were chosen meanwhile
        return None
    client = adapt_client(AsyncOpenAI(base_url=config.BASE_URL, api_key=config.API_KEY, max_retries=0, timeout=LONGEST), waits=False)
    return await client.chat.completions.create(**request())


def main(base):
    done = threading.Event()

    def touch():
        while not done.wait(1):
            with suppress(OSError):
                os.utime(MARK)
    threading.Thread(target=touch, daemon=True).start()
    try:
        answer = asyncio.run(read(base))
        if answer is not None:
            print(json.dumps({"read": getattr(answer.usage, "prompt_tokens", None)}))
    except Exception as e:             # the first message reads it then, as before
        print(json.dumps({"error": f"{type(e).__name__}: {str(e)[:300]}"}))
    finally:
        done.set()
        with suppress(OSError):
            MARK.unlink()


if __name__ == "__main__":
    main(sys.argv[1])

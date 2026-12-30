"""How many requests the model server answers at once, and how many it is answering now. stdlib only.

    python -m maxedcode.models.slots      the agent's server as JSON: address, model, slots, the fields that switch thinking off

A second request while a turn runs is only worth it in a slot of its own: with one slot it waits for the whole step,
and on most servers it also throws the turn's cached prompt away. Every server says it in its own way:

    Strata, Basalt, llama.cpp   GET /slots: one entry per slot with is_processing (or only /props total_slots)
    LM Studio                   GET /api/v1/models: loaded_instances[].config.parallel; what runs now it does not say
    KoboldCpp                   GET /props total_slots, GET /api/extra/perf idle
    vLLM                        batches any number; /metrics says how many run
    Ollama                      OLLAMA_NUM_PARALLEL (default 1); it has no way to ask
    a cloud                     always room
"""
import json
import re
import sys

from . import servers

MANY = 8                                 # a cloud, vLLM: no fixed number, more than is ever needed here


def _count(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def look(base, key="", kind=None, model=None, timeout=1.5):
    """{"total": slots, "busy": requests running now or None, "known": did the server tell the total}. One slot when it
    did not: the user can name the number (Settings -> Voice, `told`)."""
    kind = servers.kind_of(base, key, timeout) if kind is None else kind
    r = servers.root(base)
    if servers.cloud_kind(base):
        return {"total": MANY, "busy": 0, "known": True}
    if kind == "lmstudio":
        d = servers.get(r + "/api/v1/models", key, timeout)
        on = [i for m in (d.get("models") if isinstance(d, dict) else None) or [] if isinstance(m, dict)
              for i in m.get("loaded_instances") or [] if isinstance(i, dict)]
        on = [i for i in on if i.get("id") == model] or on
        n = _count((on[0].get("config") or {}).get("parallel")) if len(on) == 1 or on and model else None
        return {"total": n or 1, "busy": None, "known": bool(n)}
    if kind == "ollama":
        n = str(servers.env_value("OLLAMA_NUM_PARALLEL") or "") if servers.is_local(servers.host_of(base)) else ""
        n = int(n) if n.isdigit() else 0
        return {"total": n or 1, "busy": None, "known": n > 0}
    if kind == "vllm":
        text = servers.get(r + "/metrics", key, timeout)
        found = re.search(r"^vllm:num_requests_running(?:\{[^}]*\})?\s+([\d.]+)", text if isinstance(text, str) else "", re.M)
        return {"total": MANY, "busy": int(float(found.group(1))) if found else None, "known": True}
    slots = servers.get(r + "/slots", key, timeout)
    if isinstance(slots, list) and slots and all(isinstance(s, dict) for s in slots):
        return {"total": len(slots), "busy": sum(bool(s.get("is_processing")) for s in slots), "known": True}
    props = servers.get(r + "/props", key, timeout)
    total = _count(props.get("total_slots")) if isinstance(props, dict) else None
    busy = None
    if kind == "koboldcpp":
        perf = servers.get(r + "/api/extra/perf", key, timeout)
        if isinstance(perf, dict) and "idle" in perf:
            busy = 0 if perf["idle"] else 1
    return {"total": total or 1, "busy": busy, "known": bool(total)}


def told(seen, number):
    """The user's own number of slots instead of the server's (0 = automatic); who is busy still comes from the server."""
    return {**seen, "total": number, "known": True} if number else seen


def free(seen, ours=1):
    """Slots a further request can take. ours: turns of maxedcode that hold a slot now. Between two steps such a slot
    looks idle, but it keeps the turn's cached prompt: it is not free."""
    return max(0, seen["total"] - max(seen["busy"] or 0, ours))


def target():
    """The agent's own server as it is configured now (a fresh process reads the settings again)."""
    from ..settings import config
    config.resolve_server()
    config.follow_loaded()
    kind = config.SERVER_KIND or servers.kind_of(config.BASE_URL, config.API_KEY)
    cloud = bool(servers.cloud_kind(config.BASE_URL))
    return {"base": config.BASE_URL, "key": config.API_KEY, "kind": kind, "model": config.MODEL, "cloud": cloud,
            "off": {} if cloud else config.effort_body("off"),
            **look(config.BASE_URL, config.API_KEY, kind, config.MODEL)}


if __name__ == "__main__":
    seen = target()
    if "--key" not in sys.argv:          # for the voice process, through a pipe; never onto a screen
        seen.pop("key")
    print(json.dumps(seen))

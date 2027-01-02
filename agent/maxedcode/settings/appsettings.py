"""Settings the desktop window edits, kept in the same files the CLI reads.

    python -m maxedcode.settings.appsettings get            -> {"values", "effective", "server", "files"}
    python -m maxedcode.settings.appsettings set < changes  -> the same, after writing (changes: a JSON object; null clears)

Only what a user should touch: the server address, the model (empty = auto, as in the CLI: the server's only
model), the temperature, the default effort, the shared memory and the web search engine. Each lives where the CLI keeps it, so a
change shows up in both: each in the file of its section in configs/ (sections.py): the server and model in
connection.json (or settings.json when pinned there), temperature, effort, top_p, top_k and min_p in answers.json
(what /sampling and /effort write); the memory in the global MEMORY.md that every CLI
and window session loads. Tuned values stay out on purpose: per-model profiles in model_settings, the context
(read from the server), turn limits and tool switches, which change the cached prompt.
"""
import json
import os
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from . import config, configs, sections
from ..turn.state import EFFORTS

USER_SETTINGS = config.USER_SETTINGS     # where config.SETTINGS reads the user layer
CONFIG_FILE = configs.SERVER
MEMORY_FILE = config.MEM_DIR / "MEMORY.md"                      # memory.index_files(): global, every session
MEMORY_CHARS = 20_000
# The servers used last, newest first (the current one + RECENT - 1 before it): switching back without retyping.
# Its own file: the CLI rewrites state.json whole. No keys in it.
RECENT_FILE = config.HOME / "recent_servers.json"
RECENT = 4


def _text(value):
    text = str(value).strip()
    if not text:
        raise ValueError("empty")
    return text


def _unit(value, name):
    number = float(value)
    if not 0 <= number <= 1:
        raise ValueError(f"{name} must be 0..1")
    return number


def _top_k(value):
    number = int(float(value))
    if not 0 <= number <= 1000:
        raise ValueError("must be 0..1000")
    return number


def _temperature(value):
    number = float(value)
    if not 0 <= number <= 2:
        raise ValueError("must be 0..2")
    return number


def _effort(value):
    effort = config.norm_effort(str(value))
    if effort not in EFFORTS and not config.known_effort(effort):
        raise ValueError("unknown effort")
    return effort


def _bool(value):
    if isinstance(value, bool):
        return value
    if str(value).strip().lower() in ("true", "on", "1", "yes"):
        return True
    if str(value).strip().lower() in ("false", "off", "0", "no"):
        return False
    raise ValueError("true or false")


def _search_engine(value):
    engine = str(value).strip().lower()
    if engine not in config.WEB_SEARCH_ENGINES:
        raise ValueError("one of " + ", ".join(config.WEB_SEARCH_ENGINES))
    return engine


def _memory(value):
    text = str(value).replace("\r\n", "\n")
    if len(text) > MEMORY_CHARS:
        raise ValueError(f"longer than {MEMORY_CHARS} characters")
    return text


def _names(value):
    """A list of names, from the page as one line with commas."""
    names = value.split(",") if isinstance(value, str) else value
    if not isinstance(names, list) or not all(isinstance(x, str) for x in names):
        raise ValueError("must be names separated by commas")
    return [x.strip()[:100] for x in names if x.strip()][:100] or None


# field -> (where, validator)
FIELDS = {
    "base_url": ("server", _text),
    "model": ("server", _text),
    "api_key": ("server", _text),         # written, never read back to the page (it only learns has_key)
    "server": ("server", _text),          # the server kind (servers.LABELS), set by the first-start picker
    "temperature": ("answers", _temperature),
    "top_p": ("answers", lambda v: _unit(v, "top_p")),            # the CLI's /sampling top_p=…
    "top_k": ("answers", _top_k),
    "min_p": ("answers", lambda v: _unit(v, "min_p")),
    "effort": ("answers", _effort),
    "memory": ("memory", _memory),
    "computer_private": ("tools", _names),  # programs that tool never looks into
    "computer_tool": ("tools", _bool),     # tools/computer.py: windows, buttons, keyboard of this PC (default off)
    "auto_update": ("general", _bool),    # maxedcode/update.py reads it from general.json (off: false)
    "short_paths": ("user", _bool),       # CLI: a dropped file is a short 📎 chip in the input (/paths; default off)
    "web_search": ("general", _search_engine),   # tools/web.py: the search engine asked first
}


def _read(path):
    return config.load_json(path)


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def server_models():
    """Model ids the server offers (empty when it does not answer)."""
    from ..models import servers
    with suppress(Exception):
        base = config.BASE_URL if servers.cloud_kind(config.BASE_URL) else servers.root(config.BASE_URL) + "/v1"
        return servers.model_ids(base, config.API_KEY) or []
    return []


def _same(a, b):
    return str(a or "").rstrip("/").lower() == str(b or "").rstrip("/").lower()


def recent_servers():
    """[{"base_url", "server", "model"}], newest first."""
    with suppress(Exception):
        data = json.loads(RECENT_FILE.read_text(encoding="utf-8"))
        return [x for x in data if isinstance(x, dict) and x.get("base_url")][:RECENT]
    return []


def remember(user=None, cfg=None):
    """Puts the chosen server (settings.json over connection.json) first in RECENT_FILE; written only on a change,
    so a server set by the installer or the CLI is kept too, the next time the window reads its settings."""
    user = _read(USER_SETTINGS) if user is None else user
    cfg = _read(CONFIG_FILE) if cfg is None else cfg
    base = user.get("base_url", cfg.get("base_url"))
    if not base or os.environ.get("AGENT_BASE_URL"):
        return
    entry = {"base_url": base, "server": user.get("server", cfg.get("server")) or "",
             "model": user.get("model", cfg.get("model")) or ""}
    old = recent_servers()
    if old and old[0] == entry:
        return
    with suppress(OSError):
        _write(RECENT_FILE, [entry] + [x for x in old if not _same(x["base_url"], base)][:RECENT - 1])


def search_engines():
    """The engines Settings offers: one that the search library has switched off would pick nothing."""
    from ..tools import web
    return web.offered()


def started_here(base):
    """{"kind", "label"} when the agent's server is the one "Run a model" started last (launch.json "ours"), so
    Connection says where the model comes from and why; None otherwise. Reads the file only, asks nothing."""
    with suppress(Exception):
        from ..models import launch, servers
        o = launch.ours()
        if o and _same(servers.root(o["base"]), servers.root(base)):
            kind = o.get("server") or o.get("kind") or ""
            return {"kind": kind, "label": servers.LABELS.get(kind, kind), "model": o.get("model")}
    return None


def get():
    user, cfg = _read(USER_SETTINGS), _read(CONFIG_FILE)
    answers, general = sections.get("answers"), sections.get("general")
    remember(user, cfg)
    memory = ""
    with suppress(OSError):
        memory = MEMORY_FILE.read_text(encoding="utf-8")
    values = {
        "base_url": user.get("base_url", cfg.get("base_url")),
        "model": user.get("model", cfg.get("model")),
        **{k: answers[k] for k in ("temperature", "top_p", "top_k", "min_p", "effort")},
        "memory": memory,
        "auto_update": general["auto_update"],
        "computer_tool": sections.get("tools")["computer_tool"],
        "computer_private": ", ".join(map(str, sections.get("tools")["computer_private"])),
        "short_paths": user.get("short_paths"),
        "web_search": general["web_search"],
    }
    engines = search_engines()
    if values["web_search"] not in engines:
        values["web_search"] = "auto"           # what the search does with it
    models = server_models()
    detected = config.resolve_server()          # what a run does: the window and, unset, the only model
    effective = {
        "base_url": config.BASE_URL,
        "model": detected["model"] if detected["model"] != "local" or models else "",
        "temperature": config.sampling_for(detected["model"]).get("temperature"),
        "top_p": config.sampling_for(detected["model"]).get("top_p"),
        "top_k": config.top_k_for(detected["model"]),
        "min_p": config.min_p_for(detected["model"]),
        "effort": config.norm_effort(answers["effort"]),
        "memory": "",
        "web_search": values["web_search"],
    }
    from ..models import servers
    key = user.get("api_key", cfg.get("api_key")) or ""
    server = {"online": bool(models), "models": models, "ctx": detected["ctx"], "ctx_source": config.CTX_SRC,
              "has_key": key not in ("", "local"), "key_end": key[-4:] if len(key) > 12 else "",
              "clouds": [[label, url] for label, (_, url) in servers.CLOUD.items()]}
    files = {"config": str(CONFIG_FILE), "answers": str(sections.path("answers")), "memory": str(MEMORY_FILE)}
    # nothing chose a server yet (a git clone started as the window): the page opens the first-start picker
    setup = not (values["base_url"] or os.environ.get("AGENT_BASE_URL"))
    server["kind"] = detected.get("kind", "")
    server["local"] = servers.is_local(servers.host_of(config.BASE_URL))      # this PC or its network
    server["started_here"] = started_here(config.BASE_URL)
    # the ones before the current server; a cloud one needs its key again (keys are not kept here)
    server["recent"] = [{**x, "label": servers.LABELS.get(x["server"], "") or x["server"],
                         "cloud": bool(servers.cloud_kind(x["base_url"]))}
                        for x in recent_servers() if not _same(x["base_url"], values["base_url"])][:RECENT - 1]
    return {"values": values, "effective": effective, "server": server, "files": files, "setup_needed": setup,
            "search_engines": engines, "desktop": os.name == "nt"}


def apply(changes):
    """Validate every change first, then write each file once. Raises ValueError naming the bad fields."""
    if not isinstance(changes, dict):
        raise ValueError("changes must be a JSON object")
    bad, clean = [], {}
    for key, value in changes.items():
        if key not in FIELDS:
            bad.append(f"{key}: unknown field")
            continue
        try:
            empty = value is None or (value == "" and key != "memory")
            clean[key] = None if empty else FIELDS[key][1](value)
        except (TypeError, ValueError) as error:
            bad.append(f"{key}: {error}")
    if bad:
        raise ValueError("; ".join(bad))
    kinds = {FIELDS[key][0] for key in clean}           # a file that does not parse is not written over
    for path in ((USER_SETTINGS, CONFIG_FILE) if kinds & {"server", "user"} else ()) + \
            tuple(sections.path(name) for name in kinds & set(sections.FILLED)):
        config.load_json(path, strict=True)
    user, cfg = _read(USER_SETTINGS), _read(CONFIG_FILE)
    if clean.get("base_url"):
        # any address: "192.168.0.10", "pc:1234", ".../chat/completions" -> the URL that answers
        from ..models import servers
        old = user.get("base_url", cfg.get("base_url")) or ""
        saved = user.get("api_key", cfg.get("api_key")) or ""
        key = clean.get("api_key") or servers.moved_key(old, clean["base_url"], saved)
        clean["base_url"] = servers.find_base(clean["base_url"], key) or clean["base_url"]
        cloud = servers.cloud_kind(clean["base_url"])
        if "server" not in clean:       # a new server: its kind is found again (a cloud one at once)
            clean["server"] = cloud or None
        if not _same(old, clean["base_url"]):
            # the old server's model and key stay with it: the new one would refuse the model and learn the key
            theirs = ""
            if cloud and not key:
                from ..models import cloud as accounts      # a key given in the Cloud tab / with /cloud
                key, theirs = accounts.key_for(clean["base_url"])
            if not clean.get("api_key") and key != saved and (key or saved not in ("", "local")):
                clean["api_key"] = key or None
            if not clean.get("model"):
                clean["model"] = theirs or None
    touched, chosen = set(), {}
    for key, value in clean.items():
        where = FIELDS[key][0]
        if where == "memory":
            _write(MEMORY_FILE, value or "")
            continue
        if where == "server":
            # settings.json wins over connection.json (config._get), so a value pinned there is edited there
            target, name = (user, "user") if key in user else (cfg, "cfg")
        elif where == "user":
            target, name = user, "user"
        else:
            chosen.setdefault(where, {})[key] = value
            continue
        touched.add(name)
        if value is None and name == "cfg":
            target[key] = None                 # stays in connection.json as an option that is not set
        elif value is None:
            target.pop(key, None)
        else:
            target[key] = value
    if "user" in touched:
        _write(USER_SETTINGS, user)
    if "cfg" in touched:
        _write(CONFIG_FILE, cfg)
    if touched & {"user", "cfg"}:
        remember(user, cfg)
    for name, values in chosen.items():
        sections.write(name, values)


def main(argv):
    command = argv[1] if len(argv) > 1 else "get"
    if command == "set":
        try:
            apply(json.loads(sys.stdin.read() or "{}"))
        except (ValueError, json.JSONDecodeError) as error:
            print(json.dumps({"error": str(error)}, ensure_ascii=False))
            return 1
        # The effective values are computed when config is imported: read them in a fresh process. Its output is handed
        # over by name: in the window (no console) it got lost, and the page showed "exit 0" for a change that was made
        return subprocess.run([sys.executable, "-m", "maxedcode.settings.appsettings", "get"],
                              stdout=sys.stdout, stderr=sys.stderr).returncode
    if command == "efforts":          # the levels the model's server advertises (webapp.server.effort_list)
        print(json.dumps({"efforts": list(config.server_efforts())}))
        return 0
    print(json.dumps(get(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

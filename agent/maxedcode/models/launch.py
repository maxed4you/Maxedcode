"""Start and stop a model server on this PC the way each user starts it, in one click.

The window (Settings -> Start models, the model menu under the input) and the CLI (/local) use it. Every program
has its ways to start (catalog()["servers"][i]["ways"]), and each user keeps their own:

* builtin  - a model and a context, plus this program's own settings (OPTIONS: GPU offload, cache format,
             parallel slots, pictures, own flags, environment), saved per program:
             LM Studio `lms load <model> --context-length <n> --parallel 1`; Ollama OLLAMA_CONTEXT_LENGTH and
             its other variables (a request through /v1 cannot set the window: Ollama reloads the model with
             its default one), the server restarted when it serves other values; llama.cpp `llama-server -m
             <file.gguf> -c <n>` (GGUF files found in LM Studio's folder, the Hugging Face and llama.cpp
             caches, ~/models).
* script   - a start script or a command line, run as it is in a console window of its own, then the server is
             awaited at its address: found ones (KoboldCpp on the disks) and the user's own ("+ own way"), for
             any engine - also for the ones with no builtin start ("other": vLLM, Jan, text-generation-webui,
             anything with an OpenAI-compatible API).

    python -m maxedcode.models.launch get                  -> {"servers": [...], "last": kind}
    python -m maxedcode.models.launch start < {"kind", "way", "model", "ctx", "opts"}
                                                    -> progress lines {"text", "pct"?}, the last one
                                                       {"done": true, "ok", "base", "model", "ctx", "error"}
    python -m maxedcode.models.launch stop < {"kind", "base"?}  -> {"ok", "text"}
    python -m maxedcode.models.launch set < {"do": "way-save" | "way-remove", ...}  -> get's answer

A started server is chosen for the agent at once (appsettings: base_url, server, model). Standard library only,
apart from maxedcode.models.servers (and appsettings / config when a start is saved).
"""
import collections
import concurrent.futures as cf
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
from contextlib import suppress
from pathlib import Path, PureWindowsPath

from . import efforts, servers

KINDS = ("lmstudio", "ollama", "llamacpp")     # the ones with a builtin start
OTHER = "other"                                          # any other server: own ways only
DOWNLOAD = {"lmstudio": "https://lmstudio.ai/download",
            "ollama": "https://ollama.com/download", "llamacpp": "https://github.com/ggml-org/llama.cpp/releases"}
# what each one is, for someone who has none of them yet
ABOUT = {"lmstudio": "an app with a model catalog: the easiest start",
         "ollama": "a small background service: `ollama pull <model>`",
         "llamacpp": "llama-server and a .gguf file",
         OTHER: "KoboldCpp, vLLM, Jan, text-generation-webui or any server with an OpenAI-compatible API"}
CTX_STEPS = (16384, 32768, 65536, 131072, 262144, 524288, 1048576)
UNKNOWN_MAX = 262144                     # the most offered for a model whose own limit is not known
DEFAULT_CTX = 32768
WAIT = {"lmstudio": 900, "ollama": 600, "llamacpp": 600, OTHER: 900}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# A server in the background: a hidden console of its own, which the programs it starts share. DETACHED_PROCESS leaves it
# without one (and switches NO_WINDOW off), so every program Ollama starts opened a terminal window.
BACKGROUND = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | NO_WINDOW


def _o(key, label, choices, hint=None, default="", flag=None, env=None):
    """One setting of a builtin start: label / hint / choice names are keys of texts.csv (a name that is no key,
    such as a version's file, is shown as it is)."""
    return {"key": key, "label": label, "hint": hint, "choices": choices, "default": default, "flag": flag, "env": env}


AS_IS = "opt.as_usual"
# The settings of each builtin start (Settings -> Start models -> More settings): a choice "" keeps the program's own
# default. "args" and "env" (free text) are added for every program but Ollama (env only: `ollama serve` has no
# model flags).
OPTIONS = {
    "lmstudio": [
        _o("gpu", "opt.gpu_offload", [["", "opt.auto"], ["max", "opt.the_whole_model_on_the_gpu"],
                                                    ["off", "opt.the_cpu_only"]],
           "opt.how_much_of_the_model_goes", flag="--gpu"),
        _o("parallel", "opt.requests_at_once", [["1", "opt.1_for_the_agent"], ["2", "2"], ["4", "4"]],
           "opt.lm_studio_keeps_4_by_default",
           default="1", flag="--parallel"),
    ],
    "ollama": [
        _o("flash", "Flash attention", [["", AS_IS], ["1", "opt.on"], ["0", "opt.off"]],
           "opt.faster_and_less_memory_on_a", env="OLLAMA_FLASH_ATTENTION"),
        _o("kv", "opt.conversation_memory",
           [["", "opt.f16_as_usual"], ["q8_0", "opt.q8_0_half_the_memory"],
            ["q4_0", "opt.q4_0_a_quarter"]],
           "opt.the_context_cache_format_needs_flash", env="OLLAMA_KV_CACHE_TYPE"),
        _o("parallel", "opt.requests_at_once", [["1", "opt.1_for_the_agent"], ["2", "2"], ["4", "4"]],
           "opt.every_slot_takes_its_own_context", default="1", env="OLLAMA_NUM_PARALLEL"),
        _o("keep", "opt.keep_the_model_loaded",
           [["30m", "opt.30_minutes"], ["2h", "opt.2_hours"], ["-1", "opt.always"]],
           "opt.otherwise_ollama_unloads_it_after_5",
           default="30m", env="OLLAMA_KEEP_ALIVE"),
    ],
    "llamacpp": [
        _o("ngl", "opt.layers_on_the_gpu", [["", "opt.auto"], ["999", "opt.all"], ["0", "opt.none_the_cpu"]],
           "-ngl", flag="-ngl"),
        _o("fa", "Flash attention", [["", "opt.auto"], ["on", "opt.on"], ["off", "opt.off"]], "-fa", flag="-fa"),
        _o("kv", "opt.conversation_memory",
           [["", "opt.f16_as_usual"], ["q8_0", "opt.q8_0_half_the_memory"],
            ["q4_0", "opt.q4_0_a_quarter"]], "-ctk / -ctv"),
        _o("parallel", "opt.requests_at_once", [["1", "opt.1_for_the_agent"], ["2", "2"], ["4", "4"]],
           "opt.np_the_context_is_split_between", default="1", flag="-np"),
        _o("vision", "opt.pictures_mmproj", [["", "opt.when_an_mmproj_is_next_to"], ["off", "opt.off"]]),
    ],
}
TEXT_OPTS = {"args": {"key": "args", "type": "text", "label": "opt.own_flags",
                      "hint": "opt.added_to_the_start_command_as"},
             "env": {"key": "env", "type": "text", "label": "opt.environment",
                     "hint": "opt.name_value_space_separated"}}


def options(kind):
    extra = ["env"] if kind == "ollama" else ["args", "env"]
    return OPTIONS.get(kind, []) + [TEXT_OPTS[k] for k in extra] if kind in KINDS else []


def opt(opts, kind, key):
    """A chosen value, or the option's default ("" = the program's own)."""
    o = next((x for x in OPTIONS.get(kind, []) if x["key"] == key), None)
    v = (opts or {}).get(key)
    return str(v) if v not in (None, "") else (o or {}).get("default", "") if o else ""


def opt_flags(kind, opts, skip=()):
    """The flags of the chosen settings that are plain flags, plus the own flags."""
    out = []
    for o in OPTIONS.get(kind, []):
        v = opt(opts, kind, o["key"])
        if o.get("flag") and v and o["key"] not in skip:
            out += [o["flag"], v]
    with suppress(ValueError):
        out += shlex.split(str((opts or {}).get("args") or ""), posix=os.name != "nt")
    return out


def opt_env(kind, opts):
    """Environment of the chosen settings (options with env, plus the free text NAME=value ...)."""
    env = {o["env"]: opt(opts, kind, o["key"]) for o in OPTIONS.get(kind, []) if o.get("env") and opt(opts, kind, o["key"])}
    for part in str((opts or {}).get("env") or "").split():
        name, sep, value = part.partition("=")
        if sep and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            env[name] = value
    return env


# ---------- own state: the last way and model per program, own ways, started processes ----------

def home():
    with suppress(Exception):
        from ..settings import config
        return Path(config.HOME)
    return Path.home() / ".maxedcode"


def state_file():
    from ..settings import configs
    return configs.LAUNCH


MAPS = ("model", "ctx", "way", "opts", "pid", "paths", "applied", "engine_files", "way_base")     # launch.json fields that are objects
LISTS = ("ways", "gguf_dirs", "lms_models", "engines", "engines_hidden", "model_dirs", "recent")         # ... and lists


def load_state():
    """launch.json, with each program's active model and each model's last context from models.json (where a person
    reads and changes them). A field of the wrong type (a hand edit, a cut write) is dropped, not a crash."""
    data = {}
    with suppress(Exception):
        data = json.loads(state_file().read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        data = {}
    for key in MAPS + LISTS + ("ours",):
        want = list if key in LISTS else dict
        if key in data and not isinstance(data[key], want):
            data.pop(key)
    mine = read_models()
    if mine:
        data["model"] = {**(data.get("model") or {}), **{k: v["active"] for k, v in mine.items() if v.get("active")}}
        data["ctx"] = {**(data.get("ctx") or {}), **{f"{k}|{m['id']}": int(m["ctx"]) for k, v in mine.items()
                                                       for m in v.get("models") or []
                                                       if isinstance(m, dict) and m.get("id") and isinstance(m.get("ctx"), int)}}
    return data


def save_state(data):
    """launch.json; the active models and the contexts go to models.json (store_choices)."""
    data = dict(data)
    actives, ctxs = data.pop("model", None) or {}, data.pop("ctx", None) or {}
    write_json(state_file(), {"$schema": "./launch.schema.json", **data})
    store_choices(actives, ctxs)


# ---------- configs/models.json: every program, the models it runs, its active one ----------
# {"auto:basalt": {"label": "Basalt", "active": "<a model id>", "models": [{"id", "name", "max_ctx", "size_gb", "ctx",
# "found"}]}, "ollama": {...}, "lmstudio": {...}, "llamacpp": {...}, "eng:<id>": {...}}. "found": true = found on the
# disks or in the program (written again at every look); a model without it was written by hand: it stays and shows
# in Start models. "active": the model the program starts with; "ctx": the last context of a model.

def models_file():
    from ..settings import configs
    return configs.MODELS


def read_models():
    with suppress(Exception):
        data = json.loads(models_file().read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if isinstance(v, dict)}
    return {}


def write_models(data):
    write_json(models_file(), {"$schema": "./models.schema.json", **data})


def store_choices(actives, ctxs):
    """Each program's active model and each model's last context into models.json."""
    mine = read_models()
    before = json.dumps(mine, sort_keys=True)
    for kind, model in actives.items():
        mine.setdefault(kind, {"label": servers.LABELS.get(kind) or kind, "models": []})["active"] = model or ""
    for key, ctx in ctxs.items():
        kind, _, model = str(key).partition("|")
        rows = mine.setdefault(kind, {"label": servers.LABELS.get(kind) or kind, "models": []}).setdefault("models", [])
        row = next((m for m in rows if isinstance(m, dict) and m.get("id") == model), None)
        if row is None:
            row = {"id": model, "name": short_model(model), "found": True}
            rows.append(row)
        with suppress(TypeError, ValueError):
            row["ctx"] = int(ctx)
    if json.dumps(mine, sort_keys=True) != before:
        write_models(mine)


def own_models(kind, have, mine):
    """The models written into models.json by hand for a program (no "found"), as Start models lists them."""
    ids = {m["id"] for m in have}
    out = []
    for m in (mine.get(kind) or {}).get("models") or []:
        if isinstance(m, dict) and m.get("id") and not m.get("found") and str(m["id"]) not in ids:
            model_id = str(m["id"])
            out.append({"id": model_id, "name": str(m.get("name") or short_model(model_id)), "size": None,
                        "max_ctx": m.get("max_ctx") or model_ctx(model_id), "own": True})
    return out


def write_models_list(entries, st=None):
    """models.json after a look at the programs: each one's label, the models found ("found": true), the ones written
    by hand kept, its active model and each model's last context (from launch.json the first time: earlier versions
    kept them there). Written only when something changed."""
    st = st or {}
    old = read_models()
    new = {k: v for k, v in old.items()}
    for e in entries:
        kind = e["kind"]
        before = old.get(kind) or {}
        prev = {m.get("id"): m for m in before.get("models") or [] if isinstance(m, dict)}
        rows = []
        for m in e.get("models") or []:
            if m.get("own"):
                continue
            row = {"id": m["id"], "name": m.get("name") or m["id"], "found": True}
            last = (prev.get(m["id"]) or {}).get("ctx") or (st.get("ctx") or {}).get(f"{kind}|{m['id']}")
            for key, value in (("max_ctx", m.get("max_ctx")), ("size_gb", m.get("size") and round(m["size"] / 1e9, 1)),
                               ("import", m.get("import")), ("ctx", last)):
                if value:
                    row[key] = value
            for key in ("mtp", "use_mtp", "levels", "think"):    # the MTP file, the switches: a hand edit stays
                value = (prev.get(m["id"]) or {}).get(key, m.get(key))
                if value is not None:
                    row[key] = value
            rows.append(row)
        found = {r["id"] for r in rows}
        rows += [m for m in before.get("models") or [] if isinstance(m, dict) and not m.get("found") and m.get("id") not in found]
        active = before.get("active") or (st.get("model") or {}).get(kind) or ""
        new[kind] = {"label": e.get("label") or kind, "active": active, "models": rows}
    if json.dumps(new, sort_keys=True) != json.dumps(old, sort_keys=True):
        write_models(new)


def write_json(path, data):
    # a temporary file of its own per writer: the window, a start job and the CLI write at the same moment, and
    # one shared launch.tmp was rewritten under another's replace (a write lost, or a cut file)
    tmp = path.with_name(f"{path.stem}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for _ in range(5):          # Windows refuses a replace while another process reads the file: retried
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.05)
    except OSError:
        pass
    finally:
        with suppress(OSError):
            tmp.unlink()


def remember(kind, model=None, ctx=None, way=None, opts=None, pid=None, script=None, **extra):
    """The last start of a program: its way, model, the context per model, its settings."""
    st = load_state()
    st["kind"] = kind
    if model is not None:
        st.setdefault("model", {})[kind] = model
    if ctx and model:
        st.setdefault("ctx", {})[f"{kind}|{model}"] = int(ctx)
    if script:                      # a script picked by path: kept as an own way
        way = way or save_way(kind, Path(script).stem, script, st=st)["id"]
    if way:
        st.setdefault("way", {})[kind] = way
    if opts is not None:
        st.setdefault("opts", {})[kind] = {k: v for k, v in opts.items() if v not in (None, "")}
    if pid is not None:
        st.setdefault("pid", {})[kind] = pid
    st.update(extra)
    save_state(st)


def own_ways(st=None):
    st = load_state() if st is None else st
    return [w for w in st.get("ways") or [] if isinstance(w, dict) and w.get("command")]


def norm_base(addr, kind):
    """An address typed in any form -> http://host:port/v1 (the program's default port when none is given)."""
    addr = str(addr or "").strip()
    if not addr:
        return servers.default_base(kind) if kind in KINDS else ""
    if addr.startswith(":") or addr.isdigit():      # ":5001" / "5001": a port on this PC
        addr = "127.0.0.1:" + addr.lstrip(":")
    p = servers.split_addr(addr)
    if not p:
        return addr
    scheme, host, port, path = p
    port = port or (port_of(kind) if kind in KINDS else 8080)
    return f"{scheme}://{host}:{port}{path or '/v1'}"


def save_way(kind, name, command, base="", way_id=None, st=None):
    """Adds or changes an own way to start a program: a script file or a command line, and its address."""
    own = st is not None
    st = load_state() if st is None else st
    ways = own_ways(st)
    w = next((x for x in ways if x["id"] == way_id), None) if way_id else None
    if not w:
        w = next((x for x in ways if x["kind"] == kind and x["command"] == command), None)
    if not w:
        w = {"id": "own:" + secrets.token_hex(4), "kind": kind, "type": "script"}
        ways.append(w)
    w.update({"name": str(name or Path(str(command).strip('"')).stem or "my start")[:60], "command": str(command).strip(),
              "base": norm_base(base, kind) if base else ""})
    st["ways"] = ways
    if not own:
        save_state(st)
    return w


def remove_way(way_id):
    st = load_state()
    st["ways"] = [w for w in own_ways(st) if w["id"] != way_id]
    for kind, w in list((st.get("way") or {}).items()):
        if w == way_id:
            st["way"].pop(kind)
    save_state(st)


# What this app started (the last start from here): {"kind" (the program tab), "server" (the kind that answered),
# "base", "model" (LM Studio / Ollama: the model loaded from here), "serve" (the server process itself was
# started from here), "pid" (the process listening on its port then)}. A new start from here closes it first;
# anything the user started by hand is never closed or unloaded by a start (only by their own Stop).
def ours(st=None):
    o = (load_state() if st is None else st).get("ours")
    return o if isinstance(o, dict) and o.get("base") else None


def _port(base):
    with suppress(ValueError):
        return urllib.parse.urlsplit(str(base)).port
    return None


def mine(kind=None, base=None):
    """The record of this app's start when it is the one running now (same program or address, and the same
    process on its port: a server the user started again by hand is theirs), else None."""
    o = ours()
    if not o:
        return None
    if kind and kind not in (o.get("kind"), o.get("server")) and not base:
        return None
    if base and str(base).rstrip("/").lower() != str(o["base"]).rstrip("/").lower():
        return None
    if servers.port_down(o["base"]):
        return None
    pid = o.get("pid")
    return o if not pid or listener(_port(o["base"])) == pid else None


def ours_now():
    """The model a start from here brought up that still holds memory: it outlives the window and the terminal, so both
    show it and the window asks about it when it closes. -> {"kind", "base", "label", "model"} or None."""
    o = mine()
    if not o:
        return None
    kind, st = o.get("server") or o.get("kind"), load_state()
    if kind in servers.JIT_KINDS and not any(servers.same_model(o.get("model"), m[0]) for m in servers.loaded_models(o["base"], kind=kind) or []):
        return None                     # LM Studio / Ollama have let it go by themselves
    engine = engines.get(o.get("kind")) if engines.is_engine(o.get("kind")) else None
    builtin = (st.get("way") or {}).get(o.get("kind")) == "builtin"
    return {"kind": o.get("kind"), "base": o["base"], "label": (engine or {}).get("name") or servers.LABELS.get(kind, ""),
            "model": short_model(o.get("model") or (builtin and (st.get("model") or {}).get(o.get("kind"))) or "")}


def stop_ours(say=None):
    """Turns off what a start from here brought up, and only that (release): the user's own models stay."""
    o = mine()
    ok = not o or release(o, say or (lambda text, pct=None: None))
    return {"ok": bool(ok), "text": "stopped" if ok else "it still answers"}


def keep_ours(record):
    """Remembers the server a start from here brought up (see ours())."""
    st = load_state()
    st["ours"] = {**record, "pid": listener(_port(record["base"])) if _port(record["base"]) else None}
    save_state(st)


def forget_ours(kind=None, base=None):
    st = load_state()
    o = ours(st)
    if o and (not kind or kind in (o.get("kind"), o.get("server"))) and \
            (not base or str(base).rstrip("/").lower() == str(o["base"]).rstrip("/").lower()):
        st.pop("ours", None)
        save_state(st)


def release(o, say):
    """Closes what a start from here brought up, and only that: LM Studio / Ollama unload the model loaded from
    here (the user's own models stay) and their server stops only when it was started from here and holds
    nothing else; llama.cpp and script servers are this app's whole: stopped."""
    kind = o.get("server") or o.get("kind")
    base = o["base"]
    label = servers.LABELS.get(kind, kind)
    say(f"closing {label} started from here before")
    if engines.is_engine(o.get("kind")):        # its own process, whatever kind of server it answers as
        ok = stop(o["kind"], say, base=base)["ok"]
        forget_ours()
        return ok
    if kind == "lmstudio":
        lms = lms_cli()
        if lms and o.get("model"):
            run([lms, "unload", o["model"]], 120)
        if lms and o.get("serve") and not servers.loaded_models(base, kind="lmstudio"):
            run([lms, "server", "stop"], 60)
        forget_ours()
        return True
    if kind == "ollama":
        r = servers.root(base)
        if o.get("model"):
            with suppress(Exception):
                servers.http(r + "/api/generate", body={"model": o["model"], "keep_alive": 0}, timeout=60)
        if o.get("serve") and not servers.loaded_models(base, kind="ollama"):
            ollama_kill()
        forget_ours()
        return True
    ok = stop(o.get("kind") if o.get("kind") in STOP else kind, say, base=base)["ok"]
    forget_ours()
    return ok


def outside(label, port):
    """The words for a server the user started by hand on the port a start needs."""
    return _fail(f"{label} already runs on port {port}, started outside maxedcode: it is left alone. Close it "
                 "yourself, or just use it (Settings -> Connection)")


# Program files looked for on the disks ("Find programs"); the user can also pick one ("Where is it…").
EXE = ".exe" if os.name == "nt" else ""
PROGRAM_FILES = {"llama-server" + EXE: "llamacpp", "ollama" + EXE: "ollama", "lms" + EXE: "lmstudio"}
SKIP_DIRS = {"windows", "$recycle.bin", "system volume information", "node_modules", ".git", "__pycache__",
             "winsxs", "steamapps", "site-packages", ".cache", "temp", "tmp", "proc", "sys", "dev", "snap",
             "windowsapps", "packages", "$windows.~bt", "$windows.~ws", "msocache", "recovery", "perflogs",
             "microsoft", "windows defender", "windows kits", "dotnet", "assembly", "installer", "crashdumps",
             "inetcache", "cache", "caches", "logs", "lib", "include", "share", "locale", "locales", "icons", "fonts"}


def saved_path(kind):
    """A program file the user picked or "Find programs" found, while it is still there."""
    path = (load_state().get("paths") or {}).get(kind)
    return path if path and Path(path).exists() else None


def check_path(kind, path):
    """The file to keep for a program, from what the user picked: llama-server(.exe), ollama(.exe), lms(.exe)
    (or LM Studio.exe: its lms is next to the user's .lmstudio). -> path | None."""
    path = Path(str(path or "").strip().strip('"'))
    if not path.exists():
        return None
    name = path.name.lower()
    if kind == "lmstudio" and name.startswith("lm studio"):
        return lms_cli() and str(path)
    want = {"llamacpp": "llama-server", "ollama": "ollama", "lmstudio": "lms"}.get(kind)
    return str(path) if want and path.is_file() and path.stem.lower() == want else None


def set_path(kind, path):
    good = check_path(kind, path)
    if good:
        st = load_state()
        st.setdefault("paths", {})[kind] = good
        save_state(st)
    return good


def find_programs(seconds=30, roots=None):
    """Looks for the model programs on this PC's disks (the program folders, the home folder, then each drive
    a few levels deep) for at most `seconds`: -> ({kind: path} of the ones found where the usual places did not
    have them, [files of engines.auto_recipes(): Basalt, KoboldCpp]), kept in launch.json with the folders that hold model
    files. The engines show up in the launcher by themselves, the models under every engine that reads them."""
    end = time.monotonic() + seconds
    given, roots = roots, []
    if given:
        roots = list(given)
    elif os.name == "nt":
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA"):
            if os.environ.get(env):
                roots.append((Path(os.environ[env]), 4))
        roots.append((Path.home(), 4))
        roots += [(Path(f"{d}:\\"), 4) for d in "CDEFGHIJ" if Path(f"{d}:\\").exists()]
    else:
        roots += [(Path.home(), 5), (Path("/opt"), 4), (Path("/usr/local"), 3), (Path("/Applications"), 4)]
    found, own, dirs, seen = {}, {}, {}, set()
    exts = tuple({x for r in engines.recipes().values() for x in r["exts"]})

    def walk(root, depth):
        # breadth first: the shallow folders (where programs usually are) before the deep ones
        queue = collections.deque([(root, 0)])
        while queue and time.monotonic() < end:
            folder, level = queue.popleft()
            key = str(folder).lower()
            if key in seen:
                continue
            seen.add(key)
            with suppress(OSError):
                for entry in os.scandir(folder):
                    name = entry.name.lower()
                    with suppress(OSError):
                        if entry.is_dir(follow_symlinks=False):
                            if level < depth and name not in SKIP_DIRS and not name.startswith((".", "$")):
                                queue.append((Path(entry.path), level + 1))
                        elif name in PROGRAM_FILES:
                            kind = PROGRAM_FILES[name]
                            if kind not in found:
                                good = check_path(kind, entry.path)
                                if good:
                                    found[kind] = good
                        elif name.endswith(exts):
                            if str(folder) not in dirs and entry.stat().st_size >= engines.MIN_MODEL:
                                dirs[str(folder)] = True
                        elif name.endswith((EXE,) if EXE else (".py", "koboldcpp", "basalt")) or not EXE and "koboldcpp" in name:
                            recipe = engines.recipe_of(name)
                            if recipe in engines.auto_recipes() and len(own.setdefault(recipe, [])) < 12:
                                own[recipe].append(entry.path)
    # every root at once: the disks are read in parallel (one slow drive no longer holds the others)
    with cf.ThreadPoolExecutor(len(roots) or 1) as pool:
        list(pool.map(lambda r: walk(*r), roots))
    st = load_state()
    have = {"llamacpp": shutil.which("llama-server"), "ollama": ollama_cli(), "lmstudio": lms_cli()}
    st.setdefault("paths", {}).update({k: v for k, v in found.items() if not have.get(k)})
    st["engine_files"] = own
    st["model_dirs"] = list(dirs)[:100]
    st["searched"] = int(time.time())
    save_state(st)
    return {k: v for k, v in found.items() if not have.get(k)}, [p for paths in own.values() for p in paths]


def log_file(kind):
    d = home() / "launch"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{kind}.log"


def tail(path, lines=6):
    with suppress(OSError):
        text = Path(path).read_text(encoding="utf-8", errors="replace").replace("\r", "\n")
        return [x.strip() for x in text.splitlines() if x.strip()][-lines:]
    return []


# ---------- contexts ----------

def ctx_options(max_ctx=None, *extra):
    """The context sizes offered: the usual steps up to what the model can take, plus its own and the last one."""
    out = {c for c in CTX_STEPS if c <= (max_ctx or UNKNOWN_MAX)}
    out |= {int(x) for x in (max_ctx, *extra) if x}
    return sorted(c for c in out if c >= servers.MIN_WINDOW) or [servers.MIN_WINDOW]


def default_ctx(kind, model, st=None):
    """The last context used with this model, else what its setup chose, else 32K (or less when it cannot)."""
    st = load_state() if st is None else st
    last = (st.get("ctx") or {}).get(f"{kind}|{model.get('id')}")
    if last:
        return int(last)
    if model.get("ctx"):
        return int(model["ctx"])
    top = model.get("max_ctx")
    return min(DEFAULT_CTX, top) if top and top >= servers.MIN_WINDOW else DEFAULT_CTX


# ---------- processes ----------

def run(cmd, timeout=60, **kw):
    """A command's (exit code, output); never raises (a missing program is exit 127)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, **kw)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        return 124, str(e.stdout or "")
    except OSError as e:
        return 127, str(e)


def spawn(cmd, log=None, env=None, cwd=None, console=False):
    """Starts a server that outlives this process (its own console when it asks questions or shows progress)."""
    out = open(log, "ab") if log else subprocess.DEVNULL
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if console and os.name == "nt" else BACKGROUND
    try:
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT if log else out,
                                env=env, cwd=cwd, close_fds=True,
                                creationflags=flags if os.name == "nt" else 0,
                                **({} if os.name == "nt" else {"start_new_session": True}))
    finally:
        if log:
            out.close()


def listener(port):
    """The PID listening on a local TCP port, or None."""
    if os.name == "nt":
        code, out = run(["netstat", "-ano", "-p", "TCP"], 15)
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[3].upper() == "LISTENING" and parts[1].rsplit(":", 1)[-1] == str(port):
                with suppress(ValueError):
                    return int(parts[4])
        return None
    code, out = run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], 10)
    with suppress(ValueError, IndexError):
        return int(out.split()[0])
    return None


def kill(pid):
    if not pid:
        return
    if os.name == "nt":
        run(["taskkill", "/PID", str(pid), "/T", "/F"], 30)
        return
    import signal
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with suppress(OSError):
            os.killpg(os.getpgid(pid), sig)
        with suppress(OSError):
            os.kill(pid, sig)
        time.sleep(1.5)
        if not alive(pid):
            return


def alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        code, out = run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], 10)
        return f'"{pid}"' in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def port_of(kind):
    return next((p for p, k in servers.PORTS.items() if k == kind), 8080)


def free_port(kind, say):
    """Another model server on the port this one needs (llama.cpp uses 8080): stop it first."""
    port = port_of(kind)
    base = f"http://127.0.0.1:{port}/v1"
    if servers.port_down(base):
        return True
    other = servers.kind_of(base, timeout=2)
    if other == kind:
        return True
    if other not in KINDS:          # not a model server this file knows: never stopped from here
        say(f"port {port} is taken by another program (PID {listener(port) or '?'}): close it first")
        return False
    o = mine(base=base)
    if not o:                       # started by hand: left alone
        say(f"port {port} is taken by {servers.LABELS.get(other, other)}, started outside maxedcode: close it first")
        return False
    release(o, say)
    return wait_down(base, 30)


def make_room(base, label, say):
    """The same program on the port the start needs: closed when it was started from here, then the port must be
    free before the new one starts - else the old server's answer looked like the new one was ready at once (the
    window said "loaded" while the new model had not even begun). -> None, or the failure to return."""
    if servers.port_down(base):
        return None
    o = mine(base=base)
    if not o:
        return outside(label, _port(base))
    release(o, say)
    if not wait_down(base, 30):
        return _fail(f"the {label} started from here before still answers on port {_port(base)}: close its "
                     "window, then try again")
    return None


def wait_down(base, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if servers.port_down(base):
            return True
        time.sleep(1)
    return servers.port_down(base)


def wait_up(base, seconds, say, proc=None, log=None, what="the server", check=None):
    """Polls until the server answers (check(), else /v1/models) -> True; False on time out or when proc died."""
    start = time.monotonic()
    shown = ""
    while time.monotonic() - start < seconds:
        ok = False
        with suppress(Exception):
            ok = check() if check else servers.model_ids(base, timeout=2) is not None
        if ok:
            return True
        if proc is not None and proc.poll() is not None:     # the server itself ended before it was ready
            return False
        last = (tail(log, 1) or [""])[-1] if log else ""
        text = f"waiting for {what}… {int(time.monotonic() - start)} s" + (f" · {last[:140]}" if last else "")
        if text != shown:
            say(text)
            shown = text
        time.sleep(1.5)
    return False


def _ready(kind, base):
    """The server answers. One that asks for a key (401/403) is up too: the key is the Connection tab's
    business, not a start that never ends."""
    try:
        return servers.model_ids(base, timeout=2) is not None
    except urllib.error.HTTPError:
        return True


def console(command, cwd=None, title="maxedcode"):
    """Runs a start script or a command line as it is, in a console window of its own (the user sees what it
    prints and answers its questions); macOS / Linux: in the background, its output in a log."""
    path = Path(str(command).strip().strip('"'))
    is_file = path.is_file()
    cwd = cwd or (str(path.parent) if is_file else None)
    if os.name == "nt":
        title = title.replace('"', "'")
        if is_file and path.suffix.lower() == ".ps1":
            line = f'cmd /c start "{title}" powershell -NoExit -ExecutionPolicy Bypass -File "{path}"'
        else:
            # cmd /k keeps the window when the server ends with an error; ""…"" survives spaces in the path
            line = f'cmd /c start "{title}" cmd /k ""{path}""' if is_file else f'cmd /c start "{title}" cmd /k {command}'
        return spawn(line, cwd=cwd)
    cmd = ["sh", str(path)] if is_file and not os.access(path, os.X_OK) else [str(path)] if is_file else ["sh", "-c", command]
    return spawn(cmd, log=log_file("script"), cwd=cwd)


def script_start(kind, way, say):
    """A start script or command (found or the user's own): run as it is, then wait for the server at its
    address. The program that answers is asked which it is (an "other" way may be KoboldCpp, vLLM …)."""
    command = str(way.get("command") or "").strip()
    if not command:
        return _fail("this way has no command")
    path = Path(command.strip('"'))
    # a path (quoted, or one word with a folder in it) must exist; anything else is a command line
    quoted = command.startswith('"') and command.endswith('"') and command.count('"') == 2
    if (quoted or (" " not in command and ("\\" in command or "/" in command))) and not path.is_file():
        return _fail(f"the start script is not there: {command}")
    base = way.get("base") or (servers.default_base(kind) if kind in KINDS else "")
    if not base:
        return script_find(kind, way, say, command, path)
    if kind in KINDS and _port(base) == port_of(kind):
        if not free_port(kind, say):
            return _fail(f"port {port_of(kind)} is still taken")
        busy = make_room(base, servers.LABELS[kind], say)    # the same program runs: closed only when ours
        if busy:
            return busy
    elif not servers.port_down(base) and _ready(kind, base):
        say("it is already running")
        return _done(servers.kind_of(base, timeout=2) or (kind if kind in KINDS else ""), base, None)
    say(f"starting {way.get('name') or path.name} in its own window")
    label = servers.LABELS.get(kind) if kind in KINDS else "server"
    console(command, cwd=folder_of(way), title=f"{label} · {way.get('name') or path.stem}")
    remember(kind, way=way.get("id"))
    if not wait_up(base, WAIT.get(kind, 900), say, what=f"{label} at {base} (its window shows the progress)",
                   log=None if os.name == "nt" else log_file("script"), check=lambda: _ready(kind, base)):
        return _fail(f"nothing answered at {base}: see the script's window")
    return script_done(kind, base)


def folder_of(way):
    return way["cwd"] if way.get("cwd") and Path(way["cwd"]).is_dir() else None


def script_find(kind, way, say, command, path):
    """A script or a command whose address nobody typed: started, and the port that begins to answer is taken
    (kept in launch.json "way_base", so the next start sees when it already runs)."""
    key = f"{kind}|{way.get('id')}"
    last = (load_state().get("way_base") or {}).get(key)
    if last and not servers.port_down(last) and _ready(kind, last):
        say("it is already running")
        return script_done(kind, last)
    before = set(servers.listening_ports())
    name = way.get("name") or path.stem
    say(f"starting {name} in its own window")
    console(command, cwd=folder_of(way), title=name)
    remember(kind, way=way.get("id"))
    base = engines.new_server(before, WAIT[OTHER], say, name)
    if not base:
        return _fail("no model server appeared: see the script's window. If it was running before, choose it in "
                     "Settings -> Connection")
    st = load_state()
    st.setdefault("way_base", {})[key] = base
    save_state(st)
    return script_done(kind, base)


def script_done(kind, base):
    real = servers.kind_of(base, timeout=2) or (kind if kind in KINDS else "")
    model = None
    if real in servers.JIT_KINDS:
        on = servers.loaded_models(base, kind=real) or []
        model = on[0][0] if on else None
    return _done(real, base, model)


# ---------- LM Studio ----------

def lms_cli():
    saved = saved_path("lmstudio")
    if saved and Path(saved).name.lower().startswith("lms"):
        return saved
    h = Path.home()
    exe = "lms.exe" if os.name == "nt" else "lms"
    found = shutil.which("lms") or next((str(p) for p in (h / ".lmstudio" / "bin" / exe,
                                                          h / ".cache" / "lm-studio" / "bin" / exe) if p.is_file()), None)
    return found


def lms_folder():
    """LM Studio's model folder (its settings.json "downloadsFolder", else ~/.lmstudio/models)."""
    h = Path.home()
    with suppress(Exception):
        d = json.loads((h / ".lmstudio" / "settings.json").read_text(encoding="utf-8")).get("downloadsFolder")
        if d and Path(d).is_dir():
            return Path(d)
    return next((d for d in (h / ".lmstudio" / "models", h / ".cache" / "lm-studio" / "models") if d.is_dir()), None)


def lms_models():
    """The downloaded models. `lms ls` only while LM Studio's server runs: the lms command wakes LM Studio up
    (a look at Settings started it). Off: the list seen last time, else the .gguf files of its model folder
    (publisher/repo/file.gguf, the id `lms load` takes)."""
    base = servers.default_base("lmstudio")
    lms = lms_cli()
    models = []
    if not servers.port_down(base):
        if lms:
            code, out = run([lms, "ls", "--json"], 30)
            with suppress(ValueError):
                for m in json.loads(out[out.index("["):]):
                    if isinstance(m, dict) and m.get("modelKey") and m.get("type") in ("llm", "vlm", None):
                        models.append({"id": m["modelKey"], "name": m.get("displayName") or m["modelKey"],
                                       "size": m.get("sizeBytes"), "max_ctx": m.get("maxContextLength"),
                                       "vision": bool(m.get("vision")), "params": m.get("paramsString"),
                                       "quant": (m.get("quantization") or {}).get("name")})
        if not models:
            d = servers.get(servers.root(base) + "/api/v0/models")
            for m in (d or {}).get("data") or [] if isinstance(d, dict) else []:
                if isinstance(m, dict) and m.get("id") and m.get("type") in ("llm", "vlm", None):
                    models.append({"id": m["id"], "name": m["id"], "size": None, "max_ctx": m.get("max_context_length"),
                                   "vision": m.get("type") == "vlm", "quant": m.get("quantization")})
        if models:
            remember_quiet(lms_models=models)
        return models
    cached = load_state().get("lms_models")
    if isinstance(cached, list) and cached:
        return [m for m in cached if isinstance(m, dict) and m.get("id")]
    root = lms_folder()
    for path, size in gguf_files(roots=[root]) if root else []:
        rel = path.relative_to(root).as_posix()
        if rel.count("/") != 2:         # LM Studio's own layout only: publisher/repo/file.gguf
            continue
        models.append({"id": rel, "name": SHARD.sub(".gguf", path.name)[:-5], "size": size, "max_ctx": gguf_ctx(path),
                       "vision": any(x.name.lower().startswith("mmproj") for x in path.parent.glob("*.gguf"))})
    return models


def remember_quiet(**values):
    """Keeps values in launch.json without touching the last started program."""
    st = load_state()
    st.update(values)
    save_state(st)


def lms_start(model, ctx, say, opts=None, force=False):
    base = servers.default_base("lmstudio")
    lms = lms_cli()
    if not lms:
        return _fail("LM Studio's command `lms` is not found: open LM Studio once (it sets lms up), then try again")
    if not model:
        return _fail("pick a model")
    opts = opts or {}
    prev = mine("lmstudio", base)
    serve = bool(prev and prev.get("serve"))
    if servers.port_down(base):
        say("lms server start")
        run([lms, "server", "start"], 90)
        serve = True
        if not wait_up(base, 60, say, what="the LM Studio server"):
            return _fail("the LM Studio server did not start: open LM Studio -> Developer -> Start Server")
    on = servers.loaded_models(base, kind="lmstudio") or []
    same_opts = ((load_state().get("applied") or {}).get("lmstudio") or {}) == opts
    hit = next((m for m in on if servers.same_model(m[0], model)), None)
    if hit and not force and (not prev or not servers.same_model(prev.get("model"), hit[0]) or
                              ((hit[1] or 0) == int(ctx) and same_opts)):
        # loaded already: as asked, or by the user by hand (their load and its context are left as they are)
        say(f"{model} is already loaded" + (f" with {hit[1]} tokens" if hit[1] else ""))
        remember("lmstudio", model=model, ctx=ctx, way="builtin", opts=opts)
        return {**_done("lmstudio", base, hit[0]), "serve": serve}
    if prev and prev.get("model") and any(servers.same_model(prev["model"], m[0]) for m in on):
        say(f"lms unload {prev['model']} (loaded from here before)")
        run([lms, "unload", prev["model"]], 120)
    if on and not prev:
        say("LM Studio holds models loaded by hand: they stay")
    # one slot by default: the agent sends one request at a time, and LM Studio's default 4 slots took 4x the
    # cache memory (an 8B model at 32K spilled out of a 12 GB card and answered 20 tokens in 45 s)
    flags = opt_flags("lmstudio", opts)
    if "--parallel" in flags and "--parallel" not in run([lms, "load", "--help"], 20)[1]:
        i = flags.index("--parallel")
        del flags[i:i + 2]
    cmd = [lms, "load", model, "--context-length", str(ctx), *flags, "-y"]
    say("lms load " + " ".join(cmd[2:-1]))
    log = log_file("lmstudio")
    log.write_text("", encoding="utf-8")
    before = {(m[0].lower(), m[1]) for m in servers.loaded_models(base, kind="lmstudio") or []}
    proc = spawn(cmd, log=log)
    hit = lms_wait(base, model, proc, log, say, before)
    if not hit:
        return _fail("LM Studio did not load the model: " + (" | ".join(tail(log, 3)) or "no output"))
    remember("lmstudio", model=model, ctx=ctx, way="builtin", opts=opts, applied={**(load_state().get("applied") or {}), "lmstudio": opts})
    return {**_done("lmstudio", base, hit[0]), "serve": serve}


LMS_DONE = re.compile(r"loaded successfully|\b100(?:\.0+)?\s*%", re.I)
LMS_LAG = 10        # seconds LM Studio's model list may lag behind an `lms load` that has ended


def lms_wait(base, model, proc, log, say, before=()):
    """Waits for `lms load` -> the loaded (id, window), or None.

    Done when the model is in LM Studio's list as loaded and the load is over: `lms load` ended, or its output
    says it finished (the command could stay open after "Model loaded successfully", and the window showed
    "loading" for minutes over a model that was ready). A model that was already loaded before (the user's own
    copy) does not count until the command ended. After the command ended the list gets LMS_LAG seconds."""
    def find(fresh_only):
        on = [m for m in servers.loaded_models(base, kind="lmstudio") or []
              if servers.same_model(m[0], model) or m[0].startswith(model)]
        fresh = [m for m in on if (m[0].lower(), m[1]) not in before]
        return (fresh or ([] if fresh_only else on) or [None])[0]
    start, ended = time.monotonic(), None
    while time.monotonic() - start < WAIT["lmstudio"]:
        code = proc.poll()
        text = " ".join(tail(log, 3))
        if code is not None and ended is None:
            ended = time.monotonic()
        if code is not None or LMS_DONE.search(text):
            hit = find(fresh_only=code is None)
            if hit:
                return hit
            if code not in (None, 0) or (ended and time.monotonic() - ended > LMS_LAG):
                return None
        pct = re.findall(r"(\d+(?:\.\d+)?)\s*%", text)
        say(f"loading {model}… {int(time.monotonic() - start)} s", float(pct[-1]) if pct else None)
        time.sleep(1)
    return None


def lms_stop(say):
    lms = lms_cli()
    base = servers.default_base("lmstudio")
    if not lms:
        return False
    say("lms unload --all")
    run([lms, "unload", "--all"], 120)
    say("lms server stop")
    run([lms, "server", "stop"], 60)
    return wait_down(base, 20)


# ---------- Ollama ----------

def ollama_cli():
    if saved_path("ollama"):
        return saved_path("ollama")
    if os.name == "nt":
        return shutil.which("ollama") or next((str(p) for p in (
            Path(os.environ.get("LOCALAPPDATA", "-"), "Programs", "Ollama", "ollama.exe"),) if p.is_file()), None)
    return servers._which("ollama", "/Applications/Ollama.app/Contents/Resources/ollama")


def ollama_dir():
    return Path(servers.env_value("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")


def ollama_models():
    """Ollama's models, then the GGUF models of the model folders it does not have yet (imported at their start)."""
    have = ollama_own_models()
    return have + ollama_importable(have)


def ollama_own_models():
    base = servers.default_base("ollama")
    r = servers.root(base)
    models = []
    if not servers.port_down(base):
        d = servers.get(r + "/api/tags", timeout=5)
        for m in (d or {}).get("models") or [] if isinstance(d, dict) else []:
            if isinstance(m, dict) and m.get("name"):
                det = m.get("details") or {}
                models.append({"id": m["name"], "name": m["name"], "size": m.get("size"),
                               "params": det.get("parameter_size"), "quant": det.get("quantization_level"),
                               "max_ctx": None})

        def show(m):
            with suppress(Exception):
                info = servers.http(r + "/api/show", body={"model": m["id"]}, timeout=5) or {}
                for k, v in (info.get("model_info") or {}).items():
                    if k.endswith(".context_length") and isinstance(v, int):
                        m["max_ctx"] = v
                m["vision"] = "vision" in (info.get("capabilities") or [])
                m["levels"] = efforts.from_entry(info)
                if "embedding" in (info.get("capabilities") or []) and "completion" not in (info.get("capabilities") or []):
                    m["embed"] = True
        with cf.ThreadPoolExecutor(8) as pool:
            list(pool.map(show, models[:40]))
        return [m for m in models if not m.get("embed")]
    # the server is off: the downloaded models from the manifests (<registry>/<namespace>/<name>/<tag>), in
    # "manifests" or, since Ollama 0.13, "manifests-v2" (there the old folder stays empty: no model was seen)
    seen = set()
    for lib in (ollama_dir() / "manifests-v2", ollama_dir() / "manifests"):
        with suppress(OSError):
            for tag in sorted(lib.glob("*/*/*/*")):
                if not tag.is_file():
                    continue
                ns, name = tag.parent.parent.name, tag.parent.name
                full = f"{name}:{tag.name}" if ns == "library" else f"{ns}/{name}:{tag.name}"
                if full not in seen:
                    seen.add(full)
                    models.append({"id": full, "name": full, "size": ollama_size(tag), "max_ctx": ollama_ctx(tag)})
    return models


def ollama_size(manifest):
    """The size of a downloaded model: its model layers, as its manifest lists them (None when it cannot tell)."""
    with suppress(OSError, ValueError, TypeError, AttributeError):
        layers = json.loads(manifest.read_text(encoding="utf-8")).get("layers") or []
        size = sum(int(x.get("size") or 0) for x in layers if str(x.get("mediaType", "")).endswith(".model"))
        return size or None
    return None


def ollama_ctx(manifest):
    """The training context of a downloaded model: the header of its model layer, a GGUF file in blobs/."""
    with suppress(OSError, ValueError, TypeError, AttributeError):
        for layer in json.loads(manifest.read_text(encoding="utf-8")).get("layers") or []:
            if str(layer.get("mediaType", "")).endswith(".model"):
                return gguf_ctx(ollama_dir() / "blobs" / str(layer.get("digest", "")).replace(":", "-"))
    return None


# ---------- a GGUF model of the model folders, into Ollama ----------

def ollama_name(path):
    """The name a GGUF file gets in Ollama: its file name without the part number and ".gguf", in Ollama's letters
    ("Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00004.gguf" -> "qwen3.8-flash-next-ud-q4_k_xl")."""
    stem = SHARD.sub("", Path(path).name)
    stem = stem[:-5] if stem.lower().endswith(".gguf") else stem
    return re.sub(r"[^a-z0-9._-]+", "-", stem.lower()).strip("-.") or "model"


def gguf_parts(path):
    """Every file of a GGUF model in order: its parts when it is split, else the file itself."""
    p = Path(path)
    m = SHARD.search(p.name)
    return sorted(p.parent.glob(p.name[:m.start()] + "-*-of-*.gguf")) if m else [p]


def gguf_projector(path):
    """The vision projector next to a GGUF model (mmproj*.gguf), or None."""
    return next(iter(sorted(Path(path).parent.glob("mmproj*.gguf"))), None)


BLOB_MIN = 100_000_000      # bytes: a smaller file of Ollama's (a template, a license, a split's header) proves nothing


def ollama_importable(have):
    """GGUF models in the model folders that Ollama does not have yet: shown in its list, imported at their first
    start (ollama_import). One it has is left out: its first file is one of Ollama's blobs (a hard link, how the
    import makes it), or every part has the size of one of Ollama's model blobs (a copy imported by hand)."""
    names = {str(m["id"]).split(":")[0] for m in have}
    files, sizes = set(), set()
    with suppress(OSError):
        for blob in (ollama_dir() / "blobs").iterdir():
            st = blob.stat()
            if st.st_size > BLOB_MIN:
                files.add((st.st_dev, st.st_ino))
                sizes.add(st.st_size)
    out = []
    for path, size in gguf_files():
        with suppress(OSError):
            st = path.stat()
            big = [x.stat().st_size for x in gguf_parts(path) if x.stat().st_size > BLOB_MIN]
            if (st.st_dev, st.st_ino) in files or (big and all(size_ in sizes for size_ in big)):
                continue
            if ollama_name(path) in names or ollama_name(path) + "-mtp" in names:
                continue
            out.append({"id": str(path), "name": SHARD.sub("", path.name).removesuffix(".gguf"), "size": size,
                        "max_ctx": gguf_ctx(path), "vision": gguf_projector(path) is not None, "import": True})
    return out


# MTP heads (mtp-<model>-<quant>.gguf): a small extra file that lets a model draft several tokens at once (faster
# answers). Ollama takes one at the import (a DRAFT line of the Modelfile); models.json names it per model ("mtp", a
# path; "" = none) with its switch ("use_mtp", on by default), both changed by hand or in Start models.
QUANT_TAIL = re.compile(r"-(ud-)?(i?q\d[\w]*|f16|bf16|f32|mxfp4|nvfp4)$", re.I)


def mtp_files():
    """Every MTP head in the model folders."""
    out = []
    for root in gguf_dirs():
        for dirpath, dirnames, files in os.walk(root):
            if len(Path(dirpath).relative_to(root).parts) >= 5:
                dirnames[:] = []
            out += [Path(dirpath, f) for f in files if f.lower().startswith("mtp-") and f.lower().endswith(".gguf")]
    return sorted(dict.fromkeys(out))


def model_family(name):
    """A model's name without its quantization: "Qwen3.8-Flash-Next-UD-Q4_K_XL" -> "qwen3.8-flash-next"."""
    stem = SHARD.sub("", Path(str(name)).name)
    stem = re.sub(r"\.gguf$", "", stem, flags=re.I)
    return QUANT_TAIL.sub("", re.sub(r"^mtp-", "", stem, flags=re.I)).lower()


def mtp_for(name, heads):
    """The MTP head of a model among `heads`: the one of its family, or None."""
    family = model_family(name)
    return next((h for h in heads if family and model_family(h.name) == family), None)


def with_mtp(models, mine):
    """Ollama's models to import that an MTP head can speed up: "mtp" (the file: models.json's, else the one of its
    family in the model folders) and "use_mtp" (its switch, on unless turned off)."""
    rows = {r.get("id"): r for r in (mine.get("ollama") or {}).get("models") or [] if isinstance(r, dict)}
    heads = None
    for m in models:
        if not m.get("import"):
            continue
        row = rows.get(m["id"]) or {}
        path = row.get("mtp")
        if path is None:
            heads = mtp_files() if heads is None else heads
            path = mtp_for(m["name"], heads)
        if path and Path(str(path)).is_file():
            m["mtp"], m["use_mtp"] = str(path), row.get("use_mtp", True) is not False


def set_switch(kind, model, key, on):
    """A switch of a model in models.json: "use_mtp" (its MTP head) or "think" (reasoning)."""
    mine = read_models()
    rows = mine.setdefault(kind, {"label": servers.LABELS.get(kind) or kind, "models": []}).setdefault("models", [])
    row = next((r for r in rows if isinstance(r, dict) and r.get("id") == model), None)
    if row is None:
        row = {"id": model, "name": short_model(model), "found": True}
        rows.append(row)
    row[key] = bool(on)
    write_models(mine)


def with_thinking(programs, mine):
    """The models whose reasoning can be switched off: "reasoning", and "think" (the switch, on unless turned off).
    Known from the program ("levels": kept in models.json once the model has run) or from the model's name."""
    for e in programs:
        kept = {r.get("id"): r for r in (mine.get(e["kind"]) or {}).get("models") or [] if isinstance(r, dict)}
        for m in e.get("models") or []:
            row = kept.get(m["id"]) or {}
            levels = efforts.clean(row.get("levels")) or m.get("levels")
            if not levels and m.get("loaded") and e.get("running"):
                levels = _safe(lambda: efforts.detect(e["base"], "", (e.get("loaded") or {}).get("model") or "",
                                                      e["kind"].rpartition(":")[2]))
            if levels:
                m["levels"] = levels
            levels = levels or efforts.from_name(m.get("name") or m["id"]) or []
            if "none" in levels and len(levels) > 1:
                m["reasoning"], m["think"] = True, row.get("think") is not False


def thinking_off(base, model, kind):
    """Whether reasoning is switched off in Start models for the model the agent talks to."""
    if not is_local(base):
        return False
    st = load_state()
    o = ours(st)
    if not kind and o and str(o["base"]).rstrip("/") == str(base).rstrip("/"):
        kind = o.get("server") or o.get("kind") or ""
    for program, e in read_models().items():
        if not kind or program != kind and program.rpartition(":")[2] != kind:
            continue
        rows = [r for r in e.get("models") or [] if isinstance(r, dict) and r.get("id")]
        if kind in servers.JIT_KINDS:          # many models at one address: the request names the one
            row = next((r for r in rows if servers.same_model(r["id"], model)), None)
        else:                                  # one model at a time: the program's active one
            row = next((r for r in rows if r["id"] == e.get("active")), None)
        if row and row.get("think") is False:
            return True
    return False


def mtp_choice(path):
    """The MTP head a GGUF model is imported into Ollama with: its file when its switch is on, else None."""
    m = {"id": str(path), "name": SHARD.sub("", Path(path).name), "import": True}
    with_mtp([m], read_models())
    return Path(m["mtp"]) if m.get("use_mtp") else None


def _sha256(path, say, done, total):
    """A file's sha256 hex (Ollama names its blobs by it), with the progress of the whole import."""
    h = hashlib.sha256()
    step, shown = 64 << 20, -1
    with open(path, "rb") as f:
        while chunk := f.read(step):
            h.update(chunk)
            done += len(chunk)
            pct = int(done * 100 / max(total, 1))
            if pct != shown:
                shown = pct
                say(f"reading {path.name} for Ollama", pct)
    return h.hexdigest(), done


def ollama_import(path, say, mtp=None):
    """A GGUF model of the model folders into Ollama, under ollama_name(path). Its files become Ollama's blobs by
    hard links (no copy of a 100 GB model, as the Qwen4 import was made by hand); only on another disk does Ollama
    copy them, and only when the disk has room. Then `ollama create` writes the model: one FROM line per part (from
    the first part alone Ollama 0.40 refuses a split model: "has 1 shards, expected 4"), the vision projector next to
    it and, with mtp, its MTP head as DRAFT
    (the name then ends in "-mtp"; refused, the model goes in without it). -> (name, error)"""
    exe = ollama_cli()
    if not exe:
        return None, "the ollama program is not found"
    name = ollama_name(path) + ("-mtp" if mtp else "")
    projector = gguf_projector(path)
    files = gguf_parts(path) + ([projector] if projector else []) + ([Path(mtp)] if mtp else [])
    total = sum(f.stat().st_size for f in files)
    blobs = ollama_dir() / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    done, copies = 0, 0
    for f in files:
        digest, done = _sha256(f, say, done, total)
        blob = blobs / f"sha256-{digest}"
        if blob.exists():
            continue
        try:
            os.link(f, blob)
        except OSError:
            copies += f.stat().st_size            # another disk: Ollama copies it
    if copies and shutil.disk_usage(blobs).free < copies + (2 << 30):
        return None, f"Ollama's models are on another disk and it has no room for a copy ({copies >> 30} GB): {blobs}"
    folder = home() / "ollama-import"
    folder.mkdir(parents=True, exist_ok=True)
    modelfile = folder / f"{name}.Modelfile"
    lines = [f"FROM {x}" for x in [*gguf_parts(path), *([projector] if projector else [])]] + ([f"DRAFT {mtp}"] if mtp else [])
    modelfile.write_text("\n".join(lines) + "\n", encoding="utf-8")
    say(f"ollama create {name}")
    code, out = run([exe, "create", name, "-f", str(modelfile)], timeout=7200)
    if code != 0 and mtp:                         # an MTP head this Ollama does not take: the model without it
        say("without its MTP head: " + ((out.strip().splitlines() or [""])[-1])[:200])
        return ollama_import(path, say)
    if code != 0 and projector:                   # a projector this Ollama does not take: the model without it
        say("without its vision projector")
        modelfile.write_text("".join(f"FROM {x}\n" for x in gguf_parts(path)), encoding="utf-8")
        code, out = run([exe, "create", name, "-f", str(modelfile)], timeout=7200)
    if code != 0:
        return None, (out.strip().splitlines() or ["ollama create failed"])[-1][:300]
    say(f"{name} is in Ollama now")
    return name, ""


def ollama_kill():
    if os.name == "nt":
        for name in ("ollama app.exe", "ollama.exe"):
            run(["taskkill", "/IM", name, "/T", "/F"], 30)
    elif sys.platform == "darwin":
        run(["osascript", "-e", 'quit app "Ollama"'], 10)
        run(["pkill", "-f", "ollama serve"], 10)
    else:
        if run(["systemctl", "--user", "stop", "ollama"], 20)[0] != 0:
            run(["pkill", "-f", "ollama serve"], 10)
        pid = listener(11434)
        if pid:
            kill(pid)


def ollama_start(model, ctx, say, opts=None):
    base = servers.default_base("ollama")
    r = servers.root(base)
    exe = ollama_cli()
    if not model:
        return _fail("pick a model (none downloaded? in a terminal: ollama pull qwen3:8b)")
    env = {"OLLAMA_CONTEXT_LENGTH": str(ctx), **opt_env("ollama", opts)}
    keep = env.get("OLLAMA_KEEP_ALIVE") or "30m"
    # only for the `ollama serve` started here: the user's own environment is never written, so Ollama started
    # by hand (the tray, a terminal) runs with the user's own settings, as before
    say(" ".join(f"{k}={v}" for k, v in env.items()))
    applied = (load_state().get("applied") or {}).get("ollama")
    prev = mine("ollama", base)
    started = {"serve": bool(prev and prev.get("serve"))}

    def serve():
        if not exe:
            return False
        started["serve"] = True
        say("ollama serve")
        spawn([exe, "serve"], log=log_file("ollama"), env={**os.environ, **env})
        remember("ollama", applied={**(load_state().get("applied") or {}), "ollama": env})
        return wait_up(base, 60, say, what="Ollama", check=lambda: isinstance(servers.get(r + "/api/version"), dict))

    def load():
        if prev and prev.get("model") and not servers.same_model(prev["model"], model):
            with suppress(Exception):           # the one loaded from here before; the user's own stay
                servers.http(r + "/api/generate", body={"model": prev["model"], "keep_alive": 0}, timeout=60)
        say(f"loading {model}…")
        try:
            servers.http(r + "/api/generate", body={"model": model, "keep_alive": keep}, timeout=WAIT["ollama"])
        except urllib.error.HTTPError as e:
            return str(e.read().decode("utf-8", "replace") or e)[:300]
        except Exception as e:
            # the answer can time out on a slow disk while Ollama goes on loading: it counts once it is loaded
            return "" if loaded() else str(e)[:300]
        return ""

    def loaded():
        return next((m for m in servers.loaded_models(base, kind="ollama") or [] if servers.same_model(m[0], model)), None)

    def window():
        hit = loaded()
        return hit[1] if hit else None

    if servers.port_down(base) and not serve():
        return _fail("Ollama did not start: start it from the Start menu (or: ollama serve)")
    if str(model).lower().endswith(".gguf"):          # a GGUF file of the model folders: into Ollama first
        off = any(r.get("id") == str(model) and r.get("think") is False
                  for r in (read_models().get("ollama") or {}).get("models") or [] if isinstance(r, dict))
        model, err = ollama_import(model, say, mtp_choice(model))
        if err:
            return _fail(f"Ollama did not import the model: {err}")
        if off:                                       # the switch goes along to the name it has in Ollama now
            set_switch("ollama", model, "think", False)
    err = load()
    # the window is read back; the other variables only take effect at a start of the server
    other = {k: v for k, v in env.items() if k != "OLLAMA_CONTEXT_LENGTH"}
    stale = applied is not None and {k: v for k, v in applied.items() if k != "OLLAMA_CONTEXT_LENGTH"} != other
    if not err and ((window() or 0) != int(ctx) or stale) and not started["serve"]:
        # an Ollama started by hand keeps its own settings
        say(f"Ollama was started outside maxedcode: it keeps its own settings (context {window() or '?'})")
    elif not err and ((window() or 0) != int(ctx) or stale):
        say("Ollama runs with other settings: restarting it with these")
        ollama_kill()
        wait_down(base, 20)
        if not serve():
            return _fail("Ollama did not start again: start it from the Start menu")
        err = load()
    if err:
        return _fail(f"Ollama did not load {model}: {err}")
    remember("ollama", model=model, ctx=ctx, way="builtin", opts=opts or {})
    return {**_done("ollama", base, model), "serve": started["serve"]}


def ollama_stop(say):
    base = servers.default_base("ollama")
    r = servers.root(base)
    for m, _ in servers.loaded_models(base, kind="ollama") or []:
        say(f"unloading {m}")
        with suppress(Exception):
            servers.http(r + "/api/generate", body={"model": m, "keep_alive": 0}, timeout=60)
    say("stopping Ollama")
    ollama_kill()
    return wait_down(base, 20)


# ---------- llama.cpp ----------

def llama_cli():
    saved = saved_path("llamacpp") or load_state().get("llama_server")
    if saved and Path(saved).is_file():
        return saved
    return shutil.which("llama-server") or (servers._which("llama-server") if os.name != "nt" else None)


def gguf_dirs():
    h = Path.home()
    dirs = [h / ".lmstudio" / "models", h / ".cache" / "lm-studio" / "models", h / ".cache" / "llama.cpp",
            h / ".cache" / "huggingface" / "hub", h / "models", h / "Models"]
    with suppress(Exception):
        lms = json.loads((h / ".lmstudio" / "settings.json").read_text(encoding="utf-8"))
        if lms.get("downloadsFolder"):
            dirs.insert(0, Path(lms["downloadsFolder"]))
    st = load_state()
    # the folders added by hand, and the ones with model files the search of the disks found (find_programs): GGUF
    # files kept in a folder of one's own (C:\LocalModels\models) were listed for an own engine, never for llama.cpp
    dirs += [Path(d) for d in st.get("gguf_dirs", [])] + [Path(d) for d in st.get("model_dirs") or []]
    seen, out = set(), []
    for d in dirs:
        key = str(d).lower()
        if key not in seen and d.is_dir():
            seen.add(key)
            out.append(d)
    return out


SHARD = re.compile(r"-(\d{5})-of-\d{5}\.gguf$", re.I)


def gguf_files(limit=200, roots=None):
    """GGUF models on this PC: no vision projectors (mmproj) and no draft heads (mtp-...: they speed up a model, they
    run nothing alone); a split model once, by its first part, with the size of all its parts. A folder found inside
    another one listed too is not counted twice."""
    found, seen = [], set()
    for root in gguf_dirs() if roots is None else roots:
        for dirpath, dirnames, files in os.walk(root):
            if len(Path(dirpath).relative_to(root).parts) >= 5:
                dirnames[:] = []
            for f in files:
                low = f.lower()
                if not low.endswith(".gguf") or "mmproj" in low or low.startswith("mtp-"):
                    continue
                m = SHARD.search(f)
                if m and m.group(1) != "00001":
                    continue
                p = Path(dirpath, f)
                if str(p).lower() in seen:
                    continue
                with suppress(OSError):
                    size = p.stat().st_size
                    if m:                             # all its parts: the first one alone is often only its header
                        stem = f[:m.start()]
                        size = sum(x.stat().st_size for x in Path(dirpath).glob(stem + "-*-of-*.gguf"))
                    if size > 50_000_000 or m:
                        seen.add(str(p).lower())
                        found.append((p, size))
            if len(found) >= limit:
                break
    return found


def model_ctx(path):
    """The context a model file was trained for (a GGUF or a Basalt file), or None."""
    low = str(path).lower()
    if low.endswith(".gguf"):
        return gguf_ctx(path)
    if low.endswith(".basalt"):
        return basalt_ctx(path)
    return None


def basalt_ctx(path):
    """The training context of a Basalt model file (<arch>.context_length in its "meta" part), or None.
    The file starts with "BASALTMF", the format version and the number of parts; from byte 64 a table of 128 bytes
    per part: its name (64 bytes), offset and size. "meta" is JSON with the GGUF keys of the model."""
    with suppress(Exception), open(path, "rb") as f:
        magic, _version, count = struct.unpack("<8sII", f.read(16))
        if magic != b"BASALTMF":
            return None
        f.seek(64)
        for _ in range(min(count, 64)):
            part = f.read(128)
            if part[:64].split(b"\0")[0] == b"meta":
                offset, size = struct.unpack("<QQ", part[64:80])
                f.seek(offset)
                found = re.search(rb'"[\w.]*\.context_length"\s*:\s*(\d+)', f.read(min(size, 1 << 20)))
                return int(found.group(1)) if found else None
    return None


def gguf_ctx(path):
    """The training context of a GGUF model (<arch>.context_length in its header), or None."""
    def read_str(f):
        n, = struct.unpack("<Q", f.read(8))
        return f.read(n).decode("utf-8", "replace")
    sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
    fmt = {4: "<I", 5: "<i", 10: "<Q", 11: "<q"}

    def skip(f, t):
        if t == 8:
            read_str(f)
        elif t == 9:
            sub, n = struct.unpack("<IQ", f.read(12))
            if sub in sizes:
                f.seek(sizes[sub] * n, 1)
            else:
                for _ in range(n):
                    skip(f, sub)
        else:
            f.seek(sizes[t], 1)
    with suppress(Exception), open(path, "rb") as f:
        if f.read(4) != b"GGUF":
            return None
        f.read(4 + 8)
        count, = struct.unpack("<Q", f.read(8))
        for _ in range(min(count, 64)):
            key = read_str(f)
            t, = struct.unpack("<I", f.read(4))
            if key.endswith(".context_length") and t in fmt:
                return struct.unpack(fmt[t], f.read(struct.calcsize(fmt[t])))[0]
            skip(f, t)
    return None


def gguf_source(path):
    """Where a model file comes from, said shortly: LM Studio's folder, the Hugging Face / llama.cpp cache, or
    the folder itself."""
    h = Path.home()
    names = [(lms_folder(), "LM Studio"), (h / ".lmstudio" / "models", "LM Studio"),
             (h / ".cache" / "lm-studio" / "models", "LM Studio"),
             (h / ".cache" / "huggingface" / "hub", "Hugging Face"), (h / ".cache" / "llama.cpp", "llama.cpp cache")]
    for root, name in names:
        with suppress(ValueError, TypeError):
            Path(path).relative_to(root)
            return name
    return str(Path(path).parent)


def llama_models():
    """The .gguf models llama-server can run: every model file of the usual folders and the user's own."""
    seen = set()
    out = []
    for p, size in gguf_files():
        if (p.name.lower(), size) in seen:     # the same file in two folders: once
            continue
        seen.add((p.name.lower(), size))
        out.append({"id": str(p), "name": SHARD.sub(".gguf", p.name)[:-5], "size": size, "max_ctx": gguf_ctx(p),
                    "vision": any("mmproj" in x.name.lower() for x in p.parent.glob("*.gguf")),
                    "path": str(p.parent), "where": gguf_source(p)})
    return out


def add_gguf_dir(path):
    """An own folder of .gguf models for llama.cpp (Settings -> Start models -> llama.cpp -> + Models folder)."""
    d = Path(str(path or "").strip().strip('"'))
    if not d.is_dir():
        return False
    st = load_state()
    dirs = [x for x in st.get("gguf_dirs", []) if str(x).lower() != str(d).lower()]
    st["gguf_dirs"] = [str(d)] + dirs
    save_state(st)
    return True


def llama_start(model, ctx, say, opts=None):
    base = servers.default_base("llamacpp")
    exe = llama_cli()
    if not exe:
        return _fail("llama-server is not found: download llama.cpp (llama-server) and put it on PATH, "
                     "or add your own way to start it")
    if not model or not Path(model).is_file():
        return _fail("pick a .gguf model file")
    if not free_port("llamacpp", say):
        return _fail("port 8080 is still taken")
    busy = make_room(base, "llama-server", say)
    if busy:
        return busy
    opts = opts or {}
    cmd = [exe, "-m", model, "-c", str(ctx), "--host", "127.0.0.1", "--port", "8080", "--jinja"]
    flags = opt_flags("llamacpp", opts)
    code, helptext = run([exe, "--help"], 20)
    if "-ngl" not in flags and "--fit" not in helptext:     # older builds put nothing on the GPU unless asked
        cmd += ["-ngl", "999"]
    kv = opt(opts, "llamacpp", "kv")
    if kv:
        cmd += ["-ctk", kv, "-ctv", kv]
    proj = sorted(Path(model).parent.glob("*mmproj*.gguf"))
    if proj and opt(opts, "llamacpp", "vision") != "off":
        cmd += ["--mmproj", str(proj[0])]
    cmd += flags
    log = log_file("llamacpp")
    log.write_text("", encoding="utf-8")
    say(" ".join(Path(x).name if i in (0, 2) else x for i, x in enumerate(cmd)))
    proc = spawn(cmd, log=log, env={**os.environ, **opt_env("llamacpp", opts)})
    remember("llamacpp", model=model, ctx=ctx, way="builtin", opts=opts, pid=proc.pid)
    if not wait_up(base, WAIT["llamacpp"], say, proc=proc, log=log, what="llama-server to load the model",
                   check=lambda: (servers.get(servers.root(base) + "/health") or {}).get("status") == "ok"):
        return _fail("llama-server did not start: " + " | ".join(tail(log, 3)))
    return _done("llamacpp", base, None)


def llama_stop(say):
    base = servers.default_base("llamacpp")
    pid = (load_state().get("pid") or {}).get("llamacpp")
    if pid and alive(pid):
        say(f"stopping llama-server (PID {pid})")
        kill(pid)
    if not servers.port_down(base) and servers.kind_of(base, timeout=2) == "llamacpp":
        kill(listener(8080))
    return wait_down(base, 20)


# ---------- all of them ----------

from . import engines, fit, warmup  # noqa: E402  (here: engines uses the helpers above while it loads)

MODELS = {"lmstudio": lms_models, "ollama": ollama_models, "llamacpp": llama_models}
START = {"lmstudio": lms_start, "ollama": ollama_start, "llamacpp": llama_start}
STOP = {"lmstudio": lms_stop, "ollama": ollama_stop, "llamacpp": llama_stop}
CLI = {"lmstudio": lms_cli, "ollama": ollama_cli, "llamacpp": llama_cli}
OTHER_KINDS = [k for k in dict.fromkeys(servers.PORTS.values()) if k not in KINDS]    # vLLM, KoboldCpp, Jan …


def status():
    """What runs on the usual ports now: {kind: describe() + "base"} (8080 is Strata or llama.cpp: asked which).
    The other servers (vLLM, KoboldCpp, Jan, text-generation-webui) under their own kinds; a second one of a kind
    and one of no known kind under "other-<address>"."""
    out = {}

    def add(info, kind):
        out["other-" + info["base"] if not kind or kind in out else kind] = info

    def one(port):
        base = f"http://127.0.0.1:{port}/v1"
        if servers.port_down(base):
            return None
        kind = servers.PORTS[port]
        info = servers.describe(base, kind="" if port == 8080 else kind, timeout=3)
        return {**info, "base": base} if info.get("online") else None
    others = [p for p in servers.listening_ports() if p not in servers.PORTS]
    with cf.ThreadPoolExecutor(max(1, min(32, len(servers.PORTS) + len(others)))) as pool:
        usual = list(pool.map(one, servers.PORTS))
        extra = list(pool.map(lambda port: servers._probe_other(port, "", 0.3), others))     # see servers.running
        for port, info in zip(servers.PORTS, usual):
            if info:
                add(info, info["kind"] or servers.PORTS[port])
        for x in extra:
            if x:
                add({**servers.describe(x["base"], kind=x["kind"], timeout=3), "base": x["base"]}, x["kind"])
    return out


def follow_target(base):
    """base is on this PC and does not answer, and exactly one other model server runs here (started from its
    own window, a script, the tray): that one {"kind", "base", "model", "label"}, else None. The CLI and the
    window switch the agent to it."""
    host = servers.host_of(base)
    if host not in ("127.0.0.1", "localhost", "::1"):
        return None
    if not servers.port_down(base) and servers.model_ids(base, timeout=2) is not None:
        return None
    on = {k: v for k, v in status().items() if v["base"].rstrip("/") != str(base).rstrip("/")}
    if len(on) != 1:
        return None
    kind, info = next(iter(on.items()))
    model = info.get("model") if kind in servers.JIT_KINDS else None
    if kind in servers.JIT_KINDS and not model:      # LM Studio / Ollama with nothing loaded: nothing to follow
        return None
    kind = kind if kind in servers.LABELS else ""       # status() names a server of no known kind by its address
    return {"kind": kind, "base": info["base"], "model": model, "label": servers.LABELS[kind]}


def ways(kind, st=None, cli=None):
    """The ways to start a program, in the order they are offered: the builtin start, the start scripts found
    on the disks, the user's own ways."""
    st = load_state() if st is None else st
    out = []
    if kind in KINDS and cli:
        out.append({"id": "builtin", "type": "builtin", "source": "builtin"})
    if engines.is_engine(kind):
        e = engines.get(kind, st)
        out += engines.ways(e, st) if e else []
    for w in own_ways(st):
        if w["kind"] == kind:
            out.append({**w, "source": "own"})
    return out


def way_by_id(kind, way_id, st=None):
    return next((w for w in ways(kind, st, cli=True) if w["id"] == way_id), None)


def catalog():
    """Every program this window can start: installed or not, running or not, its ways, models and settings."""
    st = load_state()
    found = {x["kind"]: x for x in servers.installed()}
    by_hand = read_models()
    with cf.ThreadPoolExecutor(8) as pool:
        running = pool.submit(status)
        lists = {k: pool.submit(_safe, MODELS[k]) for k in KINDS}
        clis = {k: pool.submit(_safe, CLI[k]) for k in KINDS}
        running = running.result()
        result = []
        for kind in KINDS:
            info = running.get(kind)
            models = lists[kind].result() or []
            models += own_models(kind, models, by_hand)
            if kind == "ollama":
                with_mtp(models, by_hand)
            cli = clis[kind].result()
            loaded = {}
            if info:
                on = servers.loaded_models(info["base"], kind=kind) if kind in servers.JIT_KINDS else None
                name = on[0][0] if on else info.get("model")
                loaded = {"model": name, "ctx": (on[0][1] if on else None) or info.get("ctx")}
            for m in models:
                m["ctxs"] = ctx_options(m.get("max_ctx"), m.get("ctx"), (st.get("ctx") or {}).get(f"{kind}|{m['id']}"))
                m["pick_ctx"] = default_ctx(kind, m, st)
                m["loaded"] = bool(loaded.get("model")) and (servers.same_model(loaded["model"], m["id"])
                                                             or str(loaded["model"]).startswith(m["id"])
                                                             or m["id"].lower() in str(loaded["model"]).lower())
            w = ways(kind, st, cli)
            entry = {"kind": kind, "label": servers.LABELS[kind], "about": ABOUT[kind],
                     "installed": bool(kind in found or cli), "running": bool(info),
                     "base": (info or {}).get("base") or servers.default_base(kind), "can_start": bool(cli) or len(w) > 0,
                     "path": saved_path(kind) or (str(cli[-1]) if isinstance(cli, list) else cli) or "",
                     "loaded": loaded, "models": models, "download": DOWNLOAD[kind],
                     "how": (found.get(kind) or {}).get("how", ""), "ways": w,
                     "last_way": (st.get("way") or {}).get(kind) or "",
                     "last_model": (st.get("model") or {}).get(kind),
                     "options": options(kind), "opts": (st.get("opts") or {}).get(kind) or {}}
            if kind == "llamacpp":
                entry["dirs"] = [str(d) for d in gguf_dirs()]
            if kind == "ollama" and not models:
                entry["hint"] = "ollama pull qwen3:8b"
            result.append(entry)
        entries = [pool.submit(_safe, lambda e=e: engines.entry(e, st, running)) for e in engines.every(st)]
        mine_now = [x.result() for x in entries if x.result()]
        for e in mine_now:                  # an engine's models written into models.json by hand
            for m in own_models(e["kind"], e.get("models") or [], by_hand):
                m["ctxs"] = ctx_options(m.get("max_ctx"), (st.get("ctx") or {}).get(f"{e['kind']}|{m['id']}"))
                m["pick_ctx"] = default_ctx(e["kind"], m, st)
                e.setdefault("models", []).append(m)
        result += mine_now
        # any other server: the user's own ways; what runs on the other usual ports
        taken = {str(e["base"]).rstrip("/") for e in mine_now if e["running"]}
        others = [dict(v, kind=(v.get("kind") or "") if k.startswith("other-") else k) for k, v in running.items() if k not in KINDS and str(v["base"]).rstrip("/") not in taken]
        w = ways(OTHER, st)
        result.append({"kind": OTHER, "label": "", "about": ABOUT[OTHER], "installed": True,
                       "running": bool(others), "base": others[0]["base"] if others else "",
                       "can_start": bool(w), "loaded": {"model": others[0].get("model"), "ctx": others[0].get("ctx"),
                                                        "label": servers.LABELS.get(others[0]["kind"], "")} if others else {},
                       "running_list": [{"kind": o["kind"], "label": servers.LABELS.get(o["kind"], o["kind"]) if o["kind"] else "",
                                         "base": o["base"], "model": o.get("model"), "ctx": o.get("ctx")} for o in others],
                       "models": [], "ways": w, "last_way": (st.get("way") or {}).get(OTHER) or "",
                       "options": [], "opts": {}, "download": ""})
    o = mine()
    for e in result:
        if e["running"]:
            e["by_app"] = bool(o and (e["kind"] == o.get("kind") or str(e.get("base")).rstrip("/") == str(o["base"]).rstrip("/")))
    names = {e["kind"]: e["label"] for e in result}
    with_thinking(result, by_hand)
    write_models_list([e for e in result if e["kind"] != OTHER], st)
    return {"servers": result, "last": st.get("kind") or "", "searched": bool(st.get("searched")),
            "recent": [{**r, "label": names[r["kind"]]} for r in st.get("recent") or []
                       if isinstance(r, dict) and names.get(r.get("kind")) and (not r.get("model") or Path(r["model"]).exists()
                                                                                or r["kind"] in servers.JIT_KINDS)],
            "ours": {"kind": o.get("kind"), "label": names.get(o.get("kind")) or servers.LABELS.get(o.get("server"), o.get("server") or ""),
                     "base": o["base"], "model": o.get("model")} if o else None}


def _safe(fn):
    with suppress(Exception):
        return fn()
    return None


def _fail(error):
    return {"done": True, "ok": False, "error": error}


def _done(kind, base, model):
    return {"done": True, "ok": True, "kind": kind, "base": base, "model": model}


def use(result):
    """A started server becomes the agent's: the address, the kind, and the model a request names (LM Studio /
    Ollama load whatever is named; llama.cpp serves one model: auto)."""
    with suppress(Exception):
        from ..settings import appsettings
        appsettings.apply({"base_url": result["base"], "server": (result["kind"] if result["kind"] != OTHER else "") or None,
                           "model": result.get("model") if result["kind"] in servers.JIT_KINDS else None})
        return True
    return False


def before_start(cat, kind, way=None, model=None, ctx=None, opts=None):
    """What a start of this program would meet, asked about before it (the window and /local): the model servers that
    hold a model now, each with "by_app" (started from here), "ends" (the start closes it by itself) - and "beside":
    the others can stay while the new one runs, which they cannot when they answer where it has to. "fit": the memory the model
    takes with this context and what this PC has (fit.look), None when the model is no file. cat: catalog()."""
    programs = {x["kind"]: x for x in cat["servers"]}
    x = programs.get(kind) or {}
    builtin = not way or way == "builtin"
    w = {} if builtin else next((w for w in x.get("ways") or [] if w["id"] == way), {})
    engine = x.get("engine") or {}
    target = w.get("base") or (servers.default_base(kind) if kind in KINDS else
                               engine.get("base") if builtin and "{port}" not in str(engine.get("command")) else "")
    o, on, seen = cat.get("ours") or {}, [], set()
    for p in programs.values():
        rows = p.get("running_list") if p["kind"] == OTHER else [{**p["loaded"], "base": p["base"]}] if p["running"] else []
        for r in rows or []:
            port = _port(r["base"])
            if port in seen or (p["kind"] in servers.JIT_KINDS and not r.get("model")):
                continue                # LM Studio / Ollama with nothing loaded: they hold no memory
            seen.add(port)
            by_app = _port(o.get("base")) == port and (not o.get("model") or servers.same_model(o["model"], r.get("model") or ""))
            same = _port(target) == port and not (builtin and kind == p["kind"] and kind in servers.JIT_KINDS)
            ends = by_app and not (same and kind == OTHER)      # an own way whose server answers is not started again
            on.append({"kind": p["kind"], "base": r["base"], "label": r.get("label") or p["label"] or f"127.0.0.1:{port}", "model": short_model(r.get("model") or ""),
                       "ctx": r.get("ctx"), "by_app": by_app, "ends": ends, "same": same})
    return {"running": on, "beside": not any(r["same"] and not r["ends"] for r in on),
            "fit": fit.look(model, int(ctx or 0), (opts or {}).get("kv") or "", beside=not on) if builtin else None}


def start(kind, model=None, ctx=None, script=None, say=None, way=None, opts=None, close=None):
    """Starts a program one of its ways (way: an id from ways(); none: the builtin start, or script). close: the running
    servers ({"kind", "base"}) the person chose to close first, theirs too; one that stays up ends the start."""
    say = say or (lambda text, pct=None: None)
    engine = engines.get(kind) if engines.is_engine(kind) else None
    if kind not in START and kind != OTHER and not engine:
        return _fail(f"{kind or 'this server'} is not started from here")
    if servers.offline():
        return _fail("offline (MAXEDCODE_OFFLINE)")
    ctx = int(ctx or DEFAULT_CTX)
    w = {"id": "", "type": "script", "command": script, "name": Path(str(script)).stem} if script else \
        way_by_id(kind, way) if way and way != "builtin" else None
    if way and way != "builtin" and not w:
        return _fail("this way to start is gone: pick another one")
    if engine and not w and not engines.templated(engine):
        w = engines.ways(engine)[0]
    target = (w.get("base") if w else None) or (servers.default_base(kind) if kind in KINDS else "")
    for old in close or []:
        if not servers.port_down(old["base"]):
            say(f"closing the server at {old['base']}")
            ended = stop(old.get("kind"), say, base=old["base"])
            if not ended["ok"]:
                return _fail(f"the server at {old['base']} was not closed: {ended['text']}")
    try:
        prev = mine()
        # an engine is always started anew (another model, context or flags): its last start makes room too
        if prev and (engine or str(prev["base"]).rstrip("/").lower() != str(target).rstrip("/").lower()):
            release(prev, say)          # another program started from here: it makes room for this one
        if w:
            if script:
                remember(kind, script=script)
            result = script_start(kind, w, say)
        elif engine:
            result = engines.start(engine, model, ctx, say, opts=opts or {})
        elif kind == OTHER:
            result = _fail("add your own way to start this server: its command and address")
        else:
            result = START[kind](model, ctx, say, opts=opts or {})
    except Exception as e:            # a broken install must end the job with words, not a traceback
        result = _fail(f"{type(e).__name__}: {e}")
    if result.get("ok"):
        keep_ours({"kind": kind, "server": result["kind"], "base": result["base"],
                   "model": result.get("model") if result["kind"] in servers.JIT_KINDS else None,
                   "serve": result.pop("serve", kind not in servers.JIT_KINDS)})
        live = servers.describe(result["base"], kind=result["kind"] if result["kind"] != OTHER else "",
                                model=result.get("model"))
        # "other" is a way to start, not a server kind: saved as one, it kept the window from being read
        result["kind"] = live.get("kind") or (result["kind"] if result["kind"] != OTHER else "")
        result["ctx"] = live.get("loaded_ctx") or live.get("ctx") or (ctx if not w else None)
        result["model"] = result.get("model") or live.get("model") or live.get("use")
        result["saved"] = use(result)
        keep_recent({"kind": kind, "way": (w or {}).get("id") or "builtin", "name": (w or {}).get("name") or "",
                     "model": None if w else model, "ctx": None if w else ctx})
    return result


def keep_recent(start_):
    """The last starts that worked, newest first: one click each at the top of the launcher."""
    st = load_state()
    key = lambda r: (r.get("kind"), r.get("way"), r.get("model"))
    st["recent"] = ([start_] + [r for r in st.get("recent") or [] if isinstance(r, dict) and key(r) != key(start_)])[:6]
    save_state(st)


def stop(kind, say=None, base=None):
    """Stops a program (its own way: `lms server stop`, `ollama` …); a server of another kind at an address:
    the process listening there."""
    say = say or (lambda text, pct=None: None)
    try:
        engine = engines.get(kind) if engines.is_engine(kind) else None
        if kind in STOP:
            ok = STOP[kind](say)
        elif engine:
            ok = engines.stop(engine, base, say)
        elif base:
            kind_now = servers.kind_of(base, timeout=2)
            if kind_now in STOP and (kind_now != "llamacpp" or _port(base) == port_of("llamacpp")):
                ok = STOP[kind_now](say)
            else:
                port = _port(base)
                pid = listener(port) if port else None
                if pid:
                    say(f"stopping the server on port {port} (PID {pid})")
                    kill(pid)
                ok = wait_down(base, 20)
        else:
            return {"ok": False, "text": f"{kind} is not stopped from here"}
    except Exception as e:
        return {"ok": False, "text": f"{type(e).__name__}: {e}"}
    if ok:
        forget_ours(None if base else kind, base)
    return {"ok": bool(ok), "text": "stopped" if ok else "it still answers"}


# ---------- the model server in the settings is not running (the terminal and the window say so alike) ----------

def is_local(url):
    """The address is on this computer (a model server started here can answer there)."""
    return servers.host_of(url) in ("127.0.0.1", "localhost", "::1")


def is_down(base):
    """The model server at base is on this computer and takes no connection at all (0.5 s to tell, port_down).
    Never in offline mode: tests and --print there ask no server."""
    return not servers.offline() and is_local(base) and servers.port_down(base)


def current_server():
    """The model server the agent uses now -> (base_url, kind)"""
    return server_settings()[:2]


def server_settings():
    """The model server the agent uses now, read fresh (a window's server runs for days while its settings change):
    AGENT_BASE_URL, configs/settings.json, configs/connection.json, as config.py orders them.
    -> (base_url, kind, key, model or None)"""
    from ..settings import configs

    def read(file):
        with suppress(Exception):
            return json.loads(file.read_text(encoding="utf-8-sig")) or {}
        return {}
    user, cfg = read(configs.SETTINGS), read(configs.SERVER)
    base = os.environ.get("AGENT_BASE_URL") or user.get("base_url") or cfg.get("base_url") or ""
    kind = os.environ.get("AGENT_SERVER") or user.get("server") or cfg.get("server") or ""
    key = os.environ.get("AGENT_API_KEY") or user.get("api_key") or cfg.get("api_key") or ""
    model = os.environ.get("AGENT_MODEL") or user.get("model") or cfg.get("model") or None
    return str(base), str(kind).strip().lower(), str(key), model


def server_program(programs, base, kind):
    """The program of the model server in the settings, among catalog()'s: the one of that kind (Basalt is
    "auto:basalt" there), else one that is here and serves at that address; None when no program here starts it.
    The kind comes first: llama.cpp and Basalt both serve at 127.0.0.1:8080 by default."""
    def same(a, b):
        return str(a or "").rstrip("/").replace("localhost", "127.0.0.1") == str(b or "").rstrip("/").replace("localhost", "127.0.0.1")
    return next((x for x in programs if kind and (x["kind"] == kind or x["kind"].endswith(":" + kind))), None) or \
        next((x for x in programs if (x["installed"] or x["ways"]) and same(x.get("base"), base)), None)


def restart_offer(base, kind):
    """What can start the model server in the settings again: its program here and its last start (launch.json).
    The label names the program that serves the address: a guessed kind (Basalt answers KoboldCpp's requests too)
    would name another one. -> {"label", "base", "program": catalog entry or None, "again": a recent start or None}"""
    if not load_state().get("searched"):          # once: the programs and models on the disks
        find_programs()
    cat = catalog()
    x = server_program(cat["servers"], base, kind)
    again = next((r for r in cat.get("recent") or [] if x and r.get("kind") == x["kind"]), None)
    return {"label": (x and x["label"]) or servers.LABELS.get(kind) or "", "base": base, "program": x, "again": again}


def down_answer():
    """For the window (launch.py down): whether the agent's model server is off here, and what starts it again."""
    from ..settings import configs
    base, kind = current_server()
    if not is_down(base):
        return {"down": False, "base": base}
    offer = restart_offer(base, kind)
    x, again = offer["program"], offer["again"]
    return {"down": True, "label": offer["label"], "base": base, "settings": str(configs.SERVER), "configs": str(configs.DIR),
            "program": x and (x["installed"] or bool(x["ways"])) and {"kind": x["kind"], "label": x["label"]} or None,
            "again": again and {**{k: again.get(k) for k in ("kind", "label", "way", "model", "name", "ctx")},
                                "what": short_model(again.get("model") or again.get("name") or again.get("label"))}}


def short_model(model):
    """A model as people name it: "C:\\models\\Mistral-5-Nano.basalt" -> "Mistral-5-Nano"; a name stays as it is."""
    text = str(model or "")
    path = PureWindowsPath(text)             # reads / and \\ alike, on every system
    if "/" in text.replace("\\", "/") and path.suffix:
        return path.stem
    return text


def main(argv):
    command = argv[1] if len(argv) > 1 else "get"
    body = {}
    if command in ("start", "stop", "set"):
        with suppress(ValueError):
            body = json.loads(sys.stdin.read() or "{}")

    if command == "down":
        print(json.dumps(down_answer(), ensure_ascii=False))
        return 0
    if command == "stop-ours":          # the window closed and its model goes too (webapp.server)
        stop_ours()
        return 0

    def say(text, pct=None):
        print(json.dumps({"text": text, **({"pct": pct} if pct is not None else {})}, ensure_ascii=False), flush=True)
    if command == "start":
        done = start(body.get("kind"), body.get("model"), body.get("ctx"), body.get("script"), say,
                     way=body.get("way"), opts=body.get("opts"), close=body.get("close"))
        if done.get("ok") and done.get("saved"):
            warmup.begin(done["base"])
        print(json.dumps(done, ensure_ascii=False), flush=True)
    elif command == "stop":
        ended = stop_ours(say) if body.get("ours") else stop(body.get("kind"), say, body.get("base"))
        print(json.dumps({"done": True, **ended}, ensure_ascii=False), flush=True)
    else:
        if command == "set" and body.get("do") == "way-save" and body.get("command"):
            save_way(body.get("kind") or OTHER, body.get("name"), body["command"], body.get("base") or "", body.get("id"))
        elif command == "set" and body.get("do") == "way-remove" and body.get("id"):
            remove_way(body["id"])
        elif command == "set" and body.get("do") == "gguf-dir":
            engines.add_dir(body["kind"], body.get("path")) if engines.is_engine(body.get("kind")) else add_gguf_dir(body.get("path"))
        elif command == "set" and body.get("do") == "inspect":        # what is this file or folder: the filled-in form
            print(json.dumps(engines.inspect(body.get("path")), ensure_ascii=False))
            return 0
        elif command == "set" and body.get("do") in ("engine-save", "remember"):
            try:
                e = engines.save(body) if body["do"] == "engine-save" else engines.remember(body.get("base"))
            except ValueError as error:
                print(json.dumps({**catalog(), "error": str(error)}, ensure_ascii=False))
                return 0
            print(json.dumps({**catalog(), "added": e["id"]}, ensure_ascii=False))
            return 0
        elif command == "set" and body.get("do") in ("mtp", "think"):         # a switch of a model (models.json)
            set_switch(str(body.get("kind") or ""), str(body.get("model") or ""),
                       "use_mtp" if body["do"] == "mtp" else "think", bool(body.get("on")))
        elif command == "set" and body.get("do") == "before":         # what a start would close, asked before it
            cat = catalog()
            print(json.dumps({**cat, "before": before_start(cat, body.get("kind"), body.get("way"), body.get("model"), body.get("ctx"), body.get("opts"))},
                             ensure_ascii=False))
            return 0
        elif command == "set" and body.get("do") == "engine-remove":
            engines.remove(str(body.get("id") or ""))
        elif command == "set" and body.get("do") == "path":
            if not set_path(body.get("kind"), body.get("path")):
                print(json.dumps({**catalog(), "error": "this is not the program's file"}, ensure_ascii=False))
                return 0
        elif command == "find":
            found, own = find_programs()
            print(json.dumps({**catalog(), "found": found, "engines": own}, ensure_ascii=False))
            return 0
        print(json.dumps(catalog(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

"""Own engines of the model launcher: any program that runs a model with an OpenAI-compatible API (Basalt, KoboldCpp,
another llama-server, a script), added by its file or folder, with its models, context and settings.

An engine is a record in launch.json "engines":
    {"id", "recipe", "name", "exe", "command", "cwd", "dirs", "exts", "base", "window"}
command is what starts it. With {model} in it the launcher offers a model and a context and fills in {model}, {ctx}
and {port} (a free port is picked), and the server runs in the background with its output in a log. Without {model}
it is a start script or a full command line: run as it is in a window of its own.

Nobody has to know an address: a command without a fixed one is started and the new port that answers like a model
server is taken (new_server). recipes() are the engines recognised by their file (configs/engines.json); for any other console program the
flags are read from its --help (guess). What "Find programs" saw on the disks (launch.find_programs) shows up by
itself ("auto:<recipe>"). remember() makes an engine from a server the user started by hand. Standard library only.
"""
import glob
import json
import os
import platform
import re
import secrets
import shlex
import socket
import struct
import sys
import time
import urllib.error
from contextlib import suppress
from pathlib import Path

from . import launch, servers

EXE = ".exe" if os.name == "nt" else ""
SCRIPTS = {".bat", ".cmd", ".ps1", ".lnk", ".pyw", ".vbs"} if os.name == "nt" else {".sh", ".command"}
MIN_MODEL = 50_000_000          # smaller model files are vocabularies and test stubs
AS_IS = "opt.as_usual"


CUBLAS = "cublas64_13.dll"
ARM = platform.machine().lower() in ("arm64", "aarch64")


def _cuda13_folders(exe):
    """The bin folders CUDA 13 may be in: those of CUDA_PATH*, of the toolkit's install, and of a portable copy
    ("cuda-13*") up to three folders above the program (C:\\LocalModels\\cuda-13.5 beside C:\\LocalModels\\basalt).
    This processor's own folder (bin\\arm64 or bin\\x64) comes first: the other kind does not load."""
    roots = [os.environ[k] for k in sorted(os.environ) if k.upper().startswith("CUDA_PATH")]
    roots += glob.glob(os.path.join(os.environ.get("ProgramFiles", "-"), "NVIDIA GPU Computing Toolkit", "CUDA", "v13*"))
    if exe:
        for above in list(Path(exe).resolve().parents)[:3]:
            roots += [str(x) for x in above.glob("cuda-13*")] + [str(x) for x in above.glob("cuda13*")]
    kinds = ["arm64", "x64"] if ARM else ["x64"]
    return [os.path.join(root, "bin", *([kind] if kind else [])) for root in roots for kind in [*kinds, ""]]


def _basalt_env(exe=None):
    """Basalt loads cuBLAS 13 at run time: a CUDA 13 bin folder goes on PATH when neither the program's folder nor
    PATH has it."""
    places = ([str(Path(exe).parent)] if exe else []) + os.environ.get("PATH", "").split(os.pathsep)
    if any(place and os.path.isfile(os.path.join(place, CUBLAS)) for place in places):
        return {}
    found = [folder for folder in _cuda13_folders(exe) if os.path.isfile(os.path.join(folder, CUBLAS))]
    return {"PATH": found[0] + os.pathsep + os.environ.get("PATH", "")} if found else {}


# The engines it knows by their program's file, as data. configs/engines.json holds them (written from these when it
# is missing; one a newer version adds is added there): a person may change a command or an option, or add an engine.
# file: a regular expression of the program's file name; exts: the model files it reads; port: its usual one (a free
# one is used); command: how it starts ({exe} {model} {ctx} {port}); configs: how it starts from a config file;
# options: its settings in Start models; auto: found on the disks and shown at once; env: a helper below by its name.
DEFAULT_RECIPES = {
    "basalt": {
        "label": "Basalt", "file": r"basalt(\.exe)?$", "exts": [".basalt"], "port": 8080, "auto": True,
        "command": '"{exe}" serve "{model}" --host 127.0.0.1 --port {port} --max-context {ctx}', "env": "cuda13",
        "configs": '"{exe}" serve --config "{config}"',
        "options": [
            launch._o("kv", "opt.cache_format",
                      [["", AS_IS], ["int8", "opt.int8_half_the_memory"],
                       ["q4_0", "opt.q4_0_even_less"], ["fp16", "opt.fp16_more_exact"]],
                      "opt.basalt_cache_formats", flag="--kv {}"),
            launch._o("vision", "opt.pictures",
                      [["", "opt.off_2"], ["dynamic", "opt.on_2"]], flag="--vision {}"),
            # MTP: the pack's own drafter drafts several tokens at once (faster); --spec 0 turns it off
            launch._o("spec", "opt.mtp", [["", "opt.mtp_pack"], ["0", "opt.mtp_off"]], "opt.mtp_hint", flag="--spec {}")]},
    "koboldcpp": {
        "label": "KoboldCpp", "file": r"koboldcpp[^/\\]*?(\.exe|\.py)?$", "exts": [".gguf"], "port": 5001, "auto": True,
        "command": '"{exe}" --model "{model}" --contextsize {ctx} --port {port} --skiplauncher', "options": []},
    "llama-server": {      # not auto: it is the builtin llama.cpp
        "label": "llama-server", "file": r"llama-server(\.exe)?$", "exts": [".gguf"], "port": 8080,
        "command": '"{exe}" -m "{model}" -c {ctx} --host 127.0.0.1 --port {port} --jinja', "options": []},
}
ENV_HELPERS = {"cuda13": _basalt_env}          # what a recipe needs done in code, by the name engines.json gives
_READ = {"stamp": None, "recipes": {}}


def recipes():
    """Every engine recipe: configs/engines.json (read again when it changes), with the built-in ones it lacks.
    A recipe whose file pattern does not compile is left out, not a crash of every start."""
    from ..settings import configs
    file = configs.ENGINES
    mine = {}
    with suppress(OSError, ValueError):
        mine = json.loads(file.read_text(encoding="utf-8-sig"))
    if not isinstance(mine, dict):
        mine = {}
    missing = {k: v for k, v in DEFAULT_RECIPES.items() if k not in mine}
    for name, recipe in DEFAULT_RECIPES.items():     # a built-in option the file lacks (a newer version's) is added
        own = mine.get(name)
        if isinstance(own, dict) and isinstance(own.get("options"), list):
            keys = {o.get("key") for o in own["options"] if isinstance(o, dict)}
            new = [o for o in recipe["options"] if o["key"] not in keys]
            if new:
                missing[name] = {**own, "options": own["options"] + new}
    if missing:                       # the first start, or a version with a new engine: written for the person to see
        with suppress(OSError):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps({"$schema": "./engines.schema.json", **mine, **missing}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        mine = {**mine, **missing}
    stamp = json.dumps(mine, sort_keys=True)
    if _READ["stamp"] == stamp:
        return _READ["recipes"]
    out = {}
    for name, r in mine.items():
        if not isinstance(r, dict) or not r.get("command"):
            continue
        try:
            pattern = re.compile(str(r.get("file") or re.escape(name)), re.I)
        except re.error:
            continue
        out[name] = {**r, "file": pattern, "env": ENV_HELPERS.get(r.get("env")), "label": r.get("label") or name,
                     "exts": [str(x).lower() for x in r.get("exts") or [".gguf"]], "options": r.get("options") or []}
    _READ.update(stamp=stamp, recipes=out)
    return out


def auto_recipes():
    """The engines found on the disks and shown at once (Basalt, KoboldCpp)."""
    return [name for name, r in recipes().items() if r.get("auto")]


def recipe_of(path):
    name = Path(str(path)).name
    return next((k for k, r in recipes().items() if r["file"].match(name)), "")


def version(path):
    """The version in a program's path (basalt-v0.10.0-windows-x64) as numbers; () when there is none."""
    found = re.findall(r"(?<![\d.])v?(\d+(?:\.\d+)+)", str(path))
    return tuple(int(x) for x in found[-1].split(".")) if found else ()


def newest(paths):
    return sorted(paths, key=lambda p: (version(p), Path(p).stat().st_mtime if Path(p).exists() else 0), reverse=True)


def titled(label, path):
    v = version(path)
    return label + (" " + ".".join(map(str, v)) if v else "")


# ---------- the list ----------

def is_engine(kind):
    return str(kind or "").startswith(("eng:", "auto:"))


def every(st=None):
    """The user's engines, then the ones found on the disks (unless the user removed or changed them)."""
    st = launch.load_state() if st is None else st
    out = [dict(e) for e in st.get("engines") or [] if isinstance(e, dict) and is_engine(e.get("id")) and e.get("command")]
    taken = {e["id"] for e in out} | set(st.get("engines_hidden") or [])
    used = {str(e.get("exe") or "").lower() for e in out}
    known = recipes()
    for recipe in auto_recipes():
        paths = [p for p in (st.get("engine_files") or {}).get(recipe) or [] if Path(p).is_file()]
        if not paths or "auto:" + recipe in taken or any(p.lower() in used for p in paths):
            continue
        exe = newest(paths)[0]
        out.append({"id": "auto:" + recipe, "recipe": recipe, "name": known[recipe]["label"], "exe": exe,
                    "command": known[recipe]["command"], "dirs": [], "exts": known[recipe]["exts"], "auto": True})
    return out


def get(kind, st=None):
    return next((e for e in every(st) if e["id"] == kind), None)


def exes(e, st=None):
    """The versions of the engine's program known on this PC, newest first (its own file always among them)."""
    st = launch.load_state() if st is None else st
    paths = [p for p in (st.get("engine_files") or {}).get(e.get("recipe")) or [] if Path(p).is_file()]
    own = e.get("exe")
    return newest(dict.fromkeys(([own] if own else []) + paths))


def templated(e):
    return "{model}" in str(e.get("command") or "")


def options(e, st=None):
    """The engine's settings as launch.OPTIONS: a version when several are installed, the recipe's own, free text."""
    if not templated(e):
        return []
    out = []
    files = exes(e, st)
    if len(files) > 1 and "{exe}" in e["command"]:
        names = [titled(e["name"], p) for p in files]
        out.append(launch._o("exe", "opt.version",
                             [[p, n if names.count(n) == 1 else f"{n} · {p}"] for p, n in zip(files, names)],
                             default=str(e.get("exe") or files[0])))
    out += (recipes().get(e.get("recipe")) or {}).get("options") or []
    return out + [launch.TEXT_OPTS["args"], launch.TEXT_OPTS["env"]]


def save(data):
    """Adds or changes an engine -> its record. Raises ValueError with what is wrong."""
    command = str(data.get("command") or "").strip()
    if not command:
        raise ValueError("the start command is empty")
    st = launch.load_state()
    old = get(data.get("id"), st) or {}
    exe = str(data.get("exe") or old.get("exe") or "").strip().strip('"')
    recipe = data.get("recipe") if data.get("recipe") in recipes() else old.get("recipe") or recipe_of(exe)
    exts = [("." + x.strip().lstrip(".")).lower() for x in
            (data["exts"].replace(",", " ").split() if isinstance(data.get("exts"), str) else data.get("exts") or [])]
    e = {"id": old.get("id") or "eng:" + secrets.token_hex(4), "recipe": recipe,
         "name": " ".join(str(data.get("name") or Path(exe or command.strip('"')).stem or "engine").split())[:40],
         "exe": exe, "command": command, "cwd": str(data.get("cwd") or old.get("cwd") or ""),
         "dirs": [str(d) for d in data.get("dirs") or [] if str(d).strip()],
         "exts": exts or (recipes().get(recipe) or {}).get("exts") or [".gguf"],
         "base": launch.norm_base(data.get("base"), launch.OTHER) if data.get("base") else ""}
    st["engines"] = [x for x in st.get("engines") or [] if isinstance(x, dict) and x.get("id") != e["id"]] + [e]
    launch.save_state(st)
    return e


def remove(kind):
    st = launch.load_state()
    st["engines"] = [x for x in st.get("engines") or [] if isinstance(x, dict) and x.get("id") != kind]
    if str(kind).startswith("auto:"):           # found again at every look: the user does not want to see it
        st["engines_hidden"] = list(dict.fromkeys([*(st.get("engines_hidden") or []), kind]))
    st["recent"] = [r for r in st.get("recent") or [] if isinstance(r, dict) and r.get("kind") != kind]
    launch.save_state(st)


def add_dir(kind, path):
    """One more folder with this engine's models."""
    e = get(kind)
    d = Path(str(path or "").strip().strip('"'))
    if not e or not d.is_dir():
        return False
    save({**e, "dirs": [str(d)] + [x for x in e.get("dirs") or [] if x.lower() != str(d).lower()]})
    return True


# ---------- models ----------

def model_dirs(e, st=None):
    """Where the engine's models are looked for: its own folders, around its program (Basalt's models lie next to its
    folder), and every folder with model files "Find programs" saw or the user named for llama.cpp."""
    st = launch.load_state() if st is None else st
    out = [(Path(d), 5) for d in e.get("dirs") or []]
    if e.get("exe"):
        root = Path(e["exe"]).parent
        root = root.parent if root.name.lower() == "bin" else root
        out.append((root, 3))
        if len(root.parent.parts) > 2:          # never a whole drive or its first folder (D:\AI, C:\Program Files)
            out.append((root.parent, 2))
    out += [(Path(d), 1) for d in st.get("model_dirs") or []]
    if ".gguf" in e["exts"]:
        out += [(d, 5) for d in launch.gguf_dirs()]
    return [(d, n) for d, n in out if d.is_dir()]


def models(e, st=None, limit=200):
    """The model files the engine can run (a .safetensors model is its folder), newest folders first."""
    if not templated(e):
        return []
    exts, seen, out = tuple(e["exts"]), set(), []
    for root, depth in model_dirs(e, st):
        for folder, dirs, files in os.walk(root):
            level = len(Path(folder).relative_to(root).parts)
            dirs[:] = [] if level >= depth else [d for d in dirs if d.lower() not in launch.SKIP_DIRS and not d.startswith((".", "$"))]
            for f in files:
                low = f.lower()
                if not low.endswith(exts) or "mmproj" in low:
                    continue
                shard = re.search(r"-(\d{5})-of-\d{5}\.\w+$", low)
                p = Path(folder, f)
                if low.endswith(".safetensors"):
                    if not (p.parent / "config.json").is_file():
                        continue
                    p, shard = p.parent, None
                elif shard and shard.group(1) != "00001":
                    continue
                key = os.path.normcase(str(p))
                if key in seen:
                    continue
                seen.add(key)
                with suppress(OSError):
                    size = sum(x.stat().st_size for x in p.glob("*.safetensors")) if p.is_dir() else p.stat().st_size
                    if size < MIN_MODEL and not shard:
                        continue
                    out.append({"id": str(p), "name": p.name if p.is_dir() else re.sub(r"-\d{5}-of-\d{5}$", "", p.stem),
                                "size": size, "max_ctx": launch.model_ctx(p),
                                "path": str(p.parent), "where": launch.gguf_source(p)})
            if len(out) >= limit:
                return out
    return out


def configs(e, st=None):
    """Config files the user wrote for the engine (Basalt: {"models": [...], "server": {"port"}}), as ways to start:
    everything they tuned by hand is in there."""
    recipe = recipes().get(e.get("recipe")) or {}
    if not recipe.get("configs") or not e.get("exe"):
        return []
    out, seen = [], set()
    for root, depth in model_dirs(e, st):
        for f in [x for n in range(min(depth, 2) + 1) for x in root.glob("*/" * n + "*.json")][:400]:
            key = os.path.normcase(str(f))
            if key in seen or len(out) >= 12:
                continue
            seen.add(key)
            with suppress(OSError, ValueError, AttributeError, TypeError, LookupError):
                if f.stat().st_size > 100_000:
                    continue
                data = json.loads(re.sub(r"^\s*//.*$", "", f.read_text(encoding="utf-8-sig"), flags=re.M))
                names = [m.get("alias") or Path(str(m["model"])).stem for m in data["models"]]
                if not any((f.parent / str(m["model"])).is_file() for m in data["models"]) or \
                        "server" not in data and "engine" not in data:
                    continue                # not a config of this kind, or its models are gone
                port = (data.get("server") or {}).get("port") or recipe["port"]
                out.append({"id": "config:" + str(f), "type": "script", "source": "found", "name": f.stem,
                            "note": ", ".join(names), "config": str(f), "base": f"http://127.0.0.1:{int(port)}/v1",
                            "command": recipe["configs"].replace("{exe}", e["exe"]).replace("{config}", str(f))})
    return out


def scripts(e):
    """Start scripts lying next to the program (Launch Basalt.cmd, start.bat)."""
    if not e.get("exe") or not templated(e):
        return []
    root = Path(e["exe"]).parent
    root = root.parent if root.name.lower() == "bin" else root
    return [{"id": "script:" + str(p), "type": "script", "source": "found", "name": p.stem, "command": f'"{p}"', "base": ""}
            for p in start_scripts(root, 0)][:6]


def start_scripts(root, depth):
    """Files in a folder that look like the way to start its program."""
    out = []
    for n in range(depth + 1):
        with suppress(OSError):
            out += [p for p in sorted(Path(root).glob("*/" * n + "*")) if p.suffix.lower() in SCRIPTS and p.is_file()
                    and re.search(r"start|launch|run|serve|запус|старт", p.stem, re.I)
                    and not {x.lower() for x in p.parts} & {".venv", "venv", "node_modules", "site-packages"}]
    return out


def ways(e, st=None):
    if not templated(e):
        return [{"id": "run", "type": "script", "source": "engine", "name": e["name"], "command": e["command"],
                 "base": e.get("base") or "", "cwd": e.get("cwd") or ""}]
    return [{"id": "builtin", "type": "builtin", "source": "builtin"}] + configs(e, st) + scripts(e)


# ---------- adding one ----------

def console_program(path):
    """A Windows program that talks to a console (its --help can be read without opening a window)."""
    if os.name != "nt":
        return os.access(path, os.X_OK)
    with suppress(OSError, struct.error), open(path, "rb") as f:
        f.seek(0x3C)
        f.seek(struct.unpack("<I", f.read(4))[0] + 24 + 68)
        return struct.unpack("<H", f.read(2))[0] == 3
    return False


FLAGS = {"model": ("--model", "--model-path", "-m"), "port": ("--port",),
         "ctx": ("--ctx-size", "--max-context", "--context-size", "--contextsize", "--context-length", "--max-model-len",
                 "--max-seq-len", "--n-ctx", "--n_ctx", "--ctx", "-c")}


def guess(path):
    """The start command of an unknown program, from the flags its --help names; the bare program when they are not
    there. -> (command, model file types)"""
    text = ""
    if Path(path).suffix.lower() in ("", ".exe") and console_program(path):
        text = launch.run([str(path), "--help"], 10)[1]
    flags = {k: next((f for f in names if re.search(r"(?<![\w-])" + re.escape(f) + r"(?![\w-])", text)), "")
             for k, names in FLAGS.items()}
    if not flags["model"]:
        return f'"{path}"', []
    command = f'"{{exe}}" {flags["model"]} "{{model}}"' + (f' {flags["ctx"]} {{ctx}}' if flags["ctx"] else "") + \
        (f' {flags["port"]} {{port}}' if flags["port"] else "")
    return command, [x for x in (".gguf", ".safetensors", ".basalt", ".exl3") if x[1:] in text.lower()] or [".gguf"]


def inspect(path):
    """What the user picked (a program, a start script, a folder with either) as a filled-in engine form:
    {"engine": {...}} | {"choices": [{"path", "label"}]} (a folder with several) | {"error"}."""
    p = Path(str(path or "").strip().strip('"'))
    if p.is_dir():
        found = []
        for n in range(4):
            with suppress(OSError):
                found += [str(x) for x in p.glob("*/" * n + "*") if recipe_of(x) and x.suffix.lower() in ("", ".exe")
                          and x.is_file() and not {"build", ".venv", "src"} & {y.lower() for y in x.relative_to(p).parts}]
        picks = [{"path": x, "label": titled(recipes()[recipe_of(x)]["label"], x)} for x in newest(dict.fromkeys(found))]
        picks += [{"path": str(x), "label": x.name} for x in start_scripts(p, 1)[:12]]
        if not picks:
            return {"error": "nothing to start was found in this folder: pick the program or its start script"}
        return inspect(picks[0]["path"]) if len(picks) == 1 else {"choices": picks}
    if not p.is_file():
        return {"error": f"no such file: {p}"}
    recipe = recipe_of(p) if p.suffix.lower() in ("", ".exe", ".py") else ""
    if recipe:
        r = recipes()[recipe]
        e = {"recipe": recipe, "name": titled(r["label"], p), "exe": str(p), "command": r["command"], "exts": r["exts"]}
    elif p.suffix.lower() in SCRIPTS or p.suffix.lower() == ".py":
        python = f'"{sys.executable}" ' if p.suffix.lower() == ".py" else ""
        e = {"recipe": "", "name": p.stem, "exe": "", "command": f'{python}"{p}"', "exts": []}
    else:
        command, exts = guess(p)
        e = {"recipe": "", "name": titled(p.stem, p), "exe": str(p), "command": command, "exts": exts}
    e.update(dirs=[], cwd=str(p.parent), base="")
    return {"engine": e, "known": bool(recipe), "models": len(models(e)) if templated(e) else 0}


# ---------- a server the user started ----------

SHELLS = {"cmd", "powershell", "pwsh", "bash", "sh", "zsh", "fish", "explorer", "windowsterminal", "openconsole", "conhost",
          "services", "svchost", "wininit", "winlogon", "userinit", "sihost", "taskeng", "code", "wezterm-gui", "launchd",
          "systemd", "init", "login", "tmux", "screen", "claude", "node"}


def processes():
    """{pid: {"ppid", "name", "exe", "command"}} of the processes this user may look at."""
    out = {}
    if os.name == "nt":
        for pid, ppid, name in _snapshot():
            exe, command = _peek(pid)[1:]
            out[pid] = {"ppid": ppid, "name": Path(name).stem.lower(), "exe": exe, "command": command}
        return out
    for line in launch.run(["ps", "-axww", "-o", "pid=,ppid=,args="], 15)[1].splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            exe = parts[2].split()[0]
            out[int(parts[0])] = {"ppid": int(parts[1]), "name": Path(exe).name.lstrip("-").lower(), "exe": exe, "command": parts[2]}
    return out


def cwd_of(pid):
    """The folder a process runs in (relative paths of its command mean this folder), or ""."""
    if os.name == "nt":
        return _peek(pid)[0]
    with suppress(OSError):
        return os.readlink(f"/proc/{pid}/cwd")
    lines = launch.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"], 10)[1].splitlines()
    return next((x[1:] for x in lines if x.startswith("n")), "")


def _snapshot():
    """Windows: (pid, parent pid, file name) of every process (WMI took over 30 s on a busy PC)."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_void_p), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("ppid", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("name", wintypes.WCHAR * 260)]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for f in (k32.Process32FirstW, k32.Process32NextW):
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snap, e, out = k32.CreateToolhelp32Snapshot(2, 0), Entry(), []
    e.size = ctypes.sizeof(Entry)
    more = k32.Process32FirstW(snap, ctypes.byref(e))
    while more:
        out.append((e.pid, e.ppid, e.name))
        more = k32.Process32NextW(snap, ctypes.byref(e))
    k32.CloseHandle(snap)
    return out


def _peek(pid):
    """Windows: (folder, program file, command line) of a process, read from its own start parameters (PEB)."""
    import ctypes
    from ctypes import wintypes
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        return "", "", ""
    k32, nt = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    nt.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
    handle = k32.OpenProcess(0x0410, False, pid)            # query information + read memory
    if not handle:
        return "", "", ""

    def read(address, size):
        buf = ctypes.create_string_buffer(size)
        return buf.raw if k32.ReadProcessMemory(handle, address, buf, size, None) else b"\0" * size

    def text(address):                      # a UNICODE_STRING: length, room, the address of its characters
        length, _, _, at = struct.unpack("<HHIQ", read(address, 16))
        return read(at, length).decode("utf-16-le", "replace").rstrip("\0") if at and length else ""
    try:
        info = (ctypes.c_void_p * 6)()          # PROCESS_BASIC_INFORMATION: [1] is the PEB
        if nt.NtQueryInformationProcess(handle, 0, info, ctypes.sizeof(info), None) or not info[1]:
            return "", "", ""
        params, = struct.unpack("<Q", read(info[1] + 0x20, 8))           # PEB.ProcessParameters
        return (text(params + 0x38), text(params + 0x60), text(params + 0x70)) if params else ("", "", "")
    finally:
        k32.CloseHandle(handle)


SCRIPT_IN = re.compile(r'"([^"]+\.(?:bat|cmd|ps1|sh))"|(?<![\w"])([^\s"]+\.(?:bat|cmd|ps1|sh))(?![\w.])', re.I)


def origin(pid, table=None, where=cwd_of):
    """How the server with this process was started: up its parents to the start script or the first program of the
    chain. -> {"command", "cwd", "name"} | None"""
    table = processes() if table is None else table
    best, seen = None, set()
    while pid in table and pid not in seen:
        seen.add(pid)
        p = table[pid]
        if p["name"] in SHELLS:
            m = SCRIPT_IN.search(p["command"]) if p["name"] in ("cmd", "powershell", "pwsh", "bash", "sh", "zsh") else None
            if m:
                script = Path(m.group(1) or m.group(2))
                script = script if script.is_absolute() else Path(where(pid) or ".") / script
                if script.is_file():
                    return {"command": f'"{script}"', "cwd": str(script.parent), "name": script.stem}
            break
        if p["command"]:
            best = (pid, p)
        pid = p["ppid"]
    if not best:
        return None
    pid, p = best
    command = p["command"].strip()
    first = re.match(r'"[^"]*"|\S+', command).group(0)
    if p["exe"] and os.path.isabs(p["exe"]):
        command = f'"{p["exe"]}"' + command[len(first):]
    return {"command": command, "cwd": where(pid), "name": Path(p["exe"] or first.strip('"')).stem}


def remember(base):
    """A server that runs now, started by hand -> an engine that starts it the same way."""
    port = launch._port(base)
    pid = launch.listener(port) if port else None
    how = origin(pid) if pid else None
    if not how:
        raise ValueError("how this server was started cannot be read: pick its program or start script instead")
    kind = servers.kind_of(base, timeout=2)
    name = servers.LABELS[kind] if kind in servers.LABELS and kind else how["name"]
    model = Path(str((servers.model_ids(base, timeout=2) or [""])[0])).name
    return save({"name": f"{name} · {model}"[:40] if model else name, "command": how["command"], "cwd": how["cwd"],
                 "base": base, "exts": []})


# ---------- starting ----------

def port_free(port):
    with socket.socket() as s:
        if os.name == "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return servers.port_down(f"http://127.0.0.1:{port}/v1", timeout=0.2)     # 0.0.0.0 taken: bind passes on some systems


def free_port(first):
    """The usual port, else one of the next, else any the system gives (Windows keeps whole ranges for itself)."""
    found = next((p for p in range(first, first + 20) if port_free(p)), None)
    if found:
        return found
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fill(command, **values):
    """The template with its values, each quoted as one argument: a string on Windows, a list elsewhere."""
    if os.name != "nt":
        return [re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), x) for x in shlex.split(command)]

    def put(m):
        value = str(values.get(m.group(1) or m.group(2), m.group(0)))
        return f'"{value}"' if re.search(r'[\s"&]', value) or m.group(1) else value
    return re.sub(r'"\{(\w+)\}"|\{(\w+)\}', put, command)


def ready(base):
    """It answers and its model is in memory (Basalt lists its models while they still load)."""
    health = servers.get(servers.root(base) + "/health", "", 2)
    if isinstance(health, dict) and (health.get("loaded") is False or health.get("status") in ("loading", "loading model")):
        return False
    try:
        return servers.model_ids(base, timeout=2) is not None
    except urllib.error.HTTPError as e:
        return e.code in (401, 403)          # it wants a key: up, the key is the Connection tab's business


def new_server(before, seconds, say, what):
    """The model server that appeared on a port nobody listened on before -> its address, or None."""
    start, base = time.monotonic(), None
    while time.monotonic() - start < seconds:
        for port in [] if base else servers.listening_ports():
            if port not in before:
                found = servers._probe_other(port, "", 0.5)
                base = found["base"] if found else None
                if base:
                    break
        if base:
            with suppress(Exception):
                if ready(base):
                    return base
        say(f"waiting for {what}… {int(time.monotonic() - start)} s · " +
            (f"it answers at port {launch._port(base)}, the model loads" if base else "the address is found by itself"))
        time.sleep(1.5)
    return None


def start(e, model, ctx, say, opts=None):
    """The builtin start of an engine: its command with the model, the context and a free port."""
    st = launch.load_state()
    opts = opts or {}
    if not model or not Path(model).exists():
        return launch._fail("pick a model")
    exe = opts.get("exe") if opts.get("exe") in exes(e, st) else e.get("exe")
    if "{exe}" in e["command"] and not Path(str(exe)).is_file():
        return launch._fail(f"the program is not there any more: {exe}")
    recipe = recipes().get(e.get("recipe")) or {}
    port = free_port(launch._port(e.get("base")) or recipe.get("port") or 8080)
    values = {"exe": exe, "model": model, "ctx": int(ctx), "port": port}
    line = fill(e["command"], **values)
    extra = []
    for o in recipe.get("options") or []:
        if opts.get(o["key"]) in [c[0] for c in o["choices"] if c[0]]:
            extra += o["flag"].format(opts[o["key"]]).split()
    python = [sys.executable] if str(exe).lower().endswith(".py") and "{exe}" in e["command"] else []
    if os.name == "nt":
        line = " ".join([*(f'"{x}"' for x in python), line, *extra, str(opts.get("args") or "")]).strip()
    else:
        line = python + line + extra + shlex.split(str(opts.get("args") or ""))
    env = {**os.environ, **(recipe["env"](exe) if recipe.get("env") else {}), **launch.opt_env(e["id"], opts)}
    log = launch.log_file(e["id"].replace(":", "-"))
    log.write_text("", encoding="utf-8")
    fixed = "{port}" in e["command"]
    before = set() if fixed else set(servers.listening_ports())
    say(f"starting {e['name']} · {Path(model).stem}" + (f" · port {port}" if fixed else ""))
    root = Path(exe).parent if exe else None
    cwd = e.get("cwd") or (str(root.parent if root.name.lower() == "bin" else root) if root else None)
    try:
        proc = launch.spawn(line, log=log, env=env, cwd=cwd if cwd and Path(cwd).is_dir() else None)
    except OSError as error:
        return launch._fail(f"{e['name']} did not start: {error}")
    launch.remember(e["id"], model=model, ctx=ctx, way="builtin", opts=opts, pid=proc.pid)
    what = f"{e['name']} to load the model"
    if fixed or e.get("base"):
        base = f"http://127.0.0.1:{port}/v1" if fixed else e["base"]
        up = launch.wait_up(base, launch.WAIT[launch.OTHER], say, proc=proc, log=log, what=what, check=lambda: ready(base))
    else:
        base = new_server(before, launch.WAIT[launch.OTHER], say, what)
        up = bool(base)
    if not up:
        launch.kill(proc.pid)               # a half-started server would keep the memory and the port
        return launch._fail(f"{e['name']} did not start: " + (" | ".join(launch.tail(log, 4)) or "it said nothing"))
    return launch._done(servers.kind_of(base, timeout=2), base, None)


def stop(e, base, say):
    """Stops what a start of this engine brought up: the program with its children, then whoever still listens."""
    pid = (launch.load_state().get("pid") or {}).get(e["id"])
    now = launch.mine(kind=e["id"])
    base = base or (now or {}).get("base") or e.get("base")
    if not base:
        return False
    if now and pid and launch.alive(pid):
        say(f"stopping {e['name']} (PID {pid})")
        launch.kill(pid)
        time.sleep(0.5)
    if not servers.port_down(base):
        launch.kill(launch.listener(launch._port(base)))
    return launch.wait_down(base, 20)


def entry(e, st, running):
    """The engine as a program of launch.catalog()."""
    now = launch.mine(kind=e["id"])
    same = lambda info: str(info.get("base")).rstrip("/") == str((now or {}).get("base") or e.get("base") or "-").rstrip("/")
    info = next((x for x in running.values() if same(x)), None)
    if not info and now:                # launch.status() keeps one server of a kind: ours beside another Basalt
        info = {**servers.describe(now["base"], timeout=3), "base": now["base"]}
    if not info and e.get("recipe") in auto_recipes():        # started by hand: this program's, unless another engine names its address
        info = running.get(e["recipe"])
        if info and any(str(x.get("base") or "-").rstrip("/") == str(info.get("base")).rstrip("/") for x in every(st) if x["id"] != e["id"]):
            info = None
    info = info or {}
    ms = models(e, st)
    loaded = {"model": info.get("model"), "ctx": info.get("ctx")} if info else {}
    for m in ms:
        m["ctxs"] = launch.ctx_options(m.get("max_ctx"), (st.get("ctx") or {}).get(f"{e['id']}|{m['id']}"))
        m["pick_ctx"] = launch.default_ctx(e["id"], m, st)
        m["loaded"] = bool(now) and bool(info) and m["id"] == (st.get("model") or {}).get(e["id"]) \
            and (st.get("way") or {}).get(e["id"]) == "builtin"
    return {"kind": e["id"], "label": e["name"], "engine": e, "about": "", "installed": True, "running": bool(info),
            "base": info.get("base") or e.get("base") or "", "can_start": True, "path": e.get("exe") or "",
            "loaded": loaded, "models": ms, "download": "", "how": "", "ways": ways(e, st) + own_ways(e, st),
            "last_way": (st.get("way") or {}).get(e["id"]) or "", "last_model": (st.get("model") or {}).get(e["id"]),
            "options": options(e, st), "opts": (st.get("opts") or {}).get(e["id"]) or {},
            "dirs": [str(d) for d, _ in model_dirs(e, st)]}


def own_ways(e, st):
    return [{**w, "source": "own"} for w in launch.own_ways(st) if w["kind"] == e["id"]]

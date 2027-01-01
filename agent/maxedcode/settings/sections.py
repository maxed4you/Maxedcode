"""The files of configs/ that hold a section of Settings each: general.json, chat.json, connection.json, answers.json ...

Every option of a section is written in its file, the ones never changed too, so the file shows what there is to set.
What an option means, which values it takes and its default stand in <name>.schema.json next to it (JSON has no
comments; an editor such as VS Code shows the schema's hints while you type). The schemas come with the program
(maxedcode/schemas) and are written again by every version: a change belongs into the .json, never into a schema.

prepare() runs at every start:
* options kept in one file for everything by earlier versions move to the file of their section;
* an option the file lacks is added with its default;
* a default that changed: the schema still on the disk tells the old one, and a value equal to it takes the new
  default; any other value was chosen by the person and stays;
* "version" is the layout of a file: STEPS brings an older one to the layout of this program.
Stdlib only: update.py reads it before the packages are there."""
import json
import os
import time
from contextlib import suppress
from functools import lru_cache
from pathlib import Path

from . import configs

SCHEMAS = Path(__file__).parents[1] / "schemas"
VERSION = 3
FILLED = ("general", "chat", "connection", "answers", "cloud", "tools", "mcp", "hooks", "permissions", "voice", "browser")
OWN = ("settings", "app-config")          # hold only what was set; the rest of configs/ gets its schema and no more
# the options config.SETTINGS reads: {section: names}
AGENT = {"general": ("web_search", "auto_update"), "tools": ("other_agents", "computer_tool", "computer_private"),
         "hooks": ("hooks",), "browser": ("browser_tool",)}
# the window's names of its options (GET / POST /api/app-config) -> (section, name in its file)
WINDOW = {"mode": ("general", "mode"), "lang": ("general", "language"), "voice": ("general", "voice"),
          "theme": ("general", "theme"), "fontSize": ("general", "font_size"), "details": ("chat", "details"),
          "fold": ("chat", "fold"), "replies": ("chat", "replies"), "busySend": ("chat", "busy_send"),
          "trace": ("chat", "trace"), "voiceAuto": ("voice", "auto_start")}


def _to_2(name, data):
    """Outside agents as commands are gone: agent_chat reaches the agents that are open."""
    if name == "tools":
        for k in ("agents", "agent_chat_timeout", "agent_chat_out"):
            data.pop(k, None)


def _to_3(name, data):
    """Cloud help is off until its switch is turned on: a key used to turn it on by itself."""
    if name == "cloud":
        data["enabled"] = False


STEPS = {2: _to_2, 3: _to_3}       # {version: function(name, data)}: brings a file of the version before it to that one
_TYPES = {"string": str, "boolean": bool, "integer": int, "number": (int, float), "array": list, "object": dict,
          "null": type(None)}


def path(name):
    return configs.DIR / f"{name}.json"


@lru_cache(maxsize=None)
def _schema(name):
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def options(name):
    """{option: its schema} of a section."""
    return {k: v for k, v in _schema(name).get("properties", {}).items() if k not in ("$schema", "version")}


def defaults(name):
    return _defaults(options(name))


def _defaults(known):
    return {k: json.loads(json.dumps(v["default"])) for k, v in known.items() if isinstance(v, dict) and "default" in v}


def valid(rule, value):
    """Whether an option may have this value: its type, its choices, its range."""
    kinds = rule.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if isinstance(value, bool) and "boolean" not in kinds:
        return False
    if not any(isinstance(value, _TYPES[k]) for k in kinds):
        return False
    if value is None:
        return True
    if "enum" in rule and value not in rule["enum"]:
        return False
    return not isinstance(value, (int, float)) or rule.get("minimum", value) <= value <= rule.get("maximum", value)


def read(file):
    """A file's JSON object, {} when it is missing. ValueError when it does not parse: it is never written over."""
    try:
        data = json.loads(Path(file).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise ValueError(f"{file} is not valid JSON ({e}). Fix it by hand first: nothing was changed.") from None
    if not isinstance(data, dict):
        raise ValueError(f"{file} is not valid JSON (not a JSON object). Fix it by hand first: nothing was changed.")
    return data


def get(name):
    """A section's options; one that is missing or has a value it cannot have is its default."""
    data = {}
    with suppress(OSError, ValueError):
        data = read(path(name))
    out = defaults(name)
    out.update({k: data[k] for k, rule in options(name).items() if k in data and valid(rule, data[k])})
    return out


def agent_settings():
    """The options of the sections the agent reads as config.SETTINGS (null = not set)."""
    out = {}
    for name, keys in AGENT.items():
        values = get(name)
        out.update({k: values[k] for k in keys if values.get(k) is not None})
    return out


def write_json(file, data):
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, file)


class _Lock:
    """One writer of configs/ at a time: the window's server, a turn and the voice are processes of their own."""

    def __enter__(self):
        self.file = configs.DIR / ".lock"
        configs.DIR.mkdir(parents=True, exist_ok=True)
        absent = 0
        for _ in range(100):
            try:
                os.close(os.open(self.file, os.O_CREAT | os.O_EXCL))
                return self
            except OSError:                    # taken (Windows: also while it is being removed)
                absent += not self.file.exists()
                if absent > 10:                # a folder that cannot be written
                    break
                with suppress(OSError):
                    if time.time() - self.file.stat().st_mtime > 10:       # left by a killed process
                        self.file.unlink()
                time.sleep(0.03)
        self.file = None                       # without the lock: the write itself says what is wrong
        return self

    def __exit__(self, *_):
        if self.file:
            with suppress(OSError):
                self.file.unlink()


def _ordered(name, data):
    """The file as it is written: its schema and version, the options as the schema lists them, then the rest."""
    head = {"$schema": f"./{name}.schema.json", "version": data.get("version", VERSION)}
    known = {k: data[k] for k in options(name) if k in data}
    return {**head, **known, **{k: v for k, v in data.items() if k not in head and k not in known}}


def write(name, changes):
    """Changes options of a section; None is the default again. ValueError: a wrong value or a file that does not
    parse, nothing written."""
    rules, base = options(name), defaults(name)
    for k, v in changes.items():
        if k in rules and v is not None and not valid(rules[k], v):
            raise ValueError(f"{k}: a value {name}.json cannot have")
    with _Lock():
        data = read(path(name))
        for k, v in changes.items():
            if v is None and k not in base:
                data.pop(k, None)
            else:
                data[k] = base[k] if v is None else v
        write_json(path(name), _ordered(name, {**base, **data} if name in FILLED else data))


def window():
    """The window's options, by its own names, and its lists (app-config.json)."""
    out = {}
    with suppress(OSError, ValueError):
        out = {k: v for k, v in read(path("app-config")).items() if k not in ("$schema", "version")}
    values = {name: get(name) for name in {section for section, _ in WINDOW.values()}}
    out.update({key: values[name][k] for key, (name, k) in WINDOW.items() if values[name][k] is not None})
    return out


# ---------- every start ----------

def _old_places():
    """[(file, {its key: (section, option)})]: where earlier versions kept the options."""
    in_settings = {k: (name, k) for name, keys in AGENT.items() for k in keys}
    return [(path("settings"), in_settings), (path("app-config"), WINDOW), (path("voice"), {"computer_tool": ("tools", "computer_tool")})]


def _move():
    """Options found where earlier versions kept them (or written there by hand) move to the file of their section."""
    for file, places in _old_places():
        with suppress(OSError, ValueError):
            data, moved = read(file), {}
            for key, (name, option) in places.items():
                if key in data and valid(options(name)[option], data[key]):
                    moved.setdefault(name, {})[option] = data.pop(key)
            for name, values in moved.items():       # written there first: a stop in between loses nothing
                write_json(path(name), {**read(path(name)), **values})
            if moved:
                write_json(file, data)


def _move_answers():
    """Once: effort and sampling of state.json (the data folder), where /effort and /sampling kept them."""
    if path("answers").exists():
        return
    old = Path(os.environ.get("AGENT_HOME") or Path.home() / ".maxedcode") / "state.json"
    with suppress(OSError, ValueError):
        state = read(old)
        values = {"effort": state.get("effort"), **(state.get("sampling") or {})}
        found = {k: v for k, v in values.items() if v is not None and k in options("answers") and valid(options("answers")[k], v)}
        if found:
            write_json(path("answers"), found)


def _chats_folder():
    """The chats folder is also in ~/.maxedcode-app/workspace.txt, for the browser extension's host (chrome/host.py)
    and for versions before this one. Only for the real settings, never for a test's."""
    if os.environ.get("AGENT_HOME") or os.environ.get("MAXEDCODE_CONFIGS"):
        return
    file = Path.home() / ".maxedcode-app" / "workspace.txt"
    old = ""
    with suppress(OSError):
        old = file.read_text(encoding="utf-8").strip()
    if not path("general").exists():
        if old:
            write_json(path("general"), {"chats_folder": old})
        return
    now = get("general")["chats_folder"]
    if now != old:
        with suppress(OSError):
            if now:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(now, encoding="utf-8")
            else:
                file.unlink()


def _bring_up(name):
    """One file to this version: its layout, options it lacks, defaults that changed, and its schema next to it."""
    file, beside = path(name), configs.DIR / f"{name}.schema.json"
    before = {}
    with suppress(OSError, ValueError):
        before = _defaults(read(beside).get("properties", {}))
    if name in FILLED or name in OWN:
        data = read(file)
        saved = json.dumps(data) if file.exists() else None
        version = data.get("version", 0) if saved else VERSION
        version = version if isinstance(version, int) else 0
        if version > VERSION:       # a newer program was here: its file stays as it is
            return
        for n in range(version + 1, VERSION + 1):
            if n in STEPS:
                STEPS[n](name, data)
        data["version"] = VERSION
        base = defaults(name)
        for k, value in base.items():
            if k not in data and name in FILLED or k in data and k in before and before[k] != value and data[k] == before[k]:
                data[k] = value
        data = _ordered(name, data)
        if json.dumps(data) != saved:
            write_json(file, data)
    elif file.exists():
        data = read(file)
        if "$schema" not in data:
            write_json(file, {"$schema": f"./{name}.schema.json", **data})
    text = (SCHEMAS / f"{name}.schema.json").read_bytes()
    if not beside.exists() or beside.read_bytes() != text:
        tmp = beside.with_name(f"{beside.name}.{os.getpid()}.tmp")
        tmp.write_bytes(text)
        os.replace(tmp, beside)


def prepare():
    """configs/ as this version keeps it (see the module text). A file broken by hand is left alone; a folder that
    cannot be written keeps the defaults: neither stops the start."""
    with suppress(OSError):
        configs.copy_old()
        with _Lock():
            _chats_folder()
            _move()
            _move_answers()
            for file in sorted(SCHEMAS.glob("*.schema.json")):
                with suppress(OSError, ValueError):
                    _bring_up(file.name.removesuffix(".schema.json"))

"""Trust in a folder's own settings: a cloned project must not run programs or redirect the API key just by being opened.

`<folder>/.maxedcode/settings.json` can set hooks (commands run at start), base_url (the user's key goes there), env,
agents (programs) and permissions, and a skill of the project can hold !`commands`. In a folder nobody has trusted only
the harmless tuning keys (HARMLESS) count and those commands do not run. The terminal asks once per folder, before the
interface starts; --print says what was left out, the window offers a button. `maxed --trust` in the folder trusts it; so does
MAXEDCODE_TRUST_PROJECT=1 (CI). The answers are in configs/trusted_folders.json. Stdlib only, no config: config.py
reads its settings through here."""
import json
import os
import re
import sys
from contextlib import suppress
from pathlib import Path

HARMLESS = {"model_settings", "models", "max_turns", "repo_map_tokens", "think_language", "think_limits", "read_cache_size",
            "edit_fuzzy_threshold", "todo_strict", "promise_check", "short_paths", "compact_max", "compact_catalog",
            "compaction_keep_tokens", "write_requires_read", "test_timeout", "keep_reasoning", "no_vision", "ctx"}
IGNORED = []        # what this run left out of the folder's settings (names of keys)


def _file():
    from . import configs
    return configs.TRUSTED


def _load():
    with suppress(OSError, ValueError):
        d = json.loads(_file().read_text(encoding="utf-8-sig"))
        if isinstance(d, dict):
            return {"trusted": [str(x) for x in d.get("trusted") or []], "declined": dict(d.get("declined") or {})}
    return {"trusted": [], "declined": {}}


def _save(d):
    with suppress(OSError):
        _file().parent.mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps({"$schema": "./trusted_folders.schema.json", **d}, ensure_ascii=False, indent=1), encoding="utf-8")


def _norm(p):
    return os.path.normcase(os.path.realpath(str(p)))


def trusted(path):
    """The path is a trusted folder or lies in one. The user's own ~/.maxedcode is, but not the projects kept in it."""
    if os.environ.get("MAXEDCODE_TRUST_PROJECT", "").lower() in ("1", "true", "yes"):
        return True
    p, own = _norm(path), _norm(Path.home() / ".maxedcode")

    def inside(root):
        return p == root or p.startswith(root.rstrip("\\/") + os.sep)
    if inside(own) and not inside(os.path.join(own, "projects")) and not inside(os.path.join(own, "chats")):
        return True
    return any(inside(_norm(root)) for root in _load()["trusted"])


def add(folder):
    d = _load()
    d["declined"].pop(_norm(folder), None)
    if not trusted(folder):
        d["trusted"].append(str(Path(folder).resolve()))
    _save(d)


def settings(data, folder):
    """The folder's settings.json as far as it may be used."""
    if not isinstance(data, dict) or not data or _norm(folder) == _norm(Path.home()) or trusted(folder):
        return data if isinstance(data, dict) else {}
    IGNORED[:] = sorted(k for k in data if k not in HARMLESS)
    return {k: v for k, v in data.items() if k in HARMLESS}


def wants(folder):
    """What an untrusted folder asks for beyond tuning: its settings keys, and commands in its skills."""
    if _norm(folder) == _norm(Path.home()) or trusted(folder):
        return []
    here, out = Path(folder) / ".maxedcode", []
    with suppress(OSError, ValueError):
        data = json.loads((here / "settings.json").read_text(encoding="utf-8-sig"))
        out = sorted(k for k in data if k not in HARMLESS) if isinstance(data, dict) else []
    for f in [*here.glob("skills/*/SKILL.md"), *here.glob("commands/*.md")][:200]:
        with suppress(OSError):
            if re.search(r"!`[^`]+`", f.read_text(encoding="utf-8", errors="replace")):
                return [*out, "commands in its skills"]
    return out


def note(keys):
    return (f"This folder's own .maxedcode settings were not used ({', '.join(keys)}): they can run programs or send your "
            "API key to another address. If you trust this project, run: maxed --trust")


def ask(folder):
    """The question before the terminal interface starts; asked again only when the folder wants something else."""
    keys = wants(folder)
    if not keys or not (sys.stdin.isatty() and sys.stdout.isatty()) or _load()["declined"].get(_norm(folder)) == keys:
        return
    print(f"\n  {folder}\n  This project brings its own maxedcode settings: {', '.join(keys)}.\n"
          "  They can run programs on this PC or send your API key to another address.\n")
    try:
        yes = input("  Do you trust this project and want to use them? [y/N] ").strip().lower() in ("y", "yes", "д", "да")
    except (EOFError, KeyboardInterrupt):
        yes = False
    if yes:
        add(folder)
    else:
        d = _load()
        d["declined"][_norm(folder)] = keys
        _save(d)
        print("  Not used. To change it later: maxed --trust")


def main(folder):
    add(folder)
    print(f"Trusted: {Path(folder).resolve()}  (list: {_file()})")
    return 0

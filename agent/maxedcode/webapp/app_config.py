"""The window's own settings file: ~/.maxedcode/app-config.json.

What the user picks in the app window (theme, language, font size, how turns are shown, the projects in the
sidebar ...) is kept here, one key each, as plain JSON with sorted keys, so it can also be edited by hand; the
page reads it when it loads (GET /api/app-config) and saves one key at a time (POST /api/app-config).
The agent's own settings (server, model, web search ...) stay in settings.json and config.json (appsettings.py).
"""
import json
import threading
from pathlib import Path

from .. import config

LOCK = threading.Lock()          # two pages saving at once must not lose one another's key
MAX_BYTES = 1_000_000            # a settings file, not a store: one page cannot fill the disk through it


def path():
    return Path(config.HOME) / "app-config.json"


def _load(file):
    """The file's settings; {} when it is missing. Raises ValueError when it is not a JSON object."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def read():
    """The settings for the page; {} when the file is missing or was edited into something that is not JSON."""
    try:
        return _load(path())
    except (OSError, ValueError):
        return {}


def save(key, value):
    """Sets one key (None removes it). A file broken by hand is kept as app-config.json.broken, not overwritten."""
    if not isinstance(key, str) or not key or len(key) > 100:
        raise ValueError("bad key")
    with LOCK:
        file = path()
        try:
            data = _load(file)
        except ValueError:
            file.replace(file.with_name(file.name + ".broken"))
            data = {}
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
        text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise ValueError("the settings would be too large")
        file.parent.mkdir(parents=True, exist_ok=True)
        temporary = file.with_name(file.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(file)
    return data

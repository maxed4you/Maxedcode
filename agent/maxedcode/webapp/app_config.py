"""The window's own settings: what the page reads when it loads (GET /api/app-config) and saves one key at a time
(POST /api/app-config).

Its options are in the files of their sections in configs/ (general.json, chat.json, voice.json: sections.WINDOW says
which one goes where); its lists (the projects in the sidebar, their names and chat folders) are in app-config.json.
All of it is plain JSON and can be edited by hand. The agent's settings go through appsettings.py.
"""
import json
import threading

from ..settings import configs, sections

LOCK = threading.Lock()          # two pages saving at once must not lose one another's key
MAX_BYTES = 1_000_000            # a settings file, not a store: one page cannot fill the disk through it


def read():
    """The settings for the page; an option that is missing, or was edited into something it cannot be, is its default."""
    return sections.window()


def save(key, value):
    """Sets one key (None: its default again). A file broken by hand is kept as <name>.broken, not overwritten."""
    if not isinstance(key, str) or not key or len(key) > 100 or key in ("$schema", "version"):
        raise ValueError("bad key")
    name, option = sections.WINDOW.get(key, ("app-config", key))
    if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        raise ValueError("the settings would be too large")
    with LOCK:
        file = configs.DIR / f"{name}.json"
        try:
            data = sections.read(file)
        except ValueError:
            file.replace(file.with_name(file.name + ".broken"))
            data = {}
        if len(json.dumps({**data, option: value}, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
            raise ValueError("the settings would be too large")
        sections.write(name, {option: value})

"""The interface texts in every language: texts.csv next to this file.

One row per text: its key, then one column per language (en, ru, ...). A new language is one more column; an
empty cell falls back to English, a missing key to the key itself. A key may also have a variant for one
system, "<key>.mac" or "<key>.linux" (Finder instead of Explorer ...), which wins on that system.
Values may hold {name} placeholders: text("engKnown", "ru", x="Basalt", n=3).

The window's page gets them from the server (GET /api/texts), the desktop window reads the same file
(desktop/electron/texts.js), and Python uses it for the voice's own window and console (voice/orb.py,
voice/__main__.py).
"""
import csv
import sys
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("texts.csv")


def system():
    """The system name the "<key>.<system>" variants use: win, mac or linux."""
    if sys.platform == "win32":
        return "win"
    return "mac" if sys.platform == "darwin" else "linux"


def table():
    """-> (languages, {key: {language: text}}) from texts.csv; read again only when the file has changed."""
    return _read(FILE.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def _read(changed):
    """texts.csv as it is at the time `changed` (the file's modification time: a new one reads it again)."""
    with open(FILE, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    languages = rows[0][1:]
    texts = {row[0]: dict(zip(languages, row[1:])) for row in rows[1:] if row and row[0]}
    return languages, texts


def languages():
    """The languages the interface has: the columns whose "languageName" is filled in."""
    names, texts = table()
    return [lang for lang in names if texts.get("languageName", {}).get(lang)]


def group(prefix, lang):
    """The texts whose keys start with "<prefix>." in `lang`, by the rest of their keys, {placeholders} left to fill:
    the voice's mark and its command line ask for theirs this way (group("orb", "ru")["listen"])."""
    start = prefix + "."
    return {key[len(start):]: text for key, text in for_language(lang).items() if key.startswith(start)}


def for_language(lang):
    """Every text in `lang` (an empty cell in English), with this system's variants in place of their keys: what
    the window's page translates with (GET /api/texts?lang=ru)."""
    _, texts = table()
    found = {key: row.get(lang) or row.get("en") or key for key, row in texts.items()}
    ending = "." + system()
    for key in [k for k in found if k.endswith(ending)]:
        found[key[:-len(ending)]] = found[key]
    return found


def text(key, lang="en", **values):
    """The text of `key` in `lang`, with its {placeholders} filled in."""
    _, texts = table()
    row = texts.get(f"{key}.{system()}") or texts.get(key) or {}
    found = row.get(lang) or row.get("en") or key
    for name, value in values.items():
        found = found.replace("{" + name + "}", str(value))
    return found

"""The interface texts in every language: configs/texts.csv (configs.py), which an installation writes from the
texts.csv next to this file; a git copy reads that one.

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

from . import configs

FILE = configs.SHIPPED_TEXTS          # the texts this version brings


def system():
    """The system name the "<key>.<system>" variants use: win, mac or linux."""
    if sys.platform == "win32":
        return "win"
    return "mac" if sys.platform == "darwin" else "linux"


def table():
    """-> (languages, {key: {language: text}}) from texts.csv; read again only when the file has changed."""
    file = configs.texts_file()
    return _read(str(file), file.stat().st_mtime_ns)


def rows_of(file):
    """A texts file as rows of cells ([] when it cannot be read)."""
    try:
        with open(file, encoding="utf-8-sig", newline="") as f:
            return [row for row in csv.reader(f) if row]
    except (OSError, UnicodeDecodeError, csv.Error):
        return []


@lru_cache(maxsize=1)
def _read(file, changed):
    """A texts file as it is at the time `changed` (its modification time: a new one reads it again)."""
    rows = rows_of(file) or rows_of(FILE)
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


def merge(before, mine, now):
    """The texts of configs/ after an update, as rows: `now` (this version's texts) with what the person changed in
    `mine` kept - a text that differs from `before` (the texts mine was made from), a language column or a key of
    their own. A key this version dropped goes; a text they never touched takes this version's words.
    before, mine, now: rows (rows_of), the first one the header: key, then the languages."""
    if not now:
        return mine
    if not mine:
        return now
    langs = now[0][1:] + [x for x in mine[0][1:] if x not in now[0][1:]]
    old = {r[0]: dict(zip(before[0][1:], r[1:])) for r in before[1:]} if before else {}
    own = {r[0]: dict(zip(mine[0][1:], r[1:])) for r in mine[1:]}
    out = [[now[0][0]] + langs]
    for row in now[1:]:
        new = dict(zip(now[0][1:], row[1:]))
        theirs = own.get(row[0], {})
        cells = []
        for lang in langs:
            t = theirs.get(lang, "")
            changed = t and t != old.get(row[0], {}).get(lang, "" if old else None)
            cells.append(t if (changed or lang not in new) else new.get(lang, ""))
        out.append([row[0]] + cells)
    keys = {r[0] for r in now[1:]} | set(old)
    out += [[r[0]] + [own[r[0]].get(lang, "") for lang in langs] for r in mine[1:] if r[0] not in keys]
    return out


def write_rows(rows, to):
    """Rows of a texts file written to `to` in one step (a cut write never leaves half a file)."""
    to.parent.mkdir(parents=True, exist_ok=True)
    tmp = to.with_name(to.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    tmp.replace(to)

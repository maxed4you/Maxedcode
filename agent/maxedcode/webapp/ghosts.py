"""Temporary chats of the window (the ghost): they live in this server's memory and go with it.

The chat itself (messages, reasoning, tool results, times) is never written to the disk: run_agent hands it to each turn
on stdin and the turn gives it back line by line (maxedcode/ghost.py). What tools cannot do without a file (a long
output, a log, copies for /undo, temporary files, attached files, the working folder of a chat without a project) lies
in the chat's own folder, ROOT/<this server>/<chat id>. Closing the chat deletes the folder, the server's end
deletes all of them, and the next start deletes what a crash left (sweep).
"""
import hashlib
import json
import os
import secrets
import shutil
import stat
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path

PREFIX = "ghost-"
ROOT = Path.home() / ".maxedcode-app" / "ghost"
MINE = f"{os.getpid()}-{secrets.token_hex(3)}"      # this server's folder there
WORK = "temporary-chat"         # the working folder's name, shown in the chat's header
CHATS = {}                      # chat id -> Ghost
LOCK = threading.Lock()


class Ghost:
    def __init__(self, sid):
        self.id, self.folder = sid, ROOT / MINE / sid
        self.chat = {}          # a session file's fields
        self.times = None       # what server.save_times keeps in a file for other chats

    def work(self):
        """The folder a chat without a project works in, made when it is needed."""
        p = self.folder / WORK
        p.mkdir(parents=True, exist_ok=True)
        return p

    def env(self):
        """What its turn gets besides the usual: its folder, also for the temporary files of every program it starts."""
        tmp = self.folder / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        return {"AGENT_GHOST": str(self.folder), **dict.fromkeys(("TEMP", "TMP", "TMPDIR"), str(tmp))}

    def stdin(self, prompt):
        return json.dumps({"prompt": prompt, "chat": self.chat})

    def attach(self, name, raw):
        """An attached file -> its path."""
        target = self.folder / "files" / hashlib.sha256(raw).hexdigest()[:16] / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return target


def new():
    with LOCK:
        base = time.strftime(PREFIX + "%Y%m%d-%H%M%S")
        sid, n = base, 1
        while sid in CHATS:
            n += 1
            sid = f"{base}-{n}"
        CHATS[sid] = Ghost(sid)
        return CHATS[sid]


def get(sid):
    return CHATS.get(sid) if isinstance(sid, str) else None


def lost(sid):
    """The id of a temporary chat this server does not have (it was started again): it must not go on as an ordinary one."""
    return isinstance(sid, str) and sid.startswith(PREFIX) and sid not in CHATS


def taken(line):
    """A turn's line that saves the chat -> the chat; None for every other line (those go to the page)."""
    if line.startswith('{"type": "ghost"'):
        with suppress(ValueError):          # cut off by a stop: the save before it stays
            return json.loads(line).get("chat") or {}
        return {}
    return None


def close(sid):
    """The chat is gone at once; its folder as soon as no program holds it."""
    ghost = CHATS.pop(sid, None)
    if ghost:
        threading.Thread(target=_wipe, args=(ghost.folder,), daemon=True).start()


def end():
    """The server ends: every temporary chat with it."""
    CHATS.clear()
    _wipe(ROOT / MINE, tries=3)


def sweep():
    """Folders of servers that did not end by themselves (a crash, the power went off)."""
    from .. import update
    with suppress(OSError):
        for folder in ROOT.iterdir():
            pid = folder.name.partition("-")[0]
            if folder.name != MINE and not (pid.isdigit() and update._registered(folder, int(pid))):
                _wipe(folder, tries=1)


def _wipe(folder, tries=20):
    """Deletes a folder; a program that still ends (a dev server, git) may hold a file of it for a moment."""
    for n in range(tries):
        shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": _force})
        if not folder.exists():
            break
        if n + 1 < tries:
            time.sleep(0.5)
    for above in (ROOT / MINE, ROOT):       # once they are empty
        with suppress(OSError):
            above.rmdir()


def _force(remove, path, _why):
    """Windows does not delete read-only files (everything in .git/objects is)."""
    with suppress(OSError):
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if os.path.isdir(path) else 0))
        remove(path)

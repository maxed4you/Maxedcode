"""Folders git ignores (build output, backups, caches): grep, glob and the repo map leave them out, as ripgrep does. In this repository
a search for one function gave 6 places, 5 of them in old copies under dev/, and a small model edits whichever it sees first."""
import os
import shutil
import subprocess
import time
from pathlib import Path

_CACHE = {}          # folder -> (time, ignored folders)
KEEP = 10            # seconds: a search is often followed by another one
GIT = shutil.which("git")


def _git(root, *args):
    r = subprocess.run([GIT, "-C", str(root), *args], capture_output=True, timeout=10, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else str(r.stdout or "")


def ignored_dirs(root):
    """The ignored folders under `root` as normalized absolute paths. Empty outside a repository, without git, and when `root` is
    itself ignored: then it was named on purpose. Ignored single files (a log, a config) are still searched."""
    root = os.path.abspath(str(root))
    kept = _CACHE.get(root)
    if kept and time.monotonic() - kept[0] < KEEP:
        return kept[1]
    out = frozenset()
    try:
        if GIT and os.path.isdir(root) and _git(root, "check-ignore", "-q", ".")[0] == 1:
            code, text = _git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
            if code == 0:
                out = frozenset(os.path.normcase(os.path.normpath(os.path.join(root, x))) for x in text.split("\0") if x.endswith("/") and x != "./")
    except (OSError, subprocess.SubprocessError):
        pass
    _CACHE[root] = (time.monotonic(), out)
    return out


def is_ignored(folder, ignored):
    return bool(ignored) and os.path.normcase(os.path.abspath(str(folder))) in ignored


def note(root, ignored, skip=()):
    """One line that names what was left out, or "". `skip`: folder names no search enters anyway."""
    names = sorted(Path(os.path.relpath(p, os.path.abspath(str(root)))).as_posix() + "/" for p in ignored if os.path.basename(p) not in skip)
    if not names:
        return ""
    return f"\n[not searched, git ignores them: {', '.join(names[:6])}{' …' if len(names) > 6 else ''}; pass such a folder as path to search it]"

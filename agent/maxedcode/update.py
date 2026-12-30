"""Auto-update: a newer release is downloaded in the background and installed at the next start.

    check()   at every start, in the background: the version npm has (GitHub's latest release when npm does not
              answer). Newer than VERSION: that release's maxedcode.zip on GitHub (the program alone, as install.ps1
              takes it) is unpacked into <data>\\update\\<version> and its Python packages are made sure of there and
              then (install.py --prepare), so the install itself is quick: the app window waits only 30 s for its server.
    apply()   local_agent.py, before anything else is loaded: a downloaded newer version goes into this install
              (install.py --update: the program files; config.json, chats, settings, shortcuts and PATH stay) when
              no other maxedcode of this install runs; local_agent.py then starts again on the new code.
    fetch()   "update now" (the window's button, maxed --update --force): the latest version is downloaded again even
              when it is the one installed (a repair) or its install failed before. The window's server then installs
              it itself and starts again in place (webapp.server.restart).

Off: "auto_update": false in configs\\general.json (the app: Settings -> General), MAXEDCODE_NO_UPDATE=1,
MAXEDCODE_OFFLINE=1. Never for a git working copy or a copy outside an install (<root>\\program). Only npm and GitHub
are asked, with a generic User-Agent: nothing about the user, the PC or the projects. Stdlib only.
The same on Linux / macOS: install.py --update runs with the Python of the install's venv (program/.venv), writes
program/bin/maxed again and leaves the venv, ~/.local/bin/maxed and the menu entries / maxedcode.app as they are.
"""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path

from .settings import sections
from .version import VERSION

REPO = "maxed4you/Maxedcode"
NPM = "https://registry.npmjs.org/maxedcode/latest"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "https://github.com/" + REPO + "/releases/download/v{version}/maxedcode.zip"

PROGRAM = Path(__file__).resolve().parent.parent          # <install>\program (agent\ in the repository)
DATA = Path(os.environ.get("AGENT_HOME") or Path.home() / ".maxedcode")
DIR = DATA / "update"
STATE = DIR / "state.json"
RUNNING = DIR / "running"                                 # one file per running maxedcode: <pid> -> its program folder
STALE_LOCK = 3600


def parse(version):
    """"v1.2.10" -> (1, 2, 10), also of a dev version ("1.2.10-dev"); () for anything else."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)(?:-dev(?:\.\d+)?)?", str(version or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def _order(version):
    """What versions are compared by: 1.4.1 < 1.4.2-dev < 1.4.2-dev.2 < 1.4.2."""
    dev = re.search(r"-dev(?:\.(\d+))?$", str(version or "").strip())
    return parse(version), (0, int(dev.group(1) or 1)) if dev else (1, 0)


def newer(a, b):
    """a is a later version than b."""
    return bool(parse(a)) and _order(a) > _order(b)


def install_root(program=None):
    """The install folder (the one holding program\\), or None: a git working copy is never updated."""
    p = Path(program or PROGRAM)
    if p.name != "program" or not (p / "install.py").exists() or (p / ".git").exists() or (p.parent / ".git").exists():
        return None
    return p.parent


def _read(path):
    with suppress(Exception):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {}


def _settings():
    """configs/general.json; settings kept where an earlier version kept them come over first, or a turned-off
    auto_update would be missed by the first start of this version."""
    sections.prepare()
    return sections.get("general")


def enabled(manual=False):
    """Updates may run: an install, and (unless asked by hand: maxed --update) automatic updates are not off."""
    if install_root() is None or os.environ.get("MAXEDCODE_OFFLINE"):
        return False
    return manual or (not os.environ.get("MAXEDCODE_NO_UPDATE") and
                      _settings().get("auto_update", True) is not False)


def state():
    return _read(STATE)


def _save(st):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def _change(**values):
    st = state()
    st.update(values)
    for k in [k for k, v in st.items() if v is None]:
        del st[k]
    _save(st)
    return st


class _Lock:
    """One process at a time for a step (O_EXCL file); a lock left by a killed process expires after STALE_LOCK."""

    def __init__(self, name):
        self.path = DIR / name
        self.held = False

    def __enter__(self):
        DIR.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):
            if time.time() - self.path.stat().st_mtime > STALE_LOCK:
                self.path.unlink()
        with suppress(OSError):
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            self.held = True
        return self.held

    def __exit__(self, *exc):
        if self.held:
            with suppress(OSError):
                self.path.unlink()


def _open(url, timeout):
    import urllib.request              # only when it looks: a start without anything to do stays quick
    req = urllib.request.Request(url, headers={"User-Agent": "maxedcode-updater",
                                               "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def latest(timeout=8):
    """The latest version ("1.0.1"): what npm serves, else GitHub's latest release. npm gets a version first; the
    release with its zip follows within minutes (release.yml), see check()."""
    failed = None
    for url, field in ((NPM, "version"), (LATEST, "tag_name")):
        try:
            with _open(url, timeout) as r:
                tag = str(json.loads(r.read().decode("utf-8")).get(field) or "")
            if parse(tag):
                return tag.lstrip("v")
            failed = ValueError(f"unexpected version {tag!r}")
        except Exception as e:
            failed = e
    raise failed


def version_of(program):
    """The VERSION written in <program>\\maxedcode\\version.py ("" when there is none)."""
    with suppress(OSError):
        m = re.search(r'VERSION\s*=\s*"([^"]+)"', (Path(program) / "maxedcode" / "version.py").read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return ""


def unpack(zip_path, target):
    """The release zip into target (no path may leave it) -> the folder that holds install.py."""
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    root = target.resolve()
    import zipfile
    with zipfile.ZipFile(zip_path) as z:
        members = z.infolist()
        if os.sep == "/":         # a zip made on Windows may name its entries with backslashes
            for m in members:
                m.filename = m.filename.replace("\\", "/")
        for m in members:
            out = (target / m.filename).resolve()
            if out != root and root not in out.parents:
                raise ValueError(f"bad path in the update: {m.filename}")
        z.extractall(target, members)
    if os.sep == "/":
        for script in target.rglob("*.sh"):
            with suppress(OSError):
                script.chmod(0o755)
    if (target / "install.py").exists():
        return target
    inner = [d for d in target.iterdir() if (d / "install.py").exists()]
    if len(inner) == 1:
        return inner[0]
    raise ValueError("the update has no install.py")


def stage(version, prepare=True, timeout=120):
    """Downloads and unpacks release `version`; ready for apply() once its packages import. -> True when ready."""
    DIR.mkdir(parents=True, exist_ok=True)
    part = DIR / f"{version}.zip.part"
    with _open(ASSET.format(version=version), timeout) as r, open(part, "wb") as f:
        shutil.copyfileobj(r, f)
    try:
        src = unpack(part, DIR / version)
    finally:
        with suppress(OSError):
            part.unlink()
    if version_of(src) != version:
        shutil.rmtree(DIR / version, ignore_errors=True)
        raise ValueError(f"the release {version} carries version {version_of(src) or '?'}")
    if prepare:       # pip only when this version's packages do not import yet (they rarely change)
        # install.py prints UTF-8 (a Cyrillic path is not valid cp1251): decoded as that, never lost to a decode error
        r = subprocess.run([sys.executable, str(src / "install.py"), "--prepare"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=900, stdin=subprocess.DEVNULL)
        if r.returncode:
            _change(error=f"packages for {version}: " + (r.stdout + r.stderr).strip()[-300:])
            return False
    for old in DIR.iterdir():          # older downloads
        if old.is_dir() and old.name not in (version, RUNNING.name):
            shutil.rmtree(old, ignore_errors=True)
    _change(ready=version, dir=str(src), error=None)
    return True


def check(prepare=True, manual=False, again=False):
    """Looks for the latest version; a newer one is staged. again: stage it even when it is the installed one or
    did not install before. -> the state."""
    if not enabled(manual):
        return state()
    with _Lock("check.lock") as mine:
        if not mine:
            return state()
        try:
            version = latest()
        except Exception as e:
            return _change(checked=time.time(), error=f"no answer from npm and GitHub: {type(e).__name__}")
        st = _change(checked=time.time(), latest=version, error=None)
        wanted = not newer(VERSION, version) if again else \
            newer(version, VERSION) and st.get("ready") != version and st.get("failed") != version
        if wanted:
            try:
                if stage(version, prepare) and again:
                    _change(again=version, failed=None)
            except Exception as e:
                soon = getattr(e, "code", None) == 404      # on npm already, its zip is not on GitHub yet
                _change(error=f"{version} is being published: try again in a few minutes" if soon
                        else f"download of {version}: {type(e).__name__}: {e}"[:300])
    return state()


def fetch():
    """The latest version, downloaded now whatever is installed. -> (version ready to install or "", error)."""
    st = check(manual=True, again=True)
    if st.get("again") and st.get("again") == st.get("ready"):
        return st["ready"], ""
    if newer(VERSION, st.get("latest")) and not st.get("error"):
        return "", f"this version ({VERSION}) is newer than the published one ({st['latest']})"
    return "", st.get("error") or "the download is already running"


def check_async(done=None):
    """check() off the caller's thread; done(state) afterwards when a newer version is ready."""
    def work():
        with suppress(Exception):
            st = check()
            if done and newer(st.get("ready"), VERSION):
                done(st)
    threading.Thread(target=work, daemon=True).start()


def _alive(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)                          # signal 0: only asks whether the process exists
        except ProcessLookupError:
            return False
        except PermissionError:                      # it exists, as another user's process
            return True
        return True
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
    finally:
        k.CloseHandle(h)


def _started(pid):
    """When the process `pid` started (unix time), or None when that cannot be told. Windows only: there a pid
    comes back soon after its process ended (a killed turn leaves its file behind, and a later svchost with
    the same pid must not hold back every update)."""
    if os.name != "nt":
        return None
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        times = [ctypes.c_ulonglong() for _ in range(4)]
        if not k.GetProcessTimes(h, *[ctypes.byref(t) for t in times]):
            return None
        return (times[0].value - 116444736000000000) / 1e7    # FILETIME (100 ns since 1601) -> unix time
    finally:
        k.CloseHandle(h)


def _registered(f, pid):
    """The process that wrote the file `f` still runs: alive, and not a newer process that got its pid."""
    if not _alive(pid):
        return False
    started = _started(pid)
    return started is None or started <= f.stat().st_mtime + 5


def register():
    """This process is a running maxedcode of PROGRAM (until it exits): no update while it runs."""
    with suppress(OSError):
        RUNNING.mkdir(parents=True, exist_ok=True)
        f = RUNNING / str(os.getpid())
        f.write_text(str(PROGRAM), encoding="utf-8")
        atexit.register(lambda: f.unlink(missing_ok=True))


def unregister():
    """This process is about to hand over to the updated program: it no longer counts as running."""
    with suppress(OSError):
        (RUNNING / str(os.getpid())).unlink()


def others():
    """Other running maxedcode processes of this install (the files of finished ones are removed)."""
    alive = []
    with suppress(OSError):
        for f in RUNNING.iterdir():
            with suppress(ValueError, OSError):
                pid = int(f.name)
                if pid == os.getpid():
                    continue
                if not _registered(f, pid):
                    f.unlink()
                elif f.read_text(encoding="utf-8").strip() == str(PROGRAM):
                    alive.append(pid)
    return alive


def apply(say=None, manual=False):
    """Installs a staged newer version into this install. -> the version installed, or None."""
    say = say or (lambda text: print("  maxedcode: " + text, file=sys.stderr, flush=True))
    st = state()
    version, src = st.get("ready"), Path(st.get("dir") or ".")
    if not version:
        return None
    again = st.get("again") == version and not newer(VERSION, version)
    if not (newer(version, VERSION) or again) or not (src / "install.py").exists():
        if src.name == version:                  # already there (an npm update, a setup run by hand)
            shutil.rmtree(src, ignore_errors=True)
        _change(ready=None, dir=None, again=None)
        return None
    root = install_root()
    if not enabled(manual) or root is None or others():
        return None
    with _Lock("apply.lock") as mine:
        if not mine:
            return None
        say(f"updating {VERSION} -> {version} (your server, chats and settings stay) ...")
        try:
            r = subprocess.run([sys.executable, str(src / "install.py"), "--update", "--dir", str(root)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                               stdin=subprocess.DEVNULL)
            ok = r.returncode == 0 and version_of(PROGRAM) == version
            out = (r.stdout + r.stderr).strip()
        except (OSError, subprocess.SubprocessError) as e:
            ok, out = False, str(e)
        if not ok:
            _change(ready=None, dir=None, again=None, failed=version, error=f"install of {version}: {out[-300:]}")
            log = "%TEMP%\\maxedcode-setup.log" if os.name == "nt" else Path(tempfile.gettempdir()) / "maxedcode-setup.log"
            say(f"the update to {version} did not install; the log: {log}")
            return None
        shutil.rmtree(src, ignore_errors=True)
        _change(ready=None, dir=None, again=None, failed=None, error=None, updated=version, notice=version)
        say(f"updated to {version}")
        return version


def take_notice():
    """The version just installed, once (for "maxedcode was updated to ..."), else ""."""
    st = state()
    if st.get("notice"):
        _change(notice=None)
        return st["notice"]
    return ""


def status():
    """For the app window: this version, the latest one seen, a downloaded one, whether updates are on."""
    st = state()
    return {"version": VERSION, "latest": st.get("latest", ""), "checked": st.get("checked", 0),
            "ready": st.get("ready", "") if newer(st.get("ready"), VERSION) else "", "enabled": enabled(),
            "newer": newer(st.get("latest"), VERSION), "installed": install_root() is not None, "error": st.get("error", ""),
            "auto": _settings().get("auto_update", True) is not False}


def main(argv):
    """maxed --update: look now, download and install when nothing else of this install runs. --force: also when
    this version is the latest one (its files are put back) or it did not install before."""
    if install_root() is None:
        print(f"maxedcode {VERSION}: this copy is not an install (a git working copy?); it is not updated")
        return 0
    print(f"maxedcode {VERSION}: looking for a newer release ...")
    force = "--force" in argv
    st = check(manual=True, again=force)
    if st.get("error"):
        print("  " + st["error"])
    if not newer(st.get("ready"), VERSION) and not (force and st.get("ready") and st.get("again") == st["ready"]):
        print(f"  up to date (the latest release is {st.get('latest') or '?'})")
        return 0 if not st.get("error") else 1
    if others():
        print(f"  {st['ready']} is downloaded; it installs when every maxedcode window and terminal is closed "
              "(or at the next start)")
        return 0
    return 0 if apply(say=lambda t: print("  " + t), manual=True) else 1

"""How the window's server, the terminal and the orb talk to the voice process. stdlib only."""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import suppress
from pathlib import Path

from . import HOME, LOG, RUNNING, STATE, install, owner, settings
from .languages import LANGS, chosen, pack

AGENT_DIR = Path(__file__).resolve().parents[2]
START = threading.Lock()
SAMPLE = {"proc": None}                 # the process that says the sample phrase while the service is off
LOADING = {"proc": None, "stopped": False}      # a started process that does not answer yet (it loads for ~4 s)


def _state():
    with suppress(OSError, ValueError):
        data = json.loads(STATE.read_text(encoding="utf-8"))
        if data.get("port") and data.get("token"):
            return data
    return None


def _ask(path, body=None, timeout=5.0):
    st = _state()
    if not st:
        return None
    req = urllib.request.Request(f"http://127.0.0.1:{int(st['port'])}{path}",
                                 data=None if body is None else json.dumps(body).encode("utf-8"),
                                 headers={"X-Token": st["token"], "Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never through a proxy
    try:
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        with suppress(ValueError):
            return json.loads(e.read().decode("utf-8"))
        return {"error": f"HTTP {e.code}"}
    except (OSError, ValueError):
        return None


def call(do, **args):
    """One command to the running service; None when it does not run."""
    return _ask("/do", {"do": do, **args})


def events(start=-1, wait=20, who=""):
    """What happened since event `start` (-1: only what comes from now on): {"next": N, "events": [...]}."""
    return _ask(f"/events?from={int(start)}&wait={float(wait)}&who={who}", timeout=wait + 5)


def running():
    return bool(_ask("/ping", timeout=1.5))


def status():
    live = _ask("/do", {"do": "status"}, timeout=2) or {}
    return {"running": bool(live), "ready": install.ready(), "need_mb": install.need(), "known": owner.known(), "settings": settings(),
            "windows": os.name == "nt",            # the hotkey, the control of the computer and Windows' own voice are only there
            "models": install.catalog(), "language_recognizer": LANGS[chosen(settings())][1],
            "chosen": chosen(settings()), "sample": pack(chosen(settings()))["say"]["sample"],
            "names": ", ".join(pack(chosen(settings()))["names"]), "languages": [[k, v[0]] for k, v in LANGS.items()], **live}


def start(wait=40, session=False):
    """Starts the service in the background and waits until it listens. "" or what went wrong; "stopped" when stop()
    came meanwhile. session: it ends with the talk it was started for."""
    with START:                          # a second click waits for the first one's process
        return _start(wait, session)


def _spawn(what, more, **out):
    """The voice in a process of its own: `python -m maxedcode.voice <what>`, with no window."""
    HOME.mkdir(parents=True, exist_ok=True)
    exe = sys.executable
    if os.name == "nt" and Path(exe).with_name("pythonw.exe").is_file():
        exe = str(Path(exe).with_name("pythonw.exe"))
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(AGENT_DIR)}
    for k in ("AGENT_MODE", "AGENT_EFFORT", "AGENT_APPROVAL_DIR", "AGENT_CONTROL_DIR", "MAXEDCODE_APP_TOKEN", "MAXEDCODE_VOICE_SESSION"):
        env.pop(k, None)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" \
        else {"start_new_session": True}
    return subprocess.Popen([exe, "-m", "maxedcode.voice", what], cwd=HOME, env={**env, **more}, stdin=subprocess.DEVNULL, **out, **flags)


def _hush_sample():
    proc, SAMPLE["proc"] = SAMPLE["proc"], None
    if proc is not None and proc.poll() is None:
        proc.kill()


def sample(wait=60):
    """Says the sample phrase in the chosen voice, "Answer aloud" or not. The service says it when it runs; else a
    process with the voice and the speakers only (no microphone), until it is said. "" or what went wrong."""
    got = call("say", text=pack(chosen(settings()))["say"]["sample"], aloud=True)
    if got is not None:
        return got.get("error") or ""
    if not install.ready():
        return "not installed"
    with START:                          # another voice was picked meanwhile: only the last one is heard
        _hush_sample()
        proc = SAMPLE["proc"] = _spawn("sample", {}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        err = proc.communicate(timeout=wait)[1].decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return "the voice does not answer"
    if not proc.returncode or SAMPLE["proc"] is not proc:
        return ""
    return err.splitlines()[-1][:400] if err else "the voice did not start"


def _start(wait, session):
    if running():
        return ""
    if not install.ready():
        return "not installed"
    _hush_sample()
    with open(LOG, "wb") as log:
        proc = _spawn("run", {"MAXEDCODE_VOICE_SESSION": "1"} if session else {}, stdout=log, stderr=log)
    LOADING.update(proc=proc, stopped=False)
    try:
        until = time.monotonic() + wait
        while time.monotonic() < until:
            time.sleep(0.25)
            if LOADING["stopped"]:
                return "stopped"
            if running():
                return ""
            if proc.poll() not in (None, RUNNING):       # RUNNING: another program's start is loading, wait for that one
                break
    finally:
        LOADING["proc"] = None
    with suppress(OSError):
        lines = [x for x in LOG.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        if lines:
            return lines[-1][:400]
    return "the voice did not start"


def learn(say=lambda what, part: None):
    """Has it learn its owner's voice: the model first, then the service, which shows the lines to read. "" or what
    went wrong."""
    install.install_model(*install.SPEAKER, say)
    error = start(session=True)
    if error:
        return error
    got = call("learn", on=True)
    return "" if got and got.get("ok") else (got or {}).get("error") or "it does not answer"


def stop(wait=8):
    """Ends the service and waits until it is gone: a start right after must not meet the one that is closing."""
    if call("quit") is None:
        proc = LOADING["proc"]
        if proc is None:
            return False
        LOADING["stopped"] = True        # it has nothing open yet but the models
        proc.kill()
        with suppress(subprocess.TimeoutExpired):
            proc.wait(wait)
        if (_state() or {}).get("pid") == proc.pid:
            STATE.unlink(missing_ok=True)
        return True
    until = time.monotonic() + wait
    while time.monotonic() < until and (STATE.exists() or running()):
        time.sleep(0.1)
    return True

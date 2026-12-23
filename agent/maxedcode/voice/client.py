"""How the window's server, the terminal and the orb talk to the voice process. stdlib only."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import suppress
from pathlib import Path

from . import HOME, LOG, STATE, install, settings
from .languages import LANGS, chosen, pack

AGENT_DIR = Path(__file__).resolve().parents[2]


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
    return {"running": bool(live), "ready": install.ready(), "need_mb": install.need(), "settings": settings(),
            "chosen": chosen(settings()), "sample": pack(chosen(settings()))["say"]["sample"],
            "names": ", ".join(pack(chosen(settings()))["names"]), "languages": [[k, v[0]] for k, v in LANGS.items()], **live}


def start(wait=40):
    """Starts the service in the background and waits until it listens. "" or what went wrong."""
    if running():
        return ""
    if not install.ready():
        return "not installed"
    HOME.mkdir(parents=True, exist_ok=True)
    exe = sys.executable
    if os.name == "nt" and Path(exe).with_name("pythonw.exe").is_file():
        exe = str(Path(exe).with_name("pythonw.exe"))
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(AGENT_DIR)}
    for k in ("AGENT_MODE", "AGENT_EFFORT", "AGENT_APPROVAL_DIR", "AGENT_CONTROL_DIR", "MAXEDCODE_APP_TOKEN"):
        env.pop(k, None)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" \
        else {"start_new_session": True}
    with open(LOG, "wb") as log:
        proc = subprocess.Popen([exe, "-m", "maxedcode.voice", "run"], cwd=HOME, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, **flags)
    until = time.monotonic() + wait
    while time.monotonic() < until:
        time.sleep(0.25)
        if running():
            return ""
        if proc.poll() is not None:
            break
    with suppress(OSError):
        lines = [x for x in LOG.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        if lines:
            return lines[-1][:400]
    return "the voice did not start"


def stop(wait=8):
    """Ends the service and waits until it is gone: a start right after must not meet the one that is closing."""
    if call("quit") is None:
        return False
    until = time.monotonic() + wait
    while time.monotonic() < until and (STATE.exists() or running()):
        time.sleep(0.1)
    return True

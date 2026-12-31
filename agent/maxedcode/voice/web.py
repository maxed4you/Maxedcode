"""The app window's side of the voice: what webapp/server.py answers under /api/voice."""
import threading

from . import client, install, owner

JOB = {"what": "", "part": 0.0, "error": "", "busy": False}
LOCK = threading.Lock()
PASS = {"slots", "press", "listen", "stop", "dictate", "say", "mute", "approve", "new_chat", "devices", "attach", "detach", "keep", "learn", "turn", "mode"}


def status():
    return {**client.status(), "job": dict(JOB)}


def events(start, wait, who="window"):
    got = client.events(start, wait, who)
    return got if got is not None else {"next": -1, "events": [], "off": True}


def _say(what, part):
    JOB.update(what=what, part=round(part, 3))


def _learn():
    try:
        JOB.update(error=client.learn(_say))
    except Exception as e:                   # no network, a full disk: the page shows it
        JOB.update(error=str(e) or type(e).__name__)
    finally:
        JOB.update(busy=False)


def _install():
    try:
        install.install(_say)
        # already running (another language was chosen): it only has to load the new recognizer
        JOB.update(error="" if client.call("relearn") else client.start())
    except Exception as e:                   # no network, a full disk: the page shows it
        JOB.update(error=str(e) or type(e).__name__)
    finally:
        JOB.update(busy=False)


def do(data):
    """(HTTP status, answer)"""
    what = data.get("do")
    if what == "start":
        if not install.ready():
            return 200, {"error": "not installed"}
        return 200, {"error": client.start(session=data.get("session") is True)}
    if what == "install" or what == "learn" and data.get("on"):
        with LOCK:
            if not JOB["busy"]:
                JOB.update(what="", part=0.0, error="", busy=True)
                threading.Thread(target=_install if what == "install" else _learn, daemon=True).start()
        return 200, status()
    if what == "sample":                     # answered when it has been said (at once when the service says it)
        return 200, {"error": client.sample()}
    if what == "forget":
        owner.forget()
        what, data = "settings", {"values": {"owner": False}}
    if what == "quit":
        client.stop()
        return 200, {"ok": True}
    if what == "settings":
        values = data.get("values")
        if not isinstance(values, dict):
            return 400, {"error": "values must be an object"}
        live = client.call("settings", values=values)
        if live is None:                     # not running: only the file
            from . import save
            try:
                live = {"settings": save(values)}
            except ValueError as e:
                live = {"error": str(e)}
        return 200, live
    if what in PASS:
        got = client.call(**{k: v for k, v in data.items() if isinstance(k, str)})
        return 200, got if got is not None else {"error": "off"}
    return 400, {"error": "bad request"}

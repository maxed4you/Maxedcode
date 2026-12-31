"""The voice process: loads the engines, runs the conversation, and answers a local port (127.0.0.1, with a token
only this user's files hold). Not registered with the auto-update on purpose: everything it needs is loaded at start,
and an assistant that is always on would otherwise keep every update from installing."""
import collections
import json
import os
import secrets
import sys
import threading
import time
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import HOME, RUNNING, STATE, language, save, settings
from .brain import Remote


class Events:
    """The last events, numbered; a reader waits for new ones."""

    def __init__(self):
        self.items, self.n, self.cond = collections.deque(maxlen=400), 0, threading.Condition()

    def add(self, kind, **data):
        with self.cond:
            self.n += 1
            self.items.append({"n": self.n, "type": kind, **data})
            self.cond.notify_all()

    def since(self, start, wait):
        until = time.monotonic() + max(0.0, min(wait, 30.0))
        with self.cond:
            if start < 0 or start > self.n:              # a new reader, or one of an earlier service
                start = self.n
            while self.n <= start and (left := until - time.monotonic()) > 0:
                self.cond.wait(left)
            return {"next": self.n, "events": [e for e in self.items if e["n"] > start]}


class Service:
    def __init__(self):
        from .audio import Mic, Speaker
        from .engine import Ear, Mouth
        from .owner import Owner
        from .talk import Talk
        self.cfg, self.events = settings(), Events()
        self.token, self.quit = secrets.token_urlsafe(24), threading.Event()
        self.closing, self.closed = threading.Lock(), threading.Event()
        # started by the talk button of a window or a terminal: it ends together with that talk
        self.session = os.environ.pop("MAXEDCODE_VOICE_SESSION", "") == "1"
        speaker = Speaker(self.cfg)
        self.talk = Talk(self.cfg, Mic(self.cfg, speaker), Ear(self.cfg), Mouth(self.cfg), speaker, self.events.add,
                         Owner(self.cfg))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler(self))
        self.httpd.daemon_threads = True

    def run(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        threading.Thread(target=self.talk.loop, daemon=True).start()
        # WebRTC's echo canceller for an install that has not got it (built here when it can: a minute, once);
        # the voice uses it from its next start
        threading.Thread(target=add_optional, daemon=True).start()
        threading.Thread(target=self.end, daemon=True).start()
        threading.Thread(target=self.leave_alone, daemon=True).start()
        if os.name == "nt":
            threading.Thread(target=self.hotkey, daemon=True).start()
        HOME.mkdir(parents=True, exist_ok=True)
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"port": self.httpd.server_port, "token": self.token, "pid": os.getpid()}), encoding="utf-8")
        with suppress(OSError):
            os.chmod(tmp, 0o600)
        os.replace(tmp, STATE)
        try:
            try:
                from .orb import Orb
                Orb(self).run()                  # tkinter needs the main thread
            except Exception as e:
                print(f"no orb: {e}", file=sys.stderr)
            self.quit.wait()
        finally:
            self.close()

    def close(self):
        self.quit.set()
        with self.closing:                       # end() may have come first
            if self.closed.is_set():
                return
            self.events.add("quit")
            self.talk.close()
            self.forget()
            self.closed.set()
        threading.Thread(target=self.httpd.shutdown, daemon=True).start()

    @staticmethod
    def forget():
        with suppress(OSError, ValueError):
            if json.loads(STATE.read_text(encoding="utf-8")).get("pid") == os.getpid():
                STATE.unlink()

    def end(self, patience=2.0):
        """Off means off: when the main thread (the orb's window) or a sound device does not let go, the process ends
        without them. An assistant that still listens after it was closed is the worst that can happen here."""
        self.quit.wait()
        if self.closed.wait(patience):
            return
        threading.Thread(target=self.close, daemon=True).start()     # the running turn and the microphone first
        self.closed.wait(patience)
        self.forget()
        os._exit(0)

    def leave_alone(self, after=60.0):
        """The window it was started for is gone, or a dictation is over: nobody asked it to keep listening."""
        used = time.monotonic()
        while not self.quit.wait(1):
            t = self.talk
            if not self.session or t.brain is not t.local or t.brain.busy or t.dictating or t.speaking or t.awake or t.learning:
                used = time.monotonic()
            elif time.monotonic() - used > after:
                self.quit.set()

    def hotkey(self):
        """A system-wide key that calls it without the name."""
        import ctypes
        from ctypes import wintypes
        mods = {"alt": 1, "ctrl": 2, "control": 2, "shift": 4, "win": 8}
        named = {"space": 0x20, "tab": 9, "home": 0x24, "end": 0x23, "insert": 0x2D, "pause": 0x13,
                 **{f"f{i}": 0x6F + i for i in range(1, 13)}}
        user32, on = ctypes.windll.user32, ""
        while not self.quit.is_set():
            wanted = self.cfg["hotkey"].lower().replace(" ", "")
            if wanted != on:
                user32.UnregisterHotKey(None, 1)
                on, mod, key = wanted, 0x4000, 0             # no repeats while held
                for part in wanted.split("+"):
                    mod |= mods.get(part, 0)
                    key = named.get(part) or (ord(part.upper()) if len(part) == 1 else key)
                if key and mod & 15 and not user32.RegisterHotKey(None, 1, mod, key):
                    self.events.add("error", text=f"the key {wanted} is taken by another program")
            msg = wintypes.MSG()
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == 0x0312:
                    self.press()
            time.sleep(0.05)
        user32.UnregisterHotKey(None, 1)

    def tap(self):
        """A click on the orb: only the microphone, off and on; asleep it is called. Never the answer or the turn."""
        t = self.talk
        if t.learning:
            t.learn(False)
        elif t.muted:
            t.unmute()
        elif t.dictating:
            t.dictate(False)
        elif t.speaking or t.brain.busy or t.approval or t.awake:
            t.mute(True)
        else:
            t.called()

    def press(self):
        """The key: silence it while it speaks or works, else listen."""
        t = self.talk
        if t.learning:
            t.learn(False)
        elif t.muted:
            t.unmute()
        elif t.speaking or t.brain.busy or t.dictating:
            t.dictating = 0.0
            t.stop()
        elif t.awake:
            t.sleep()
        else:
            t.called()

    def status(self):
        t = self.talk
        return {"state": t.state, "attached": getattr(t.brain, "name", ""), "error": t.mic.error, "muted": t.muted,
                "approval": t.approval, "heard": t.heard, "answer": t.answer, "language": language(), "speech": getattr(t.ear, "lang", ""),
                "level": round(t.mic.level, 6), "session": self.session,
                "lesson": t.owner.lesson(), "score": t.owner.score, "need": t.owner.wanted, "learned": t.owner.learned}

    def do(self, a):
        """One command of a client. ValueError: what is wrong with it."""
        t, what = self.talk, a.get("do")
        if what == "status":
            return self.status()
        if what == "press":
            self.press()
        elif what == "listen":
            if t.muted:
                t.mute(False)
            t.called()
        elif what == "stop":
            t.stop()
        elif what == "dictate":
            if t.muted and a.get("on"):
                t.mute(False)
            t.dictate(bool(a.get("on")))
        elif what == "submit":
            t.submit(str(a.get("text") or "").strip()[:4000])
        elif what == "say":
            t.hush()
            t.say(str(a.get("text") or "")[:1000], aloud=a.get("aloud") is True)
        elif what == "mute":
            t.mute(bool(a.get("on")))
        elif what == "approve":
            t.answer_approval(bool(a.get("ok")))
        elif what == "new_chat":
            t.local.new_chat()
        elif what == "learn":
            t.learn(bool(a.get("on")))
        elif what == "slots":
            return t.talker.report(int(t.brain.busy))
        elif what == "devices":
            from .audio import devices
            return devices()
        elif what == "attach":
            name = str(a.get("name") or "window")[:20]
            if t.local.busy:
                return {"error": "busy"}
            t.attach(Remote(name, self.events.add))
            self.events.add("attached", name=name)
        elif what == "detach":
            if getattr(t.brain, "name", "") == str(a.get("name") or "window"):
                t.attach(None)
                self.events.add("attached", name="")
                if self.session:
                    threading.Timer(0.1, self.quit.set).start()
                    return {"ok": True, "ended": True}
        elif what == "mode":                             # the attached chat's permission mode
            if t.brain is not t.local:
                t.brain.mode = str(a.get("mode") or "")
        elif what == "keep":                             # from now on it stays, whoever started it
            self.session = False
        elif what == "turn":
            self.turn(a)
        elif what == "settings":
            before = dict(self.cfg)
            self.cfg.update(save(a.get("values") or {}))
            if (before["mic"], before["speaker"]) != (self.cfg["mic"], self.cfg["speaker"]):
                t.speaker.close()
                if not t.muted:
                    t.mic.open()
            if any(before[k] != self.cfg[k] for k in ("language", "recognizer")):
                self.relearn()
            return {"settings": self.cfg, "restart": any(before[k] != self.cfg[k] for k in ("threads", "device"))}
        elif what == "relearn":                          # the recognizer of another language has been downloaded
            self.relearn()
        elif what == "quit":
            threading.Timer(0.1, self.quit.set).start()
        else:
            raise ValueError(f"unknown command {what!r}")
        return {"ok": True}

    def relearn(self):
        """Another spoken language: its words at once, its recognizer as soon as it is loaded (seconds; until then the
        old one listens). Not downloaded yet: the window offers it, then sends "relearn"."""
        from . import install
        self.talk.speak()
        if not install.ready():
            return

        def load():
            from .engine import Ear
            try:
                ear = Ear(dict(self.cfg))
            except Exception as e:
                return self.events.add("error", text=f"speech recognition: {e}")
            self.talk.ear = ear
            self.events.add("language", language=ear.lang)
        threading.Thread(target=load, daemon=True).start()

    def turn(self, a):
        """The attached client's turn: start, delta, message, approval, end."""
        t = self.talk
        if t.brain is t.local:
            raise ValueError("nothing is attached")
        t.brain.seen = time.monotonic()
        phase = a.get("phase")
        if phase == "start":
            t.brain.busy = True
            t.count, t.answer = 0, ""
            t.begin(str(a.get("prompt") or t.heard))
            if a.get("steps") is False:                  # the terminal does not tell its steps
                t.job.now = "work"
        elif phase == "delta":
            t.on_delta(str(a.get("text") or ""))
        elif phase == "reset":
            t.on_reset()
        elif phase == "message":
            calls = a.get("calls")
            t.on_message(str(a.get("text") or ""), [c for c in calls if isinstance(c, dict)] if isinstance(calls, list) else [])
        elif phase == "think":
            t.on_think(str(a.get("text") or "")[-2000:])
        elif phase == "result":
            t.on_result(str(a.get("text") or ""))
        elif phase == "approval":
            t.on_approval(str(a.get("id") or ""), str(a.get("tool") or ""), a.get("input") if isinstance(a.get("input"), dict) else {})
        elif phase == "approved":                        # answered on the screen
            t.approval = None
        elif phase == "end":
            t.brain.busy = False
            left = t.unanswered()
            t.on_end(str(a.get("error") or ""))
            if left and not a.get("stopped"):
                t.submit(" ".join(left))
        elif phase == "aside":
            t.on_aside(str(a.get("question") or ""), str(a.get("text") or ""), bool(a.get("stopped")))
        else:
            raise ValueError(f"unknown phase {phase!r}")


def handler(service):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, data):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            # a page in a browser cannot set this header without a CORS permission it never gets
            return secrets.compare_digest(self.headers.get("X-Token", "").encode(), service.token.encode())

        def do_GET(self):
            if not self.allowed():
                return self.reply(401, {"error": "unauthorized"})
            url = urlparse(self.path)
            q = {k: v[-1] for k, v in parse_qs(url.query).items()}
            if url.path == "/ping":
                return self.reply(200, {"pid": os.getpid()})
            if url.path == "/events":
                brain = service.talk.brain
                if q.get("who") and q["who"] == getattr(brain, "name", None):
                    brain.seen = time.monotonic()
                try:
                    return self.reply(200, service.events.since(int(q.get("from", -1)), float(q.get("wait", 20))))
                except ValueError as e:
                    return self.reply(400, {"error": str(e)})
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed():
                return self.reply(401, {"error": "unauthorized"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if 0 < n < 1_000_000 else {}
                self.reply(200, service.do(data if isinstance(data, dict) else {}))
            except ValueError as e:
                self.reply(400, {"error": str(e)})
            except Exception as e:
                self.reply(500, {"error": f"{type(e).__name__}: {e}"})
    return Handler


def add_optional():
    """install.add_optional, which never stops the voice: a build that does not work leaves it as it is."""
    from . import install
    with suppress(Exception):
        install.add_optional()


def main():
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.CreateMutexW.restype = ctypes.c_void_p
        for left in range(20, -1, -1):           # the one before may still be closing
            handle = k.CreateMutexW(None, False, "Local\\maxedcode-voice")
            if k.GetLastError() != 183:
                break
            k.CloseHandle(ctypes.c_void_p(handle))
            if not left:
                print("the voice is already running", file=sys.stderr)
                return RUNNING
            time.sleep(0.25)
        # A local model may keep every core busy: recognition is short and must not wait for it
        k.SetPriorityClass(ctypes.c_void_p(-1), 0x8000)
    Service().run()
    return 0

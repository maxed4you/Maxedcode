"""Who answers. Local: a headless maxedcode turn of its own (as the app window runs its turns), in the project
folder "Jarvis", so the conversation is seen in the window too. Remote: the attached window or terminal runs the turn
and passes the text back to be spoken."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path

from ..settings import configs, sections
from . import HOME

AGENT_DIR = Path(__file__).resolve().parents[2]
PROJECT = HOME.parent / "projects" / "Jarvis"
NEW_CHAT_AFTER = 30 * 60                 # seconds of silence after which a new conversation starts
# the files a waiting turn was started with: connection.json, settings.json and the sections config.SETTINGS reads
WATCHED = (configs.SERVER, configs.SETTINGS, *(sections.path(x) for x in ("answers", *sections.AGENT)),
           AGENT_DIR / "maxedcode" / "version.py")
HINT = ("<voice>Spoken request, recognized by ear: a word may be misheard, take the likely meaning. The answer is read "
        "aloud: one to three short plain sentences in the user's language, no markdown, lists, code or paths. Do the "
        "job with the tools, then say the result. Before sending, buying, publishing or deleting anything, say what "
        "exactly and ask.</voice>")
RULES = """# Jarvis

This is the voice assistant's own folder: the user talks, the answers are read aloud. Edit this file to change how it
behaves.

- You are the user's assistant on this computer. "Do it" means do it with the tools: programs, files, web, settings.
- Answer in the language the user spoke, briefly, as a person would say it.
- Files you make go into this folder unless the user names another place; paths of the user's own files are absolute.
- Open programs, press buttons, type and set the volume with the `computer` tool when it is available (several steps
  in one call), web pages in
  the user's browser with `browser`; anything else on Windows with the shell tool.
- When a request can be understood in two very different ways, ask one short question.
"""


def spoken(text, aside=(), did=""):
    """The message for the model. The chat shows only the words (util.visible_user_text drops the <voice> block).
    aside: what the user and the fast voice (talker.py) said to each other meanwhile; did: what was done already while they spoke (early.py)."""
    said = "".join(f"\nUser: {q}\nYou: {a}" for q, a in aside)
    hint = HINT.replace("</voice>", f"\nSaid aloud between you while you worked:{said}</voice>") if said else HINT
    if did:
        hint = hint.replace("</voice>", f"\nWhile the user was still speaking you already {did.replace('<', '(').replace('>', ')')}. Do not do "
                                        "it again, go on from there; undo it if they turned out to want something else.</voice>")
    return f"{hint}\n{text}"


def kill_tree(proc):
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        with suppress(Exception):
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        import signal
        with suppress(Exception):
            os.killpg(proc.pid, signal.SIGKILL)
    with suppress(Exception):
        proc.kill()


class Local:
    """talk: on_delta(text), on_think(text), on_reset(), on_message(text, calls), on_approval(id, tool, input), on_end(error)."""

    def __init__(self, cfg, talk):
        self.cfg, self.talk = cfg, talk
        self.proc = self.warmed = None
        self.last, self.made_of = 0.0, None
        self.sid, self.stopped = "", False
        self.lock = threading.RLock()
        self.dirs, self.checked = HOME / "run", 0.0

    @property
    def busy(self):
        return self.proc is not None

    def new_chat(self):
        with self.lock:
            self.sid = ""
            self._cool()

    def _session(self):
        if not self.sid or self.last and time.monotonic() - self.last > NEW_CHAT_AFTER:
            self.sid, self.last = time.strftime("app-%Y%m%d-%H%M%S-voice"), 0.0
        return self.sid

    def _spawn(self):
        PROJECT.mkdir(parents=True, exist_ok=True)
        rules = PROJECT / "AGENTS.md"
        if not rules.exists():
            rules.write_text(RULES, encoding="utf-8")
        sid = self._session()
        shutil.rmtree(self.dirs / "control", ignore_errors=True)
        for d in ("control", "approvals"):
            (self.dirs / d).mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(AGENT_DIR),
               "AGENT_HEADLESS_STREAM": "1", "AGENT_MODE": self.cfg["mode"], "AGENT_EFFORT": self.cfg["effort"],
               "MAXEDCODE_STANDBY": "1", "AGENT_APPROVAL_DIR": str(self.dirs / "approvals"), "AGENT_CONTROL_DIR": str(self.dirs / "control")}
        group = {} if os.name == "nt" else {"start_new_session": True}
        return subprocess.Popen([sys.executable.replace("pythonw.exe", "python.exe"), str(AGENT_DIR / "local_agent.py"),
                                 "--print", "--output-format", "stream-json", "--session", sid],
                                cwd=PROJECT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **group)

    def _now(self):
        """What a waiting process was started with; when it changes, another one is started."""
        times = [f.stat().st_mtime_ns if f.exists() else 0 for f in WATCHED]
        return times, self.cfg["mode"], self.cfg["effort"], self._session()

    def warm(self):
        """The next turn's process is always ready and waits for its words: loading takes ~1.5-2 s, waiting 50 MB."""
        with self.lock:
            if self.busy:
                return
            now = self._now()
            if self.warmed is not None and self.warmed.poll() is None and now == self.made_of:
                return
            self._cool()
            with suppress(OSError):
                self.warmed, self.made_of = self._spawn(), now

    def _cool(self):
        if self.warmed is not None:
            kill_tree(self.warmed)
        self.warmed = None

    def tick(self):
        if time.monotonic() - self.checked > 5:
            self.checked = time.monotonic()
            self.warm()

    def start(self, text, aside=(), did=""):
        with self.lock:
            self.warm()
            proc, self.warmed = self.warmed, None
            if proc is None:
                return self.talk.on_end("maxedcode did not start")
            self.proc, self.stopped, self.last = proc, False, time.monotonic()
            try:
                proc.stdin.write(spoken(text, aside, did).encode("utf-8"))
                proc.stdin.close()
            except OSError as e:
                self.proc = None
                self.talk.on_end(str(e))
                return
        threading.Thread(target=self._read, args=(proc,), daemon=True).start()

    def _read(self, proc):
        err, result = [], False
        reader = threading.Thread(target=lambda: err.extend(proc.stderr.read().decode("utf-8", "replace").splitlines()),
                                  daemon=True)
        reader.start()
        for raw in proc.stdout:
            try:
                ev = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            kind = ev.get("type")
            if kind == "delta":
                if ev.get("reset"):
                    self.talk.on_reset()
                    continue
                if ev.get("reasoning"):
                    self.talk.on_think(ev["reasoning"])
                if ev.get("text"):
                    self.talk.on_delta(ev["text"])
            elif kind == "assistant":
                msg = ev.get("message") or {}
                self.talk.on_message(str(msg.get("content") or ""), [c.get("function") or {} for c in msg.get("tool_calls") or []])
            elif kind == "approval":
                self.talk.on_approval(ev.get("id"), ev.get("tool"), ev.get("input") or {})
            elif kind == "btw":
                self.talk.on_aside(str(ev.get("question") or ""), str(ev.get("text") or ""))
            elif kind == "result":
                result = True
                self.talk.on_result(str(ev.get("result") or ""))
        proc.wait()
        reader.join(timeout=2)
        asked = self.talk.unanswered()                   # questions the turn ended before
        left = [] if self.stopped else self._unread() + asked
        with self.lock:
            self.proc, self.last = None, time.monotonic()
        self.warm()
        error = "" if result or self.stopped else ("\n".join(x for x in err[-3:] if x.strip()) or f"exit {proc.returncode}")
        self.talk.on_end(error)
        if left:
            self.talk.submit(" ".join(left))

    def _unread(self):
        """What was said during the turn's last step: the turn did not read it, so it is the next question."""
        out = []
        for f in sorted((self.dirs / "control").glob("steer-*.json")):
            with suppress(OSError, ValueError):
                out.append(json.loads(f.read_text(encoding="utf-8"))["shown"])
                f.unlink()
        return out

    def steer(self, text, aside=()):
        self._put(f"steer-{time.time_ns()}", {"text": spoken(text, aside), "shown": text})

    def question(self, text):
        """Asked between two steps of the turn, with its history but outside of it (headless control_btw)."""
        self._put(f"btw-{time.time_ns()}", {"question": text})
        return True

    def _put(self, rid, data):
        path = self.dirs / "control" / f"{rid}.json"
        tmp = path.with_suffix(".tmp")
        with suppress(OSError):
            tmp.write_text(json.dumps({"id": rid, **data}), encoding="utf-8")
            os.replace(tmp, path)

    def approve(self, rid, ok):
        path = self.dirs / "approvals" / f"{rid}.json"
        tmp = path.with_suffix(".tmp")
        with suppress(OSError):
            tmp.write_text(json.dumps({"decision": "allow" if ok else "deny"}), encoding="utf-8")
            os.replace(tmp, path)

    def stop(self):
        self.stopped = True
        kill_tree(self.proc)

    def close(self):
        self.stop()
        with self.lock:
            self._cool()


class Remote:
    """The attached window or terminal: it gets the words as events and reports its turn through service.py."""

    def __init__(self, name, emit):
        self.name, self.emit = name, emit
        self.mode = ""                   # the chat's permission mode, told by the window; not known: nothing is done early
        self.busy, self.seen = False, time.monotonic()

    def start(self, text, aside=(), did=""):
        self.emit("command", text=text, message=spoken(text, aside, did))

    steer = start

    def question(self, text):
        """The window asks its turn as /btw does; the terminal has no way to do it unseen."""
        if self.name != "window":
            return False
        self.emit("question", question=text)
        return True

    def warm(self):
        pass

    tick = new_chat = close = warm

    def approve(self, rid, ok):
        self.emit("approve", id=rid, ok=ok)

    def stop(self):
        self.emit("stop")

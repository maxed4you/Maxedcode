"""maxedcode app: the window's local web server (stdlib only, no Node, no build step).

    python local_agent.py --app [--port 3077]          the window (webapp/window.py), or the page in a browser
    python local_agent.py --app --serve [--port 3077]  this server; prints "maxedcode app: http://127.0.0.1:<port>/?t=<token>"

The window (desktop/electron) starts this server with `--app --serve` in the background, or reuses it.

The page (the Angular app in webapp/ui) talks to this server; the server runs maxedcode exactly as the CLI's headless mode does:
one turn = `local_agent.py --print --output-format stream-json --session <id>` in the chat's folder, with
AGENT_MODE (plan/auto) and AGENT_EFFORT. Its JSON lines are relayed to the page as they come. So the window
has the CLI's prompt, tools, cache and sessions (~/.maxedcode/sessions): a chat started here opens in /history
and the other way round.

Only this machine can reach it (127.0.0.1) and only a browser that opened the printed URL: the token is turned
into a SameSite=Strict cookie, and every other request without it is refused.
"""
import hashlib
import itertools
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from contextlib import suppress

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import plat, util
from ..settings import sections, texts, trust
from ..voice import web as voice
from . import app_config, ghosts
from .places import places
from .pty import Pty

# The window's page: the Angular app of ui/ in the repository, built into webapp/ui (`npm run build` in ui/; the
# release and the installer bring it built)
PAGE = Path(__file__).resolve().parent / "ui"
NOT_BUILT = "The window's page is not built yet: run `npm install` and `npm run build` in the ui folder."
AGENT_DIR = Path(__file__).resolve().parents[2]
AGENT = AGENT_DIR / "local_agent.py"
# a server started again in place (restart) keeps the token: the open window and its cookie stay valid
TOKEN = os.environ.pop("MAXEDCODE_APP_TOKEN", "") or secrets.token_urlsafe(24)
BOOT = secrets.token_hex(4)          # the page waits for another one after "update now"
COOKIE = "mxapp"
MODES = {"plan", "auto", "manual", "accept-edits"}   # as the TUI's modes; Manual / Accept edits ask in the window
APPROVALS = Path.home() / ".maxedcode-app" / "approvals"   # the window's answers to a turn's approval requests
CONTROL = Path.home() / ".maxedcode-app" / "control"       # the window's asks of a running turn: messages, mode, /btw
# How long each turn, model step and tool took, and a helper's reasoning: the session file keeps only messages
# (extra keys there would go to the model), so a reopened chat got them from here.
TIMES = Path.home() / ".maxedcode-app" / "times"
HELPERS = {"browser", "subagent"}     # tools whose `child` events belong to their card
# A turn's effort level: a built-in name or one the model's server advertises. The page gets the full list from
# /api/efforts and shows it as its slider; an unknown word is simply not sent with the turn.
EFFORTS = {"off", "low", "medium", "high", "ultra", "xhigh", "max", "none"}
EFFORTS_CACHE = {"at": 0.0, "list": []}   # the levels asked of the server, at most once per 60 s

def effort_list():
    """The levels the current model has (config.server_efforts), or the usual five while nobody says.
    Asked in a fresh process: this one keeps the server it was started with, the user may have switched since."""
    now = time.monotonic()
    if now - EFFORTS_CACHE["at"] > 60 or not EFFORTS_CACHE["list"]:
        got = module("maxedcode.settings.appsettings", "efforts", timeout=20)
        levels = [e for e in got.get("efforts") or [] if isinstance(e, str)] or ["off", "low", "medium", "high", "ultra"]
        EFFORTS_CACHE["at"], EFFORTS_CACHE["list"] = now, levels
        EFFORTS.update(levels)               # a level of the model's own goes with the turn as well
    return list(EFFORTS_CACHE["list"])
RUNS = {}                     # session id -> running turn (Run)
PTYS = {}                     # terminal id -> {"pty": Pty, "cwd": folder}: the side panel's terminals
RUNS_LOCK = threading.Lock()
UPLOAD_LIMIT = 100_000_000      # one dropped or pasted file (the page attaches a bigger one by its path: upload-limit.ts)
ATTACHMENTS = Path.home() / ".maxedcode-app" / "attachments"
ARCHIVED = Path.home() / ".maxedcode-app" / "archived.json"   # the window's archived chats (ids); the files stay
TOOL_CHARS = 30_000           # a tool result shown in a card (the model saw maxedcode's own clip)
LAST_SEEN = [time.monotonic()]       # the last request of a page
QUIT_WHEN_IDLE = threading.Event()   # the launcher's window closed: exit once no turn runs and no page is left
# the page in a browser tab (webapp/window.py): nobody reports the tab closing and a page load must not cancel
# the wish, so the server exits once idle even with a page that loaded again
QUIT_STICKY = threading.Event()
# the window (desktop/electron) closed for real: exit as soon as no turn runs, without IDLE_GRACE. Reusing an old
# server for the next window kept a downloaded update from ever installing ("installs at the next start")
QUIT_NOW = threading.Event()
RESTART = threading.Event()          # "update now": the server ends, installs the download and starts again
# a turn in a session of its own (macOS / Linux): kill_tree ends its whole process group
POPEN_GROUP = {} if os.name == "nt" else {"start_new_session": True}
IDLE_GRACE = 90               # seconds without a page request (an open window pings every 30 s)


def is_token(value):
    """The launcher's token? (as bytes: compare_digest raises on a str with non-ASCII characters)"""
    return secrets.compare_digest(str(value).encode("utf-8", "replace"), TOKEN.encode("utf-8"))


def agent_env(**extra):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(AGENT_DIR)}
    env.update({k: v for k, v in extra.items() if v})
    return env


def kill_tree(proc):
    """The turn runs PowerShell, Python and test children: stop the whole tree."""
    if proc.poll() is None:
        if os.name != "nt":
            import signal
            with suppress(Exception):
                os.killpg(proc.pid, signal.SIGKILL)     # the turn's own session (POPEN_GROUP)
        with suppress(Exception):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with suppress(Exception):
            proc.kill()


def control_dir(sid):
    """The folder a running turn takes the window's asks from."""
    ghost = ghosts.get(sid)
    return ghost.folder / "control" if ghost else CONTROL / sid


def run_agent(sid, cwd, prompt, mode, effort, btw=False):
    args = [sys.executable, str(AGENT), "--print", "--output-format", "stream-json", "--session", sid]
    if btw:
        args.insert(3, "--btw")
    ghost = ghosts.get(sid)
    proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=agent_env(AGENT_HEADLESS_STREAM="1", AGENT_MODE=mode, AGENT_EFFORT=effort,
                                          AGENT_APPROVAL_DIR=str(APPROVALS), AGENT_CONTROL_DIR=str(control_dir(sid)),
                                          **(ghost.env() if ghost else {})),
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **POPEN_GROUP)
    text = ghost.stdin(prompt) if ghost else prompt
    proc.stdin.write(text.encode("utf-8"))      # through stdin: no command-line quoting
    proc.stdin.close()          # the child sees the end of it; stdout is read line by line, never communicate() after this
    return proc


SIDE_LIMIT = 900        # seconds a side question may take


def btw_answer(sid, cwd, question, effort=None, started=None, said=None):
    """One side question as its own headless --btw run (no turn of the chat runs); returns (text, error, status).
    started(proc): the caller may stop it. said(line): its reasoning and text as they are written (`btw_delta`
    lines without an id); when it raises (the page left) the run ends."""
    proc = run_agent(sid, cwd, question, None, effort, btw=True)
    if started:
        started(proc)
    overdue, err, answer = threading.Event(), [], None

    def give_up():
        overdue.set()
        kill_tree(proc)
    limit = threading.Timer(SIDE_LIMIT, give_up)
    limit.daemon = True
    limit.start()
    reader = threading.Thread(target=lambda: err.extend(proc.stderr.read().decode("utf-8", "replace").strip().splitlines()),
                              daemon=True)
    reader.start()
    try:
        for raw in proc.stdout:
            try:
                ev = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if ev.get("type") == "result":
                answer = str(ev.get("result") or "")
            elif ev.get("type") == "delta" and said:
                said({**ev, "type": "btw_delta"})
        proc.wait()
        reader.join(timeout=2)
    finally:
        limit.cancel()
        if proc.poll() is None:
            kill_tree(proc)
        for pipe in (proc.stdout, proc.stderr):
            with suppress(Exception):
                pipe.close()
        prune_chat_dir(cwd)
    if answer is not None:
        return answer, None, 200
    if overdue.is_set():
        return None, "no answer in 15 minutes", 504
    return None, (err or ["no answer"])[-1], 500


def btw_line(rid, question, text, error):
    """The last line of a side question: its whole answer, or why there is none."""
    return {"type": "btw", "id": rid, "question": question, "text": text or error or "no answer",
            **({} if text else {"failed": True})}


def steer_files(sid):
    """The messages sent to the chat's running turn that the model has not read: [{"id", "text", "shown"}], oldest first."""
    out = []
    for f in sorted(control_dir(sid).glob("steer-*.json")):
        with suppress(OSError, ValueError):
            data = json.loads(f.read_text(encoding="utf-8"))
            if str(data.get("text") or "").strip():
                out.append({"id": f.stem, "text": str(data["text"]), "shown": str(data.get("shown") or data["text"])})
    return out


def clear_control(sid, keep_steer=False):
    """Empty a chat's control folder. keep_steer: messages nobody has read yet are not thrown away."""
    where = control_dir(sid)
    if not keep_steer or not steer_files(sid):
        shutil.rmtree(where, ignore_errors=True)
        return
    for f in where.iterdir():
        if not f.name.startswith("steer-"):
            with suppress(OSError):
                f.unlink()


class Run:
    """One turn, owned by the server and not by the page (as in the old window, whose host ran the agent):
    the page may leave (another chat, a reload, the window closed) and come back. The turn's lines are kept,
    so a page that comes back gets the chat as of the turn's start plus every line so far, then the new ones.
    Only /api/stop ends a turn early."""

    def __init__(self, sid, cwd, prompt, proc, before):
        self.sid, self.cwd, self.prompt, self.proc = sid, cwd, prompt, proc
        self.before = before            # the chat as of the turn's start (the file is saved after every step)
        self.started = time.time()
        self.lines = []                 # the turn's JSON lines, as sent to the page
        self.done = False
        self.closing = False            # the process is over: /api/btw answers on its own, no more queueing
        self.stopped = False            # /api/stop: nothing more is started for this turn
        self.side = None                # the process answering a leftover /btw
        self.new_title = ""             # renamed while it runs: the turn writes the file, so it is applied after
        self.cond = threading.Condition()
        self.add({"type": "session", "id": sid, "cwd": cwd})
        threading.Thread(target=self.pump, daemon=True).start()

    def add(self, obj):
        line = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        with self.cond:
            self.lines.append(line + b"\n")
            self.cond.notify_all()

    def stop(self):
        """Ends the turn now, with what would follow it: a /btw it has not answered gets no run of its own."""
        self.stopped = True
        kill_tree(self.proc)
        if self.side is not None:
            kill_tree(self.side)

    def side_started(self, proc):
        self.side = proc
        if self.stopped:                # stopped while it was starting
            kill_tree(proc)

    def pump(self):
        err = []
        reader = threading.Thread(target=lambda: err.extend(self.proc.stderr.read().decode("utf-8", "replace").splitlines()),
                                  daemon=True)
        reader.start()
        try:
            for raw in self.proc.stdout:
                text = raw.decode("utf-8", "replace").strip()
                chat = ghosts.taken(text)
                if chat is not None:
                    ghost = ghosts.get(self.sid)
                    if ghost and chat:
                        ghost.chat = chat
                elif text.startswith("{"):
                    self.add(text.encode("utf-8"))
            self.proc.wait()
            reader.join(timeout=2)
            with suppress(Exception):
                save_times(self.sid, self.cwd, self.started, self.lines)
            prune_chat_dir(self.cwd)
            with RUNS_LOCK:
                self.closing = True       # from here /api/btw answers on its own, never queues here again
            if self.new_title:
                with suppress(OSError, ValueError):
                    rename(self.sid, self.cwd, self.new_title)
            try:
                self.answer_leftover_btw()
            except Exception:             # the exit line is the contract every watcher waits for: it always comes
                import traceback
                traceback.print_exc()
            left = steer_files(self.sid)
            if left:            # stopped or over before the model read them: the page sends them as the next turn
                self.add({"type": "steer_left", "items": left})
            self.add({"type": "exit", "code": self.proc.returncode, "stderr": "\n".join(err[-8:])})
        finally:
            clear_control(self.sid, keep_steer=True)     # unread messages stay until a turn or the page takes them
            for pipe in (self.proc.stdout, self.proc.stderr):
                with suppress(Exception):
                    pipe.close()
            with RUNS_LOCK:
                if RUNS.get(self.sid) is self:
                    RUNS.pop(self.sid)
            with self.cond:
                self.done = True
                self.cond.notify_all()

    def answer_leftover_btw(self):
        """/btw questions the turn ended before the agent picked up: answer each here in its own run, so a
        question the page asked always gets its line before the turn's exit."""
        with suppress(OSError):
            files = sorted(control_dir(self.sid).glob("btw-*.json"))
        for f in files:
            try:
                payload = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            question = str(payload.get("question") or "").strip()
            rid = str(payload.get("id") or f.stem)
            with suppress(OSError):
                f.unlink()
            if not question:
                continue
            if self.stopped:
                self.add({"type": "btw", "id": rid, "question": question, "text": "stopped", "stopped": True})
                continue
            self.add({"type": "btw_start", "id": rid, "question": question})
            try:
                text, error, _code = btw_answer(self.sid, self.cwd, question, started=self.side_started,
                                                said=lambda line, rid=rid: self.add({**line, "id": rid}))
            except Exception as e:      # a failed side question is a line of its own, never the turn's exit
                text, error = None, f"{type(e).__name__}: {e}"
            if self.stopped and text is None:
                self.add({"type": "btw", "id": rid, "question": question, "text": "stopped", "stopped": True})
                continue
            self.add(btw_line(rid, question, text, error))

    def follow(self, start=0):
        """The lines from `start` on, then each new one as it comes, until the turn ends."""
        i = max(0, int(start))
        while True:
            with self.cond:
                while i >= len(self.lines) and not self.done:
                    self.cond.wait()
                batch, done = self.lines[i:], self.done
            i += len(batch)
            yield from batch
            if done and i >= len(self.lines):
                return

    def title(self):
        return self.new_title or clean_title(util.visible_user_text(self.prompt) or self.prompt)[:60] or "New session"


def times_file(sid):
    return TIMES / f"{sid}.json"


def load_times(sid):
    """{"turns": {"<n>": {"ms", "model": [ms per step]}}, "tools": {call id: ms}, "think": {call id: [[step, text]]}}"""
    ghost = ghosts.get(sid)
    with suppress(OSError, ValueError):
        data = ghost.times if ghost else json.loads(times_file(sid).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {"turns": {}, "tools": {}, "think": {}}


def save_times(sid, cwd, started, lines):
    """A finished turn's timings from its stream-json lines, under the turn's number in the saved chat."""
    turn = {"ms": int((time.time() - started) * 1000), "model": []}
    turns = [turn]            # a message sent while the turn ran opens a part of its own, as the saved chat shows it
    tools, think, acts, open_helpers = {}, {}, {}, []
    for raw in lines:
        with suppress(ValueError):
            ev = json.loads(raw)
            kind = ev.get("type")
            if kind == "steer" and not ev.get("denied"):
                turn = {"ms": 0, "model": []}
                turns.append(turn)
            elif kind == "assistant":
                turn["model"].append(int(ev.get("model_ms") or 0))
                for c in (ev.get("message") or {}).get("tool_calls") or []:
                    if (c.get("function") or {}).get("name") in HELPERS:
                        open_helpers.append(c.get("id"))
            elif kind == "tool_result":
                if ev.get("id"):
                    tools[ev["id"]] = int(ev.get("ms") or 0)
                if ev.get("id") in open_helpers:
                    open_helpers.remove(ev["id"])
            elif kind == "child" and ev.get("think") and open_helpers:
                think.setdefault(open_helpers[-1], []).append([ev.get("step") or 0, ev["think"]])
            elif kind == "child" and ev.get("text") and open_helpers:
                acts.setdefault(open_helpers[-1], []).append(ev["text"])
    if not any(x["model"] for x in turns):
        return
    if len(turns) > 1:       # the whole time is known, not each part's: the time its model steps took
        for x in turns:
            x["ms"] = sum(x["model"])
    n = sum(1 for m in transcript(sid, cwd)["items"] if m["role"] == "user") - len(turns) + 1
    data = load_times(sid)
    for i, x in enumerate(turns):
        data.setdefault("turns", {})[str(n + i)] = x
    data.setdefault("tools", {}).update(tools)
    data.setdefault("think", {}).update(think)
    data.setdefault("acts", {}).update(acts)
    ghost = ghosts.get(sid)
    if ghost:
        ghost.times = data
        return
    TIMES.mkdir(parents=True, exist_ok=True)
    times_file(sid).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def clean_title(text):
    """Old-window attachments start the title as [File "name" (size, sha256:…)]: keep just the name."""
    return re.sub(r'\[File "([^"]+)"[^\]]*(?:\]|$)\s*', r"\1 ", str(text or "")).strip()


# The window lists its own chats, as the old window did: ids it made ("app-<time>") and the ones the old
# DeepSeek Harness window made ("session-<uuid>"). Terminal sessions stay in the CLI's /history.
APP_PREFIXES = util.WINDOW_PREFIXES
# A chat works in a project folder the user picked; without one it works in its own folder <chats>\<chat id>, made
# when a turn or the user needs it and removed again while empty. <chats> is ~\.maxedcode\chats, next to the CLI's
# sessions and memory, or the folder chosen in Settings -> General: chats_folder in general.json,
# and WORKSPACE_FILE for the browser extension's host (chrome/host.py).
WORKSPACE_FILE = Path.home() / ".maxedcode-app" / "workspace.txt"
# The window's language (its own localStorage holds it): the browser extension follows it (chrome/host.py)
LANG_FILE = Path.home() / ".maxedcode-app" / "lang.txt"
LANGS = tuple(texts.languages())       # the languages of maxedcode/texts.csv
SHARED_DEFAULT = util.HOME / "chats"
# Where chats without a project used to share one folder: they move to their own folders (move_shared_chats).
OLD_SHARED = Path.home() / "Documents" / "maxedcode"
# The DeepSeek Harness window's default workspace: its chats move to the shared folder (move_old_workspace).
OLD_WORKSPACE = Path.home() / "Documents" / "deepseek-harness" / "default-workspace"
OLD_JUNK = {"debug.log", ".tmp"}      # DSH's own files there


def shared_folder():
    """The folder of chats without a project."""
    with suppress(OSError):
        p = Path(sections.get("general")["chats_folder"] or WORKSPACE_FILE.read_text(encoding="utf-8").strip())
        if p.is_absolute() and p.is_dir():
            return p
    return SHARED_DEFAULT


def chat_dir(path):
    """`path` if it is the own folder of a chat without a project (<chats>\\<window chat id>), else None."""
    with suppress(Exception):
        p = Path(str(path or ""))
        if p.is_absolute() and p.parent == shared_folder() and valid_session(p.name) and p.name.startswith(APP_PREFIXES):
            return p
    return None


def work_dir(path, sid):
    """The folder a turn of chat `sid` runs in: the chats folder itself means "no project", which is the chat's
    own folder; that folder (or one asked for by the page) is made now."""
    p = Path(str(path or ""))
    ghost = ghosts.get(sid)
    if ghost and (not p.is_absolute() or p in (shared_folder(), ghost.folder / ghosts.WORK)):
        return str(ghost.work())
    with suppress(Exception):
        if p.is_absolute() and p == shared_folder():
            p = p / sid
    # the chat's own folder, also under an older chats folder (Settings -> General changed it): a missing one ran
    # the turn in the user's home and saved a second copy of the chat there
    if chat_dir(p) or (p.is_absolute() and p.name == sid and str(sid).startswith(APP_PREFIXES)
                       and p.parent.is_dir()):
        with suppress(OSError):
            p.mkdir(parents=True, exist_ok=True)
    return folder(p)


def ensure_dir(path):
    """A chat folder removed while empty comes back when the user opens it (explorer, terminal)."""
    p = chat_dir(path)
    if p:
        with suppress(OSError):
            p.mkdir(parents=True, exist_ok=True)
    return path


def prune_chat_dir(path):
    """A chat's own folder the turn left empty is removed: nothing litters the chats folder."""
    p = chat_dir(path)
    if p:
        with suppress(OSError):
            p.rmdir()                   # only when empty


PROJECTS = util.HOME / "projects"     # "New project" in the window: an empty folder here


def new_project(name):
    """A new empty project folder named by the user (characters Windows forbids are dropped; a taken name
    gets " 2", " 3"...)."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(name or "")).strip().rstrip(". ")[:80]
    if not clean or clean.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(?i)(COM|LPT)\d", clean):
        raise ValueError("bad name")
    p, n = PROJECTS / clean, 1
    while p.exists():
        n += 1
        p = PROJECTS / f"{clean} {n}"
    p.mkdir(parents=True)
    return str(p)


def set_shared_folder(path):
    p = Path(str(path or "")).expanduser()
    if not (p.is_absolute() and p.is_dir()):
        raise ValueError("not a folder")
    WORKSPACE_FILE.parent.mkdir(parents=True, exist_ok=True)
    WORKSPACE_FILE.write_text(str(p), encoding="utf-8")
    sections.write("general", {"chats_folder": str(p)})
    return str(p)


def move_sessions(old, new):
    """Moves the sessions (window chats and terminal sessions) of folder `old` to folder `new`: the files go to
    new's session folder with cwd rewritten, the search index and the project memory follow. -> moved count."""
    src = util.SESS / util.hash_cwd(old)
    if not src.is_dir():
        return 0
    dst = util.sess_dir(new)
    moved = 0
    for f in list(src.glob("*.json")):
        with suppress(OSError, ValueError):
            data = json.loads(f.read_text(encoding="utf-8"))
            data["cwd"] = str(new)
            target = dst / f.name
            if target.exists():
                continue
            target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            f.unlink()
            util.index_session(data.get("msgs") or [], data.get("id") or f.stem, cwd=new, path=target, ts=data.get("ts"))
            moved += 1
    if util.SESSION_INDEX.exists():
        with suppress(Exception):
            with util._index_db() as db, db:
                db.execute("DELETE FROM session_search WHERE cwd_hash=?", (src.name,))
    with suppress(OSError):
        src.rmdir()                     # only when empty
    from ..settings.config import MEM_DIR
    old_mem, new_mem = MEM_DIR / util.hash_cwd(old), MEM_DIR / util.hash_cwd(new)
    if old_mem.is_dir() and not new_mem.exists():
        with suppress(OSError):
            old_mem.rename(new_mem)
    return moved


def move_shared_chats():
    """Once: the window's chats that shared Documents\\maxedcode get their own (not yet made) folders under the
    chats folder; the old folder is removed when nothing is left in it. A folder set in Settings is left alone."""
    src = util.SESS / util.hash_cwd(OLD_SHARED)
    if WORKSPACE_FILE.exists() or not src.is_dir():
        return 0
    moved = 0
    for f in list(src.glob("*.json")):
        with suppress(OSError, ValueError):
            data = json.loads(f.read_text(encoding="utf-8"))
            sid = data.get("id") or f.stem
            # a chat, or a subagent session of one: it goes with its chat (deleting the chat deletes it too)
            owner = sid if sid.startswith(APP_PREFIXES) else str(data.get("parent_sid") or "")
            if not (valid_session(owner) and owner.startswith(APP_PREFIXES)):
                continue
            new = SHARED_DEFAULT / owner
            data["cwd"] = str(new)
            target = util.sess_dir(new) / f.name
            if target.exists():
                continue
            target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            f.unlink()
            util.index_session(data.get("msgs") or [], sid, cwd=new, path=target, ts=data.get("ts"))
            moved += 1
    with suppress(OSError):
        src.rmdir()                     # only when empty: terminal sessions there stay
    with suppress(OSError):
        OLD_SHARED.rmdir()              # only when empty: files the chats made stay where they are
    return moved


def move_old_workspace():
    """Once: the chats of the DeepSeek Harness default workspace move to the shared folder, its files too (DSH's
    own log and temp folder are dropped), and the empty deepseek-harness folder is removed."""
    if not OLD_WORKSPACE.is_dir():
        return
    new = shared_folder()
    new.mkdir(parents=True, exist_ok=True)
    move_sessions(OLD_WORKSPACE, new)
    for item in list(OLD_WORKSPACE.iterdir()):
        with suppress(OSError):
            if item.name in OLD_JUNK:
                shutil.rmtree(item) if item.is_dir() else item.unlink()
            elif not (new / item.name).exists():
                shutil.move(str(item), str(new / item.name))
    for d in (OLD_WORKSPACE, OLD_WORKSPACE.parent):
        with suppress(OSError):
            d.rmdir()                   # only when empty: a file left behind keeps it


def new_session_id():
    """A window chat id: "app-" + the CLI's time format, unique among the sessions."""
    base = time.strftime("app-%Y%m%d-%H%M%S")
    sid, n = base, 1
    while util.session_path(sid).exists() or sid in RUNS:
        n += 1
        sid = f"{base}-{n}"
    return sid


def valid_session(sid):
    return isinstance(sid, str) and 0 < len(sid) <= 100 and all(c.isalnum() or c in "-_" for c in sid)


def folder(path):
    """An existing folder (absolute), else the user's home."""
    with suppress(Exception):
        p = Path(str(path or "")).expanduser()
        if p.is_absolute() and p.is_dir():
            return str(p)
    return str(Path.home())


def sessions():
    """The window's chats of every folder, newest first (APP_PREFIXES)."""
    out = []
    with RUNS_LOCK:
        runs = dict(RUNS)
    archived = archived_ids()
    for s in util.list_sessions(all_cwds=True, window=True):
        if not str(s["id"]).startswith(APP_PREFIXES) or (s["empty"] and s["id"] not in runs):
            continue
        run = runs.pop(s["id"], None)
        title = run.title() if run and (s["empty"] or run.new_title) else clean_title(s["title"])
        out.append({"id": s["id"], "title": title or "New session", "ts": s["ts"], "cwd": s["cwd"],
                    "project": s["project"], "running": run is not None, "archived": s["id"] in archived})
    for ghost in list(ghosts.CHATS.values()):        # temporary chats: a list of their own in the sidebar
        run = runs.pop(ghost.id, None)
        if run or ghost.chat:
            title = run.title() if run and (not ghost.chat or run.new_title) else clean_title(ghost.chat.get("title"))
            cwd = run.cwd if run else str(ghost.chat.get("cwd") or "")
            out.append({"id": ghost.id, "title": title or "New session", "ts": ghost.chat.get("ts") or run and run.started or 0,
                        "cwd": cwd, "project": Path(cwd).name, "running": run is not None, "ghost": True})
    # a new chat has no file until its first step ends: it is listed from its turn
    for run in runs.values():
        out.append({"id": run.sid, "title": run.title(), "ts": run.started, "cwd": run.cwd,
                    "project": Path(run.cwd).name, "running": True})
    return sorted(out, key=lambda x: -x["ts"])


def archived_ids():
    with suppress(OSError, ValueError):
        return set(json.loads(ARCHIVED.read_text(encoding="utf-8")))
    return set()


def archive(sid, on):
    """Archive a chat (it leaves the list, nothing is deleted) or bring it back."""
    ids = archived_ids()
    (ids.add if on else ids.discard)(sid)
    ARCHIVED.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVED.write_text(json.dumps(sorted(ids)), encoding="utf-8")
    return {"id": sid, "archived": bool(on)}


def search(query, limit=40):
    """The window's chats whose text has every word of the query (the CLI's /search index, all folders),
    one hit per chat with a snippet, best first."""
    terms = re.findall(r"\w+", str(query or ""), flags=re.UNICODE)
    if not terms or not util.SESSION_INDEX.exists():
        return []
    match = " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)
    try:
        with util._index_db() as db, db:
            rows = db.execute("SELECT session_id, snippet(session_search,3,'\u2039','\u203a',' … ',14) "
                              "FROM session_search WHERE session_search MATCH ? ORDER BY rank LIMIT 400", (match,)).fetchall()
    except Exception:          # sqlite3.Error, or an index from an older version: search is optional
        return []
    out, seen = [], set()
    for sid, snippet in rows:
        if sid in seen or not str(sid).startswith(APP_PREFIXES):
            continue
        seen.add(sid)
        out.append({"id": sid, "snippet": " ".join(str(snippet or "").split())})
        if len(out) >= limit:
            break
    return out


def saved_chat(sid, cwd):
    """A chat's session: (its file, its fields); a temporary one has no file (None)."""
    ghost = ghosts.get(sid)
    if ghost:
        return None, dict(ghost.chat)
    path = util.session_path(sid, cwd or None)
    return path, json.loads(path.read_text(encoding="utf-8"))


def transcript(sid, cwd):
    """A saved session as the page draws it: user text, assistant reasoning/text/tool calls, tool results.
    Service messages (system, <env>, memory, repo map, compaction) are left out, as in the TUI."""
    _path, data = saved_chat(sid, cwd)
    items, mode = [], None
    for m in (data.get("archive") or []) + (data.get("msgs") or []):
        role = m.get("role")
        if role == "user":
            found = re.search(r'<user_input mode="(\w+)"', str(m.get("content") or ""))
            if found:
                mode = "plan" if found.group(1) == "plan" else "auto"     # the chat goes on in its last mode
            text = util.visible_user_text(m.get("content"))
            if text:
                items.append({"role": "user", "text": text})
        elif role == "assistant":
            think, text = util.split_think(str(m.get("content") or ""))
            calls = [{"id": c.get("id"), "name": (c.get("function") or {}).get("name"),
                      "args": (c.get("function") or {}).get("arguments") or "{}"} for c in m.get("tool_calls") or []]
            items.append({"role": "assistant", "reasoning": m.get("reasoning_content") or think,
                          "text": text.strip(), "calls": calls})
        elif role == "tool":
            content = m.get("content")
            if isinstance(content, list):
                content = "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
            items.append({"role": "tool", "id": m.get("tool_call_id"), "content": str(content or "")[:TOOL_CHARS]})
    return {"id": data.get("id") or sid, "cwd": data.get("cwd") or cwd, "items": items, "mode": mode}


def rename(sid, cwd, title):
    """A chat's own name: the session file's title (what /history and the sidebar show)."""
    title = " ".join(title.split())[:120]
    if not title:
        raise ValueError("empty title")
    path, data = saved_chat(sid, cwd)
    data["title"] = data["name"] = title
    if path is None:
        ghosts.get(sid).chat = data
        return {"id": sid, "title": title}
    util.write_json(path, data)          # write_text emptied the file when the history held a lone surrogate
    return {"id": sid, "title": title}


def fork(sid, cwd, turns, files=False):
    """A new chat with this one's history up to the end of its `turns`-th turn (the "fork from here" button).
    The prefix and the kept messages are the same, so the fork's next turn reuses the prompt cache.
    files=True also puts the files back as they were after that turn (the TUI's /rewind): every checkpoint of
    a later turn of this chat is undone."""
    path, data = saved_chat(sid, cwd)
    archived, msgs = data.get("archive") or [], data.get("msgs") or []
    kept, seen = [], 0
    for m in archived + msgs:            # the turns transcript() shows: the ones compaction replaced count too
        if m.get("role") == "user" and util.visible_user_text(m.get("content")):
            seen += 1
            if seen > turns:
                break
        kept.append(m)
    if len(kept) >= len(archived):
        old, history = archived, kept[len(archived):]
    else:                                # before a compaction: the start of the chat + its own messages up to there
        def summary(m):
            return m.get("role") == "user" and str(m.get("content") or "").startswith("<compact ")
        head = list(itertools.takewhile(lambda m: m.get("role") in ("system", "user") and not summary(m)
                                        and not (m.get("role") == "user" and util.visible_user_text(m.get("content"))), msgs))
        old, history = [], head + [m for m in kept if not summary(m)]
    new = new_session_id() if path else ghosts.new().id         # a copy of a temporary chat is a temporary one
    title = (util.clean_title(data.get("title")) or util.session_title(archived + msgs) or "New session")[:100]
    out = {**data, "id": new, "title": title + " (fork)", "name": "", "ts": time.time(), "msgs": history, "archive": old}
    out.pop("queued", None)
    checkpoints = None
    if path:
        (path.parent / f"{new}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    else:
        copy, old_work = ghosts.get(new), ghosts.get(sid).folder / ghosts.WORK
        if Path(str(out.get("cwd") or "")) == old_work:     # its files go along: the first chat may be closed before it
            shutil.copytree(old_work, copy.folder / ghosts.WORK, dirs_exist_ok=True)
            out["cwd"] = str(copy.work())
        copy.chat, checkpoints = out, ghosts.get(sid).folder / "checkpoints"
    restored = []
    if files:
        from ..tools import undo
        restored = undo.rewind_after([c.get("id") for m in kept for c in m.get("tool_calls") or []], sid, checkpoints)
    return {"id": new, "restored": restored}


def last_error(stderr, code):
    """What went wrong, from a module's error output: its last error line, not a warning a library printed after it
    (such a warning's source line, "  warnings.warn(", was shown as the error)."""
    lines = [x.strip() for x in stderr.splitlines() if x.strip()]
    lines = [x for x in lines if not x.startswith("warnings.warn(") and "Warning:" not in x] or lines
    errors = [x for x in lines if re.match(r"^[\w.]+(Error|Exception|Group)\b", x)]
    return (errors or lines or [f"exit {code}"])[-1]


def module(name, *args, body=None, cwd=None, timeout=60):
    """A maxedcode page module in a fresh process (its config is read when it is imported): its last JSON line."""
    try:
        r = subprocess.run([sys.executable, "-m", name, *args], input=json.dumps(body or {}), capture_output=True,
                           text=True, encoding="utf-8", cwd=str(cwd or Path.home()), env=agent_env(), timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:     # the page gets an answer instead of a request that never ends
        return {"error": f"{name} did not answer in {timeout} s"}
    line = (r.stdout.strip().splitlines() or [""])[-1]
    if line.startswith("{"):
        return json.loads(line)
    return {"error": last_error(r.stderr, r.returncode)}


# Settings -> Start models: one start or stop of a model server at a time (maxedcode.models.launch), owned by this server like
# a turn: loading a big model takes minutes, so the page polls /api/launch?job=1 instead of holding a request.
LAUNCH = {"job": None}
LAUNCH_LOCK = threading.Lock()


def launch_job():
    """What the page shows of the start / stop in progress (or the last one): kind, its lines, the result."""
    j = LAUNCH["job"]
    if not j:
        return None
    return {"id": j["id"], "do": j["do"], "kind": j["kind"], "model": j.get("model"), "ctx": j.get("ctx"),
            "lines": j["lines"][-1:], "pct": j.get("pct"), "result": j["result"],
            "secs": int((j.get("ended") or time.monotonic()) - j["started"]),
            "age": int(time.monotonic() - j["ended"]) if j.get("ended") else 0}


def launch_begin(data):
    """{"do": "start" | "stop" | "cancel", "kind", "model", "ctx", "script", "close"} -> the job."""
    what = data.get("do")
    with LAUNCH_LOCK:
        old = LAUNCH["job"]
        if what == "cancel" or (old and old["result"] is None and what in ("start", "stop")):
            if old and old["result"] is None:
                kill_tree(old["proc"])
                old["result"] = {"ok": False, "error": "cancelled"}
                old["ended"] = time.monotonic()
            if what == "cancel":
                return launch_job()
        if what not in ("start", "stop"):
            return {"error": "do: start, stop or cancel"}
        body = {k: data.get(k) for k in ("kind", "model", "ctx", "script", "way", "opts", "base", "close", "ours")}
        proc = subprocess.Popen([sys.executable, "-m", "maxedcode.models.launch", what], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                errors="replace", cwd=str(Path.home()), env=agent_env(), **POPEN_GROUP,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        proc.stdin.write(json.dumps(body))
        proc.stdin.close()
        job = {"id": secrets.token_hex(4), "do": what, "proc": proc, "lines": [], "result": None,
               "started": time.monotonic(), **body}
        LAUNCH["job"] = job

    def pump():
        for line in proc.stdout:
            with suppress(ValueError):
                obj = json.loads(line)
                if obj.get("done"):
                    with LAUNCH_LOCK:       # a "done" still in the pipe of a cancelled start: it stays cancelled
                        if job["result"] is None:
                            job["result"] = obj
                elif obj.get("text"):
                    job["lines"].append(obj["text"])
                    job["pct"] = obj.get("pct")
        proc.wait()
        with LAUNCH_LOCK:
            if job["result"] is None:
                job["result"] = {"ok": False, "error": f"exit {proc.returncode}"}
            job.setdefault("ended", time.monotonic())
    threading.Thread(target=pump, daemon=True).start()
    return launch_job()


def starting():
    """A model loads now: the server stays until it is up (its start is kept then, and can be stopped later)."""
    job = LAUNCH["job"]
    return bool(job and job["do"] == "start" and job["result"] is None)


OURS = {"key": None, "at": 0.0, "value": None}


def ours_state():
    """launch.ours_now() for the look every 5 s: whose process it is costs a netstat, so that is asked again only when
    the start or its server changed, or after a minute."""
    from ..models import launch, servers
    o = launch.ours()
    if not o or servers.port_down(o["base"]):
        OURS.update(key=None, value=None)
        return None
    key = (o["base"], o.get("pid"), o.get("model"))
    if OURS["key"] != key or time.monotonic() - OURS["at"] > 60:
        OURS.update(value=launch.ours_now(), key=key, at=time.monotonic())
    return OURS["value"]


def model_left():
    """The model a closing window would leave in memory, in words ("" = none): one started from here, or loading."""
    from ..models import launch
    if starting():
        job = LAUNCH["job"]
        return launch.short_model(job.get("model") or "") or job["kind"]
    ours = launch.ours_now()
    return " · ".join(filter(None, [ours["label"], ours["model"]])) if ours else ""


def turn_model_off():
    """The window closes and its model goes with it: in a process of its own, so nobody waits for it."""
    launch_begin({"do": "cancel"})
    subprocess.Popen([sys.executable, "-m", "maxedcode.models.launch", "stop-ours"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(Path.home()), env=agent_env(), **POPEN_GROUP,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def settings(body=None):
    """Settings -> Connection and Answers (maxedcode.settings.appsettings)."""
    if body:
        EFFORTS_CACHE["at"] = 0.0         # maybe another server: its effort levels are asked again
    return module("maxedcode.settings.appsettings", "set" if body is not None else "get", body=body)


WINDOW_ASKS = 120       # a server that answers but never tells its window is asked this many times (10 minutes)
WINDOW = {"base": None, "ctx": 0, "model": "", "asks": 0, "asking": False}      # what the model server told


def model_state():
    """The agent's model server as the settings name it now, and whether it takes a connection: only one on this PC
    is asked (0.5 s at most, launch.is_down), a cloud's or another PC's is never called every few seconds.
    ctx, model: its window and its model, 0 and "" until it tells them (off, or its model still loads; the name may
    come after the window); the page reads the settings again then. ours: a model started from here that still runs,
    the agent's or not (ours_state)."""
    from ..models import launch, servers
    base, kind, key, model = launch.server_settings()
    local = launch.is_local(base) and not servers.offline()
    up = (not servers.port_down(base)) if local else None
    if base != WINDOW["base"] or up is False:
        WINDOW.update(base=base, ctx=0, model="", asks=0)
    elif not (WINDOW["ctx"] and WINDOW["model"] or WINDOW["asking"]) and WINDOW["asks"] < WINDOW_ASKS and not servers.offline() \
            and servers.is_local(servers.host_of(base)):
        WINDOW["asking"] = True         # beside this request: a server that loads may take seconds to answer
        threading.Thread(target=ask_window, args=(base, kind, key, model), daemon=True).start()
    return {"base": base, "kind": kind, "local": local, "up": up, "ctx": WINDOW["ctx"], "model": WINDOW["model"],
            "ours": ours_state()}


def ask_window(base, kind, key, model):
    from ..models import servers
    try:
        info = servers.describe(base, key, kind, model)
        if WINDOW["base"] == base:
            WINDOW["asks"] += bool(info["online"])
            WINDOW["ctx"] = (info["online"] and info["ctx"]) or WINDOW["ctx"]
            WINDOW["model"] = (info["online"] and (info["use"] or info["model"])) or ""
    finally:
        WINDOW["asking"] = False


def cli(cwd, body=None):
    """Settings -> Tools, MCP, Hooks, Permissions, Memory (maxedcode.webapp.appcli), for the chat's folder: project rules, memory and skills are per folder."""
    where = folder(cwd)
    # an MCP sign-in waits for the person in the browser (mcp_auth.WAIT, 5 min): 60 s cut it short
    wait = 360 if isinstance(body, dict) and body.get("do") == "mcp-login" else 60
    return module("maxedcode.webapp.appcli", "set" if body is not None else "get", where, body=body, cwd=where, timeout=wait)


# The Explorer-style "Select Folder" dialog (IFileOpenDialog with FOS_PICKFOLDERS: address bar, search, Quick
# access). .NET Framework's FolderBrowserDialog only has the old "Browse For Folder" tree.
PICK_FOLDER_CS = r'''
using System; using System.Runtime.InteropServices;
public static class MxPick {
  [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] class FileOpenDialogCo {}
  [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IFileDialog {
    [PreserveSig] int Show(IntPtr parent);
    void SetFileTypes(uint c, IntPtr f); void SetFileTypeIndex(uint i); void GetFileTypeIndex(out uint i);
    void Advise(IntPtr e, out uint c); void Unadvise(uint c); void SetOptions(uint fos); void GetOptions(out uint fos);
    void SetDefaultFolder(IShellItem si); void SetFolder(IShellItem si); void GetFolder(out IShellItem si);
    void GetCurrentSelection(out IShellItem si); void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string n);
    void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string n); void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string t);
    void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string t); void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string t);
    void GetResult(out IShellItem si);
  }
  [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellItem {
    void BindToHandler(IntPtr pbc, ref Guid bhid, ref Guid riid, out IntPtr ppv); void GetParent(out IShellItem si);
    void GetDisplayName(uint sigdn, [MarshalAs(UnmanagedType.LPWStr)] out string name);
  }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string path, IntPtr pbc, ref Guid riid, out IShellItem item);
  public static string Folder(string start, string title, IntPtr owner) {
    var d = (IFileDialog)new FileOpenDialogCo();
    uint o; d.GetOptions(out o); d.SetOptions(o | 0x20 | 0x40 | 0x800);   // PICKFOLDERS | FORCEFILESYSTEM | PATHMUSTEXIST
    if (!String.IsNullOrEmpty(title)) d.SetTitle(title);
    try { var g = typeof(IShellItem).GUID; IShellItem si; SHCreateItemFromParsingName(start, IntPtr.Zero, ref g, out si); d.SetFolder(si); } catch {}
    if (d.Show(owner) != 0) return null;
    IShellItem r; d.GetResult(out r); string p; r.GetDisplayName(0x80058000, out p); return p;   // SIGDN_FILESYSPATH
  }
}'''


def pick_folder(start, title=""):
    """The Explorer "Select Folder" dialog, on top of the app window. -> the folder or None (cancelled).
    macOS / Linux: the desktop's own dialog (Finder, zenity, kdialog). The app window shows its own dialog instead
    (desktop/electron): this is for the page in a browser tab."""
    if os.name != "nt":
        return plat.pick_folder(folder(start), title)
    script = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type -TypeDefinition $env:MX_CS; "
              "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; "
              "$p = [MxPick]::Folder($env:MX_START, $env:MX_TITLE, $f.Handle); if ($p) { [Console]::Out.Write($p) }")
    env = {**os.environ, "MX_CS": PICK_FOLDER_CS, "MX_START": folder(start), "MX_TITLE": title or ""}
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command",
                        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + script], capture_output=True,
                       text=True, encoding="utf-8", env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout.strip() or None


def _first(*paths):
    return next((str(p) for p in paths if p and Path(p).exists()), None)


def open_apps():
    """Programs the "Open in" menu offers: the ones found on this computer (File Explorer always)."""
    if os.name != "nt":
        return _open_apps_posix()
    local, pf, pf86 = Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("ProgramFiles", "")), \
        Path(os.environ.get("ProgramFiles(x86)", ""))
    found = {
        "explorer": "explorer.exe",
        "vscode": _first(local / "Programs/Microsoft VS Code/Code.exe", pf / "Microsoft VS Code/Code.exe"),
        "insiders": _first(local / "Programs/Microsoft VS Code Insiders/Code - Insiders.exe"),
        "cursor": _first(local / "Programs/cursor/Cursor.exe"),
        "windsurf": _first(local / "Programs/Windsurf/Windsurf.exe"),
        "pycharm": _first(*sorted((pf / "JetBrains").glob("PyCharm*/bin/pycharm64.exe"), reverse=True)),
        "sublime": _first(pf / "Sublime Text/sublime_text.exe", pf / "Sublime Text 3/sublime_text.exe"),
        "github": _first(local / "GitHubDesktop/GitHubDesktop.exe"),
        "gitbash": _first(pf / "Git/git-bash.exe", pf86 / "Git/git-bash.exe"),
        "terminal": _first(local / "Microsoft/WindowsApps/wt.exe"),
    }
    return {k: v for k, v in found.items() if v}


def open_in(path, app):
    """Open the chat's folder in one of open_apps()."""
    target, exe = folder(path), open_apps().get(app or "explorer")
    if not exe:
        return False
    if os.name != "nt":
        return _open_in_posix(target, app or "explorer", exe)
    with suppress(OSError):
        if app == "gitbash":
            subprocess.Popen([exe, f"--cd={target}"])
        elif app == "terminal":
            subprocess.Popen([exe, "-d", target])
        elif app == "github":
            subprocess.Popen([exe, target])
        else:
            subprocess.Popen([exe, target])
        return True
    return False


# "Open in" on macOS / Linux: key -> how to find it. A .app bundle opens with `open -a`, a command gets the folder.
POSIX_APPS = {
    "vscode": ("code", "Visual Studio Code.app"),
    "insiders": ("code-insiders", "Visual Studio Code - Insiders.app"),
    "cursor": ("cursor", "Cursor.app"),
    "windsurf": ("windsurf", "Windsurf.app"),
    "pycharm": ("pycharm", "PyCharm.app"),
    "sublime": ("subl", "Sublime Text.app"),
    "github": ("github", "GitHub Desktop.app"),
}
LINUX_TERMINALS = ("x-terminal-emulator", "gnome-terminal", "konsole", "kgx", "xfce4-terminal", "tilix", "alacritty",
                   "kitty", "wezterm", "foot", "xterm")


def _open_apps_posix():
    found = {"explorer": "open" if sys.platform == "darwin" else (shutil.which("xdg-open") or "")}
    for key, (cmd, bundle) in POSIX_APPS.items():
        app = None
        if sys.platform == "darwin":
            app = next((str(p) for p in (Path("/Applications", bundle), Path.home() / "Applications" / bundle)
                        if p.exists()), None)
        found[key] = app or shutil.which(cmd)
    if sys.platform == "darwin":
        found["terminal"] = next((str(p) for p in (Path("/Applications/iTerm.app"),
                                                   Path("/System/Applications/Utilities/Terminal.app"),
                                                   Path("/Applications/Utilities/Terminal.app")) if p.exists()), None)
    else:
        found["terminal"] = next((shutil.which(t) for t in LINUX_TERMINALS if shutil.which(t)), None)
    return {k: v for k, v in found.items() if v}


def _open_in_posix(target, app, exe):
    if app == "explorer":
        return plat.open_path(target)
    if exe.endswith(".app"):
        return plat._detached(["open", "-a", exe, target])
    if app == "terminal":
        name = Path(exe).name
        if name in ("gnome-terminal", "xfce4-terminal", "tilix", "kgx"):
            return plat._detached([exe, f"--working-directory={target}"])
        if name == "konsole":
            return plat._detached([exe, "--workdir", target])
        return plat._detached([exe], cwd=target)     # x-terminal-emulator, xterm, kitty ...: the folder as cwd
    return plat._detached([exe, target])


SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", "dist", "build"}


HIDDEN_ATTRIBUTE = 2            # Windows: FILE_ATTRIBUTE_HIDDEN (pagefile.sys, $Recycle.Bin, System Volume Information)
MOST_ROWS = 2000


def list_dir(path, root, hidden=False):
    """One folder level for the file panel: folders first, then files (service folders, dot files and what Windows
    hides only when `hidden` asks for them). A folder that cannot be read says so: `error`."""
    base, p = Path(folder(root)), Path(str(path or root))
    if not p.is_absolute():
        p = base / p
    out, error = [], ""
    try:
        for e in p.iterdir():
            if not hidden and e.name.startswith("."):
                continue
            with suppress(OSError):
                own = e.lstat()          # a junction's own attributes ("Documents and Settings" is hidden, its target is not)
                if not hidden and getattr(own, "st_file_attributes", 0) & HIDDEN_ATTRIBUTE:
                    continue
                with suppress(OSError):  # a file only the system may open (pagefile.sys) still has a row
                    own = e.stat()
                is_dir = e.is_dir()
                if is_dir and not hidden and e.name in SKIP_DIRS:
                    continue
                out.append({"name": e.name, "path": str(e), "dir": is_dir,
                            "size": 0 if is_dir else own.st_size, "mtime": own.st_mtime})
    except OSError as problem:
        error = problem.strerror or str(problem)
    out.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return {"path": str(p), "parent": str(p.parent) if p.parent != p else "", "items": out[:MOST_ROWS],
            "more": max(0, len(out) - MOST_ROWS), "error": error}


RAW_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".svg"}


def raw_headers(path):
    """An uploaded copy lies under its own hash and never changes: the page may keep it (thumbnails do not blink)."""
    with suppress(ValueError, OSError):
        if Path(str(path)).resolve().is_relative_to(ATTACHMENTS.resolve()):
            return {"Cache-Control": "private, max-age=31536000, immutable"}
    return {}


def raw_image(path, limit=25_000_000):
    """An image for the file preview: (bytes, type) or None."""
    p = Path(str(path or ""))
    if p.suffix.lower() not in RAW_TYPES or not p.is_file() or p.stat().st_size > limit:
        return None
    return p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream"


def recycle(path):
    """Delete to the Recycle Bin (the user can restore it), never for good (macOS / Linux: the trash)."""
    if os.name != "nt":
        return plat.trash(path)
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 4, 16, 64, 1024
    op = SHFILEOPSTRUCTW(None, FO_DELETE, str(path) + "\0", None,
                         FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.fAnyOperationsAborted:
        raise OSError("could not move it to the Recycle Bin")


def fs_action(data):
    """The file panel's actions: new file / folder, rename, delete (Recycle Bin), open with Windows, show in
    Explorer. Names are plain names (no folders in them)."""
    act, p = data.get("do"), Path(str(data.get("path") or ""))
    if not p.is_absolute():
        raise ValueError("not an absolute path")
    name = str(data.get("name") or "").strip()
    if act in ("mkdir", "touch", "rename") and (not name or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name in (".", "..")):
        raise ValueError("bad name")
    ensure_dir(p)                       # a chat's own folder removed while empty: back for a new file
    if act == "mkdir":
        (p / name).mkdir()
        return {"path": str(p / name)}
    if act == "touch":
        target = p / name
        if target.exists():
            raise ValueError("already exists")
        target.touch()
        return {"path": str(target)}
    if act == "rename":
        target = p.with_name(name)
        if target.exists() and target != p:
            raise ValueError("already exists")
        p.rename(target)
        return {"path": str(target)}
    if act == "delete":
        if not p.exists() or p.parent == p:
            raise ValueError("nothing there")
        recycle(p)
        return {"deleted": str(p)}
    if act == "start":
        if os.name != "nt":
            return {"ok": plat.open_path(p)}
        os.startfile(str(p))            # the file's own app, as a double click in Explorer
        return {"ok": True}
    if act == "reveal":
        if os.name != "nt":
            return {"ok": plat.reveal(p)}
        subprocess.Popen(["explorer.exe", "/select,", str(p)])
        return {"ok": True}
    raise ValueError("unknown action")


def read_text(path, limit=400_000):
    """A file for the preview: text only, cut at the limit."""
    p = Path(str(path or ""))
    if not p.is_file():
        return {"error": "not a file"}
    st = p.stat()
    with open(p, "rb") as f:        # only the shown part: a multi-GB model or log was read whole
        raw = f.read(limit)
    if b"\0" in raw[:8000]:
        return {"path": str(p), "binary": True, "size": st.st_size, "mtime": st.st_mtime}
    return {"path": str(p), "text": raw.decode("utf-8", "replace"), "cut": st.st_size > limit, "mtime": st.st_mtime}


def stat(path):
    """When a path last changed (the preview reloads when the agent edits the file) and whether it is a folder
    (a path clicked in an answer opens the file or the folder); mtime None: there is nothing there."""
    with suppress(OSError, ValueError):
        p = Path(str(path or ""))
        return {"mtime": p.stat().st_mtime, "dir": p.is_dir()}
    return {"mtime": None, "dir": False}


def find_files(root, query, limit=40):
    """Files under the chat's folder whose path contains the query (the "@" menu)."""
    base, q, out = Path(folder(root)), str(query or "").lower().replace("\\", "/"), []
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name, is_dir in [(d, True) for d in dirs] + [(f, False) for f in files]:
            rel = os.path.relpath(os.path.join(dirpath, name), base).replace("\\", "/")
            if not q or q in rel.lower():
                out.append({"rel": rel + ("/" if is_dir else ""), "path": os.path.join(dirpath, name), "dir": is_dir})
                if len(out) >= limit:
                    return out
    return out


def pick_file(start):
    """The Windows file dialog: files to mention with @ in the message (macOS / Linux: the desktop's own)."""
    if os.name != "nt":
        return plat.pick_files(folder(start))
    script = ("Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.Form; "
              "$f.TopMost = $true; $d = New-Object System.Windows.Forms.OpenFileDialog; $d.Multiselect = $true; "
              f"$d.InitialDirectory = '{folder(start).replace(chr(39), chr(39) * 2)}'; "
              "if ($d.ShowDialog($f) -eq 'OK') { [Console]::Out.Write(($d.FileNames -join \"`n\")) }")
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], capture_output=True,
                       text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return [x for x in r.stdout.splitlines() if x.strip()]


class Server(ThreadingHTTPServer):
    """The page asks for several things at once (settings, servers, sessions, a watched turn): the default
    backlog of 5 connections refused some of them on Linux under load."""
    daemon_threads = True
    request_queue_size = 64


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"     # a turn streams until the run ends, then the connection closes
    server_version = "maxedcode"

    def log_message(self, *args):
        pass

    # ── plumbing ──
    def authorized(self):
        # Read by hand: a cookie is shared by every port of 127.0.0.1, and SimpleCookie drops all of them for one it
        # cannot parse (a dev site's prefs={"a":1} locked the window out).
        for part in "; ".join(self.headers.get_all("Cookie") or []).split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE and is_token(value.strip('"')):
                return True
        return False

    def foreign(self):
        """A request sent by another page: SameSite=Strict lets every port of 127.0.0.1 through, so a page of any local dev
        server could start an Auto turn with this window's cookie. The page itself is same-origin, the launcher sends neither
        header."""
        site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        origin = self.headers.get("Origin")
        if site in ("same-site", "cross-site") and (self.command == "POST" or urlparse(self.path).path.startswith("/api/")):
            return True
        return bool(origin) and urlparse(origin).netloc.lower() != (self.headers.get("Host") or "").lower()

    def guarded(self, route):
        """A request that fails gets a JSON error instead of a dropped connection (the page waited for an
        answer); a page that went away is no error."""
        self.replied = False            # one handler serves every request of a kept-alive connection
        self.consumed = False
        try:
            if self.foreign():
                return self.send(403, {"error": "request from another page"})
            route()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as error:
            import traceback
            traceback.print_exc()
            if not getattr(self, "replied", False):
                with suppress(Exception):
                    self.send(500, {"error": f"{type(error).__name__}: {error}"})
        finally:
            self.drain()

    def drain(self):
        """Reads what is left of a request body an answer did not need (401, 413, a body too big): closing a
        socket with unread bytes makes Linux / macOS reset the connection, and the page got no answer at all."""
        if self.command != "POST" or self.consumed:
            return
        with suppress(Exception):
            n = int(self.headers.get("Content-Length") or 0)
            if 0 < n <= UPLOAD_LIMIT:
                self.connection.settimeout(5)
                while n > 0:
                    got = self.rfile.read(min(n, 1 << 20))
                    if not got:
                        break
                    n -= len(got)

    def send_response(self, code, message=None):
        self.replied = True
        super().send_response(code, message)

    def send(self, status, body=b"", ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in {"Cache-Control": "no-store", **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:                          # -1 read until the client closed: the request hung
            return {}
        if n > UPLOAD_LIMIT:                # read(n) takes n bytes of memory before a byte comes
            raise ValueError("body too big")
        raw = self.rfile.read(n)
        self.consumed = True
        data = json.loads(raw.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else {}

    # ── routes ──
    def do_GET(self):
        self.guarded(self.get)

    def do_POST(self):
        self.guarded(self.post)

    def get(self):
        url = urlparse(self.path)
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        if url.path == "/" and query.get("t") and is_token(query["t"]):
            return self.send(302, "", extra={"Location": "/",
                                             "Set-Cookie": f"{COOKIE}={TOKEN}; Path=/; HttpOnly; SameSite=Strict"})
        if not self.authorized():
            return self.send(401, "maxedcode app: open the link the launcher printed.", "text/plain; charset=utf-8")
        LAST_SEEN[0] = time.monotonic()
        if url.path in ("/", "/index.html"):
            QUIT_WHEN_IDLE.clear()           # a window opened on this server again
            QUIT_NOW.clear()
        if url.path == "/api/ping":
            return self.send(200, {"running": sorted(RUNS), "boot": BOOT})
        if url.path == "/api/pty-list":
            with RUNS_LOCK:
                return self.send(200, [{"id": k, "cwd": v["cwd"]} for k, v in PTYS.items()])
        if url.path == "/api/pty-read":
            return self.pty_read(query.get("id"), int(query.get("from") or 0))
        if url.path == "/api/watch":
            return self.watch(query.get("session"), query.get("from") or 0)
        if url.path == "/api/sessions":
            return self.send(200, sessions())
        if url.path == "/api/session":
            if not valid_session(query.get("id")):
                return self.send(400, {"error": "bad id"})
            with RUNS_LOCK:
                run = RUNS.get(query["id"])
            if run:          # the page comes back to a running turn: the chat before it, then /api/watch
                return self.send(200, {**run.before, "running": True, "prompt": util.visible_user_text(run.prompt) or run.prompt, "started": run.started,
                                       "steer": steer_files(query["id"])})
            try:
                return self.send(200, {**transcript(query["id"], query.get("cwd")), "times": load_times(query["id"]),
                                       "steer": steer_files(query["id"])})     # never read: back into the input
            except (OSError, ValueError) as error:
                return self.send(404, {"error": str(error)})
        if url.path == "/api/settings":
            return self.send(200, settings())
        if url.path == "/api/app-config":    # the window's own settings (app_config.py)
            return self.send(200, app_config.read())
        if url.path == "/api/texts":         # the interface texts in one language (maxedcode/texts.csv)
            lang = query.get("lang") or "en"
            return self.send(200, {"lang": lang, "texts": texts.for_language(lang),
                                   "languages": [{"code": x, "name": texts.text("languageName", x)} for x in texts.languages()]})
        if url.path == "/api/efforts":        # the effort slider's levels: built-ins + the server's own ones
            return self.send(200, {"efforts": effort_list()})
        if url.path == "/api/cloud":         # Settings -> Cloud: the same accounts and keys as /cloud in the CLI
            return self.send(200, module("maxedcode.models.cloud", "get"))
        if url.path == "/api/update":        # auto-update: this version, a downloaded newer one, a fresh update
            from .. import update
            if time.time() - update.status()["checked"] > 600:     # a page opened on a server that runs for long
                update.check_async()
            return self.send(200, {**update.status(), "notice": update.take_notice(), "boot": BOOT})
        if url.path == "/api/servers":       # model servers running / installed on this PC (first-start picker)
            if query.get("lan"):             # ... or on the other PCs of the own network (5-15 s)
                return self.send(200, module("maxedcode.models.servers", "lan", timeout=90))
            return self.send(200, module("maxedcode.models.servers", "scan"))
        if url.path == "/api/launch":        # Settings -> Start models: servers, their models; ?job=1 only the job
            if query.get("job"):
                return self.send(200, {"job": launch_job()})
            if query.get("find"):            # "Find programs": the disks are looked through (up to 30 s)
                return self.send(200, {**module("maxedcode.models.launch", "find", timeout=90), "job": launch_job()})
            return self.send(200, {**module("maxedcode.models.launch", "get", timeout=90), "job": launch_job()})
        if url.path == "/api/model-state":   # every 5 s: does the agent's model server on this PC take a connection
            return self.send(200, model_state())
        if url.path == "/api/model-down":    # before a message is sent: off here? then what starts it again
            return self.send(200, module("maxedcode.models.launch", "down", timeout=90))
        if url.path == "/api/cli":
            return self.send(200, cli(query.get("cwd")))
        if url.path == "/api/browser":
            return self.send(200, module("maxedcode.chrome", "status"))
        if url.path == "/api/voice":         # Settings -> Voice and the microphone buttons (maxedcode/voice)
            return self.send(200, voice.status())
        if url.path == "/api/voice-events":  # what it heard: held open until something happens
            try:
                start, wait = int(query.get("from") or -1), float(query.get("wait") or 20)
            except ValueError:
                return self.send(400, {"error": "bad request"})
            return self.send(200, voice.events(start, max(0.0, min(wait, 25.0))))
        if url.path == "/api/info":
            shared = shared_folder()
            with suppress(OSError):
                shared.mkdir(parents=True, exist_ok=True)
            gone = [str(OLD_SHARED)] if not OLD_SHARED.is_dir() else []     # the page forgets the old shared folder
            return self.send(200, {"home": str(Path.home()), "agent": str(AGENT), "workspace": str(shared), "gone": gone})
        if url.path == "/api/apps":
            return self.send(200, sorted(open_apps()))
        if url.path == "/api/ls":
            return self.send(200, list_dir(query.get("path"), query.get("root"), query.get("hidden") == "1"))
        if url.path == "/api/peers":         # Settings -> Tools: the other coding agents open on this computer
            return self.send(200, module("maxedcode.tools.peers", "page", timeout=60))
        if url.path == "/api/places":
            return self.send(200, places())
        if url.path == "/api/raw":
            with suppress(OSError):
                img = raw_image(query.get("path"))
                if img:
                    return self.send(200, img[0], img[1], raw_headers(query.get("path")))
            return self.send(404, {"error": "not an image"})
        if url.path == "/api/file":
            try:
                return self.send(200, read_text(query.get("path")))
            except OSError as error:
                return self.send(404, {"error": str(error)})
        if url.path == "/api/find":
            return self.send(200, find_files(query.get("root"), query.get("q")))
        if url.path == "/api/mtime":
            return self.send(200, stat(query.get("path")))
        if url.path == "/api/search":
            return self.send(200, search(query.get("q")))
        return self.static(url.path)

    def post(self):
        url = urlparse(self.path)
        path = url.path
        if path == "/api/quit":
            # the launcher (it has the token, not the cookie): its window closed
            if not is_token((parse_qs(url.query).get("t") or [""])[-1]):
                return self.send(401, {"error": "unauthorized"})
            query = parse_qs(url.query)
            if query.get("check"):               # the window asks before closing: turns, and a model left in memory
                return self.send(200, {"running": len(RUNS), "model": model_left()})
            if query.get("stop"):                # "stop it and close": every running turn ends now
                with RUNS_LOCK:
                    runs = list(RUNS.values())
                for run in runs:
                    run.stop()
            if query.get("model"):               # "turn it off and close"
                turn_model_off()
            QUIT_WHEN_IDLE.set()
            if query.get("browser"):
                QUIT_STICKY.set()
            if query.get("now"):                 # a real window closed: no grace for a page coming back
                QUIT_NOW.set()
            self.send(200, {"running": len(RUNS)})
            if QUIT_NOW.is_set() and not RUNS and not starting():   # nothing runs: gone at once, the next start is a new server
                threading.Thread(target=self.server.shutdown, daemon=True).start()   # (and installs an update)
            return None
        if not self.authorized():
            return self.send(401, {"error": "unauthorized"})
        LAST_SEEN[0] = time.monotonic()
        if path == "/api/upload":
            return self.upload()
        try:
            data = self.body()
        except ValueError:
            return self.send(400, {"error": "bad json"})
        if path == "/api/turn":
            return self.turn(data)
        if path == "/api/mode":
            # a mode switch the page made while a turn runs: the turn reads it at its next step (headless)
            sid, mode = data.get("session"), data.get("mode")
            if not valid_session(sid) or mode not in MODES:
                return self.send(400, {"error": "bad mode"})
            try:
                cdir = control_dir(sid)
                cdir.mkdir(parents=True, exist_ok=True)
                (cdir / "mode.json").write_text(json.dumps({"mode": mode}), encoding="utf-8")
            except OSError:
                return self.send(500, {"error": "cannot set the mode"})
            return self.send(200, {"ok": True})
        if path == "/api/steer":
            return self.steer(data)
        if path == "/api/stop":
            with RUNS_LOCK:
                run = RUNS.get(data.get("session"))
            if run:
                run.stop()
            return self.send(200, {"stopped": bool(run)})
        if path == "/api/btw":
            return self.btw(data)
        if path == "/api/delete":
            sid = data.get("session")
            if data.get("stop") and valid_session(sid):              # "stop and delete": the turn ends first, it would save the chat again
                with RUNS_LOCK:
                    run = RUNS.get(sid)
                if run:
                    run.stop()
                    with run.cond:
                        run.cond.wait_for(lambda: run.done, timeout=20)
            if not valid_session(sid) or sid in RUNS:
                return self.send(400, {"error": "bad or running session"})
            if ghosts.get(sid):
                close_ghost(sid)
                return self.send(200, {"deleted": sid})
            util.delete_session(util.session_path(sid, data.get("cwd") or None))
            with suppress(OSError):
                times_file(sid).unlink()
            clear_control(sid)
            return self.send(200, {"deleted": sid})
        if path == "/api/ghost":             # a temporary chat: nothing of it is kept (ghosts.py)
            return self.send(200, {"id": ghosts.new().id})
        if path == "/api/settings":
            return self.send(200, settings(data))
        if path == "/api/app-config":        # {"key": "theme", "value": "dark"}; a null value removes the key
            try:
                app_config.save(data.get("key"), data.get("value"))
            except (OSError, ValueError) as error:
                return self.send(400, {"error": str(error)})
            return self.send(200, {"ok": True})
        if path == "/api/cloud":            # {"do": add|remove|default|refresh|note|options|test, ...}; a key only on stdin
            return self.send(200, module("maxedcode.models.cloud", "set", body=data, timeout=120))
        if path == "/api/update":           # {"check": true}: look for a newer version now and download it
            from .. import update
            if data.get("install"):         # install it now; {"force": true}: download the latest one again first
                return self.send(200, self.update_now(bool(data.get("force"))))
            if data.get("check"):
                update.check(manual=True)
            return self.send(200, update.status())
        if path == "/api/servers":          # start an installed server: {"start": kind} -> {"base": url | null}
            # servers.start waits up to 180 s for a model to load
            return self.send(200, module("maxedcode.models.servers", "start", str(data.get("start") or ""), timeout=200))
        if path == "/api/launch":           # start / stop / cancel a model server: {"do", "kind", "way", "model", "ctx"}
            if data.get("do") in ("way-save", "way-remove", "path", "gguf-dir", "inspect", "engine-save", "engine-remove", "mtp",
                                  "think", "remember", "before"):       # own ways and engines, files, folders, switches, what
                # a start would close ("before"): the catalog after
                if data["do"] == "think":
                    EFFORTS_CACHE["at"] = 0.0         # the levels to offer changed
                return self.send(200, {**module("maxedcode.models.launch", "set", body=data, timeout=90), "job": launch_job()})
            return self.send(200, {"job": launch_begin(data)})
        if path == "/api/cli":
            return self.send(200, cli(data.get("cwd"), data))
        if path == "/api/expand":
            where = folder(data.get("cwd"))
            return self.send(200, module("maxedcode.webapp.appcli", "expand", where, body=data, cwd=where))
        if path == "/api/archive":
            if not valid_session(data.get("session")) or ghosts.get(data.get("session")):
                return self.send(400, {"error": "bad id"})
            return self.send(200, archive(data["session"], bool(data.get("on", True))))
        if path in ("/api/rename", "/api/fork"):
            sid = data.get("session")
            if path == "/api/rename" and valid_session(sid):
                title = " ".join(str(data.get("title") or "").split())[:120]
                with RUNS_LOCK:
                    run = RUNS.get(sid)
                    if run and not run.closing and title:      # the turn rewrites the file at every step: applied after it
                        run.new_title = title
                        return self.send(200, {"id": sid, "title": title, "later": True})
            if not valid_session(sid) or sid in RUNS and path == "/api/fork":
                return self.send(400, {"error": "bad or running session"})
            try:
                if path == "/api/rename":
                    return self.send(200, rename(sid, data.get("cwd"), str(data.get("title") or "")))
                return self.send(200, fork(sid, data.get("cwd"), int(data.get("turns") or 0), bool(data.get("files"))))
            except (OSError, ValueError) as error:
                return self.send(400, {"error": str(error)})
        if path == "/api/fs":
            try:
                return self.send(200, fs_action(data))
            except (OSError, ValueError) as error:
                return self.send(400, {"error": str(error)})
        if path == "/api/new-project":
            try:
                return self.send(200, {"path": new_project(data.get("name"))})
            except (OSError, ValueError) as error:
                return self.send(400, {"error": str(error)})
        if path == "/api/workspace":
            try:
                return self.send(200, {"workspace": set_shared_folder(data.get("path"))})
            except (OSError, ValueError) as error:
                return self.send(400, {"error": str(error)})
        if path == "/api/lang":
            lang = str(data.get("lang") or "")
            if lang not in LANGS:
                return self.send(400, {"error": "bad language"})
            with suppress(OSError):
                if not LANG_FILE.exists() or LANG_FILE.read_text(encoding="utf-8").strip() != lang:
                    LANG_FILE.parent.mkdir(parents=True, exist_ok=True)
                    LANG_FILE.write_text(lang, encoding="utf-8")
            return self.send(200, {"lang": lang})
        if path == "/api/voice":
            return self.send(*voice.do(data))
        if path == "/api/browser":
            do = str(data.get("do") or "")
            if do not in ("on", "off", "guide", "reveal"):
                return self.send(400, {"error": "bad request"})
            return self.send(200, module("maxedcode.chrome", do))
        if path == "/api/pick-folder":
            return self.send(200, {"path": pick_folder(data.get("start"), str(data.get("title") or "")[:120])})
        if path == "/api/open":
            return self.send(200, {"opened": open_in(ensure_dir(data.get("path")), data.get("app"))})
        if path == "/api/pick-file":
            return self.send(200, {"paths": pick_file(data.get("start"))})
        if path == "/api/approve":
            # the window's answer to a running turn's approval request (headless waits for this file)
            rid, decision = str(data.get("id") or ""), data.get("decision")
            if not re.fullmatch(r"a\d{1,30}", rid) or decision not in ("allow", "deny", "always"):
                return self.send(400, {"error": "bad approval"})
            APPROVALS.mkdir(parents=True, exist_ok=True)
            (APPROVALS / (rid + ".json")).write_text(json.dumps({"decision": decision}), encoding="utf-8")
            return self.send(200, {"ok": True})
        if path == "/api/trust":            # the button on the "trust" notice: this folder's own settings count from the next turn
            p = Path(str(data.get("cwd") or ""))
            if not p.is_absolute() or not p.is_dir():
                return self.send(400, {"error": "no such folder"})
            if trust.wants(p):               # nothing to trust in a folder that asks for nothing
                trust.add(p)
            return self.send(200, {"trusted": trust.trusted(p)})
        if path == "/api/pty-open":
            return self.send(200, pty_open(data))
        if path in ("/api/pty-write", "/api/pty-resize", "/api/pty-close"):
            with RUNS_LOCK:
                term = PTYS.get(data.get("id"))
            if not term:
                return self.send(404, {"error": "no such terminal"})
            if path == "/api/pty-write":
                term["pty"].write(str(data.get("data") or ""))
            elif path == "/api/pty-resize":
                term["pty"].resize(*terminal_size(data, 80, 24))
            else:
                with RUNS_LOCK:
                    PTYS.pop(data.get("id"), None)
                term["pty"].close()
            return self.send(200, {"ok": True})
        return self.send(404, {"error": "not found"})

    def static(self, path):
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        page = PAGE.resolve()           # its real path: a short name (C:\Users\STEVEK~1) would never match
        f = (page / name).resolve()
        if page not in f.parents or not f.is_file():
            if name == "index.html":
                return self.send(404, NOT_BUILT, "text/plain")
            return self.send(404, "not found", "text/plain")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        return self.send(200, f.read_bytes(), ctype)

    def turn(self, data):
        """Start one turn and stream its JSON lines to the page (NDJSON). The turn goes on if the page leaves."""
        prompt = str(data.get("prompt") or "").strip()
        if not prompt:
            return self.send(400, {"error": "empty prompt"})
        sid = data.get("session") or data.get("ghost") or None
        if sid is not None and not valid_session(sid):
            return self.send(400, {"error": "bad id"})
        if ghosts.lost(sid):
            return self.send(410, {"error": "this temporary chat is gone"})
        sid = sid or new_session_id()
        cwd = work_dir(data.get("cwd"), sid)
        home = str(Path.home()).lower()
        if data.get("cwd") and cwd.lower() == home and str(Path(str(data["cwd"])).expanduser()).rstrip("\\/").lower() != home:
            # a project folder that was deleted or renamed: not the home folder instead (Auto can write there)
            return self.send(409, {"error": f"the folder is gone: {data.get('cwd')}"})
        mode = data.get("mode") if data.get("mode") in MODES else "plan"
        effort = data.get("effort") if data.get("effort") in EFFORTS else None
        before = {"items": [], "mode": None}
        if sid is not None:
            with suppress(OSError, ValueError):
                before = transcript(sid, cwd)
        with RUNS_LOCK:
            if sid in RUNS:
                return self.send(409, {"error": "this chat is already running a turn"})
            if RESTART.is_set():
                return self.send(409, {"error": "maxedcode is installing an update"})
            before.update(id=sid, cwd=cwd)
            clear_control(sid)          # the page sends what was left there itself; a stale mode switch is over
            run = RUNS[sid] = Run(sid, cwd, prompt, run_agent(sid, cwd, prompt, mode, effort), before)
        self.stream(run, 0)

    def watch(self, sid, start):
        """The page comes back to a running turn: its lines from `start` on, then the new ones."""
        with RUNS_LOCK:
            run = RUNS.get(sid)
        if not run:
            return self.send(404, {"error": "not running"})
        try:
            start = int(start)
        except ValueError:
            start = 0
        self.stream(run, start)

    def start_lines(self):
        """The head of an answer that is JSON lines, sent as they come."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def stream(self, run, start):
        try:
            self.start_lines()
            for line in run.follow(start):
                self.wfile.write(line)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass                          # the page left; the turn goes on and the page may come back

    def update_now(self, force):
        """Settings -> General, "update now": the latest version is made ready, then this server ends, installs it
        and starts again on the same port (main); the page waits for another BOOT and loads again."""
        from .. import update
        busy = {"error": "busy", "turns": len(RUNS)}
        if RUNS:
            return busy
        if any(ghost.chat for ghost in ghosts.CHATS.values()):       # they live in this process
            return {"error": "ghosts"}
        ready = "" if force else update.status()["ready"]
        if not ready:
            ready, error = update.fetch()
            if not ready:
                return {"error": error}
        others = update.others()
        if others:              # their files are in use: it installs once they are closed, or at the next start
            return {"error": "others", "count": len(others), "ready": ready}
        with RUNS_LOCK:         # a turn started while it downloaded
            if RUNS:
                return busy
            RESTART.set()
        threading.Timer(0.3, self.server.shutdown).start()        # after this answer
        return {"restarting": ready, "boot": BOOT}

    def upload(self):
        """A file dropped or pasted into the input: saved under ~/.maxedcode-app/attachments/<sha256>/<name>,
        as the old window did, so the message can point the model at a read-only copy."""
        from urllib.parse import unquote
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 <= n <= UPLOAD_LIMIT:      # an empty file is a file too
            return self.send(413, {"error": f"files up to {UPLOAD_LIMIT // 1_000_000} MB"})
        raw = self.rfile.read(n)
        self.consumed = True
        name = Path(unquote(self.headers.get("X-File-Name") or "file")).name or "file"
        # a name the disk cannot take ("a:b" is an alternate stream, NUL a device, "\0" an error): a safe copy name
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "file"
        if re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?", name):
            name = "_" + name
        sha = hashlib.sha256(raw).hexdigest()
        ghost = self.headers.get("X-Ghost")
        if ghost:                           # into the temporary chat's own folder, or nowhere
            chat = ghosts.get(ghost)
            return self.send(200, {"path": str(chat.attach(name, raw)), "name": name, "size": n, "sha": sha}) if chat \
                else self.send(410, {"error": "this temporary chat is gone"})
        target = ATTACHMENTS / sha[:2] / sha / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(raw)
        return self.send(200, {"path": str(target), "name": name, "size": n, "sha": sha})

    def pty_read(self, tid, offset):
        """A terminal's output from `offset` on, streamed as it comes (NDJSON {"at", "data"}; {"exit"} at the end)."""
        with RUNS_LOCK:
            term = PTYS.get(tid)
        if not term:
            return self.send(404, {"error": "no such terminal"})
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            while True:
                offset, text, code = term["pty"].since(offset)
                if text:
                    self.line({"at": offset, "data": text})
                if code is not None:
                    return self.line({"exit": code})
                if tid not in PTYS:
                    return
                if not text:
                    self.line({"ping": 1})      # a dead connection shows up here and ends the loop
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def line(self, obj):
        self.wfile.write(json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n")
        self.wfile.flush()

    def steer(self, data):
        """A message for the chat's running turn, read by the model after its current step (the TUI's steer).
        {"session", "text", "shown"} -> {"queued", "id"}, or {"idle": true} when no turn is there to read it;
        {"session", "take": id} takes an unread one back -> {"taken"}; {"session", "clear": true}: the page has
        put the unread ones of a finished turn into its input."""
        sid = data.get("session")
        if not valid_session(sid):
            return self.send(400, {"error": "bad id"})
        if data.get("take"):
            taken = False
            if re.fullmatch(r"steer-[\w-]+", str(data["take"])):
                with suppress(OSError):        # gone, or being read right now: the model has it
                    (control_dir(sid) / f"{data['take']}.json").unlink()
                    taken = True
            return self.send(200, {"taken": taken})
        text = str(data.get("text") or "").strip()
        if not text and not data.get("clear"):
            return self.send(400, {"error": "empty message"})
        with RUNS_LOCK:         # as in btw(): the pump sets closing before it looks for unread ones
            run = RUNS.get(sid)
            if data.get("clear"):
                if run is None:
                    clear_control(sid)
                return self.send(200, {"ok": True})
            if run is None or run.closing:
                return self.send(200, {"idle": True})
            rid = f"steer-{time.time_ns():020d}-{secrets.token_hex(3)}"      # sorted by name = in the order sent
            try:
                cdir = control_dir(sid)
                cdir.mkdir(parents=True, exist_ok=True)
                tmp = cdir / (rid + ".tmp")          # whole or not there: headless may look at any moment
                tmp.write_text(json.dumps({"id": rid, "text": text, "shown": str(data.get("shown") or text)}),
                               encoding="utf-8")
                os.replace(tmp, cdir / (rid + ".json"))
            except OSError as error:
                return self.send(500, {"error": f"cannot pass the message to the turn: {error}"})
        return self.send(200, {"queued": True, "id": rid})

    def btw(self, data):
        """A side question after the chat's history; maxedcode answers and saves nothing. While the chat's turn
        runs the question goes to the turn itself, as /btw in the terminal: answered between its steps, in the
        turn's own stream. Else the answer comes here: {"text"}, or with "stream" its lines as they are written.
        "id" ("btw-..."): the page's own name for the question, so it knows its lines before this answer came."""
        question = str(data.get("question") or "").strip()
        if not question:
            return self.send(400, {"error": "a question is needed"})
        sid = data.get("session") or data.get("ghost")
        if ghosts.lost(sid):
            return self.send(410, {"error": "this temporary chat is gone"})
        if not valid_session(sid):
            sid = new_session_id()   # the chat has not started yet: asked after an empty history, as /btw in the CLI
        # the "btw-" name: headless and the pump scan for btw-*.json
        rid = str(data.get("id") or "")
        if not re.fullmatch(r"btw-[\w-]{1,60}", rid):
            rid = "btw-" + secrets.token_hex(6)
        with RUNS_LOCK:
            run = RUNS.get(sid)
            if run is not None and not run.closing:
                # the turn takes it from here: headless answers it between its steps, the pump answers what
                # the turn ends before it is read. The lock covers the write: the pump sets closing before it
                # scans, so a question is never left between the two.
                try:
                    cdir = control_dir(sid)
                    cdir.mkdir(parents=True, exist_ok=True)
                    (cdir / (rid + ".json")).write_text(json.dumps({"id": rid, "question": question}),
                                                        encoding="utf-8")
                except OSError:
                    return self.send(500, {"error": "cannot queue the question"})
                return self.send(200, {"queued": True, "id": rid})
        effort = data.get("effort") if data.get("effort") in EFFORTS else None
        # the chat's own folder (made again if a turn left it empty): the prefix-cache key and memory go by folder
        cwd = work_dir(data.get("cwd"), sid)
        if data.get("stream"):
            return self.stream_btw(rid, sid, cwd, question, effort)
        text, error, code = btw_answer(sid, cwd, question, effort)
        return self.send(code, {"text": text} if text is not None else {"error": error})

    def stream_btw(self, rid, sid, cwd, question, effort):
        """A side question's lines, as a turn's stream has them; the page leaves = nobody reads it, it ends."""
        def say(line):
            self.wfile.write(json.dumps({**line, "id": rid}, ensure_ascii=False).encode("utf-8") + b"\n")
            self.wfile.flush()
        try:
            self.start_lines()
            text, error, _code = btw_answer(sid, cwd, question, effort, said=say)
            say(btw_line(rid, question, text, error))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def close_ghost(sid):
    """A temporary chat is closed: the panel's terminals in its folder end, they would hold it."""
    folder = ghosts.get(sid).folder
    with RUNS_LOCK:
        mine = [k for k, v in PTYS.items() if Path(v["cwd"]).is_relative_to(folder)]
        terms = [PTYS.pop(k)["pty"] for k in mine]
    for term in terms:
        term.close()
    ghosts.close(sid)


def terminal_size(data, cols=100, rows=30):
    """The terminal size the page asks for, kept within sane bounds: in a console a few characters wide PowerShell's
    line editor crashes (stack overflow), and Windows keeps a console's size in 16 bits. -> (cols, rows)"""
    def bounded(value, default, lowest, highest):
        try:
            return min(max(int(value), lowest), highest)
        except (TypeError, ValueError):
            return default
    return bounded(data.get("cols"), cols, 20, 1000), bounded(data.get("rows"), rows, 5, 500)


def pty_open(data):
    """A new terminal in the chat's folder: the user's shell on a pseudo console."""
    cwd = folder(ensure_dir(data.get("cwd")))
    tid = "t" + secrets.token_hex(4)
    term = Pty(cwd, *terminal_size(data))
    with RUNS_LOCK:
        PTYS[tid] = {"pty": term, "cwd": cwd}
    return {"id": tid, "cwd": cwd}


def quit_when_idle(httpd):
    """The window closed: the server stays while a turn runs (reopening the window shows it, as the old
    window's host kept running), then exits once no page has come back for IDLE_GRACE seconds."""
    while True:
        time.sleep(2)
        if starting():
            continue
        if QUIT_NOW.is_set() and not RUNS:
            httpd.shutdown()
            return
        if (QUIT_WHEN_IDLE.is_set() or QUIT_STICKY.is_set()) and not RUNS and \
                time.monotonic() - LAST_SEEN[0] > IDLE_GRACE:
            httpd.shutdown()
            return


def main(argv):
    if "--serve" not in argv:
        # `maxed app`: the window, which starts this server with --serve (webapp/window.py)
        from . import window
        if not window.old_window_asks(argv):
            sys.exit(window.launch(argv))
    port = 3077
    if "--port" in argv:
        port = int(argv[argv.index("--port") + 1])
    httpd = Server(("127.0.0.1", port), Handler)
    if os.name == "nt":                  # the old layouts were Windows-only (Documents\maxedcode ...)
        with suppress(Exception):
            move_old_workspace()
        with suppress(Exception):
            move_shared_chats()
    print(f"maxedcode app: http://127.0.0.1:{port}/?t={TOKEN}", flush=True)
    threading.Thread(target=ghosts.sweep, daemon=True).start()
    with suppress(Exception):            # the look for a newer version, after the URL (the window waits for it)
        from .. import update
        update.check_async()
    try:
        threading.Thread(target=quit_when_idle, args=(httpd,), daemon=True).start()
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        with RUNS_LOCK:
            for run in list(RUNS.values()):
                kill_tree(run.proc)
            for term in list(PTYS.values()):
                term["pty"].close()
        ghosts.end()
    if RESTART.is_set():
        restart(httpd, argv)


def restart(httpd, argv):
    """Installs what update.fetch() made ready and serves again from a new process, with the same port and token:
    the window stays open. This process waits for it, so whoever started the server still holds its end."""
    from .. import update
    httpd.server_close()
    update.unregister()
    try:
        update.apply(manual=True)
    except Exception as e:                   # whatever happened, the window gets its server back
        print(f"  maxedcode: update skipped ({type(e).__name__}: {e})", file=sys.stderr)
    env = {**os.environ, "MAXEDCODE_UPDATED": "1", "MAXEDCODE_APP_TOKEN": TOKEN}
    sys.exit(subprocess.run([sys.executable, str(AGENT), *argv[1:]], env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode)


if __name__ == "__main__":
    main(sys.argv)

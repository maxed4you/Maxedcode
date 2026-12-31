"""A second voice for the time a turn runs. The working copy may think or run tools for minutes; meanwhile this one
answers in about half a second: a short prompt, no thinking, no tools, in a slot of the model server that nobody uses.
It decides itself whether the words are for it ("how is it going?") or for the job ("and make it blue"), and those are
passed on. Without a free slot a ready phrase comes at once, and the turn itself is asked the same thing between two of
its steps, as a /btw (aside): its cached prompt stays, and small talk never enters the job's history.

Measured on Gemma 4 12B in LM Studio with 2 slots (2026-12-23): the first words come 0.15-0.7 s after the question
while the other request thinks, and the working copy keeps its cached prompt (next step 1.16 s, without a talk 1.07 s).
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from contextlib import suppress

from ..models import servers, slots
from . import HOME
from .brain import AGENT_DIR, WATCHED

FIRST_WORD = 6                           # seconds to the first word: a server that queues it had no free slot after all
RULES = (
    "You are the voice of an assistant on the user's computer. Another copy of you is doing the user's job right now; "
    "you talk with the user meanwhile. You have no tools and do not do the job yourself. Begin every reply with one of "
    "two words in capitals:\n"
    "TALK - the user asks how it is going or what you are doing, asks something you can answer at once from the status "
    "below or from common knowledge, or just chats.\n"
    "PASS - the user adds to the job, corrects or changes it, or wants anything that needs work, files, the internet or "
    "the computer. The words are handed to the working copy.\n"
    "After that word say one or two short plain sentences in the language the user speaks; they are read aloud. After "
    "PASS only confirm that you take it into account. To the user you and the working copy are one: say \"I\" about the job, "
    "never mention a copy or passing words on. Say about the job only what the status tells; never guess when it will be "
    "ready.")


ASIDE = ('<voice-aside id="{id}">The user said this aloud while you work; your reply is read aloud and is not kept. Begin it '
         "with one of two words in capitals. TALK - a question about how it is going or one you can answer at once, or small "
         "talk: then the answer. PASS - it adds to the job, corrects it, or needs tools: then only a short confirmation, you "
         "get the words as a message right after. One or two short plain sentences in the language the user speaks. "
         "The user said: {text}</voice-aside>")


class Talker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.at, self.made_of, self.to = 0.0, None, None      # the server as it was asked last
        self.lock, self.loading = threading.Lock(), False

    # ── where to ask ──
    def refresh(self):
        """Which server and model the agent uses, in the background: read again when a settings file changed."""
        times = [f.stat().st_mtime_ns if f.exists() else 0 for f in WATCHED]
        with self.lock:
            if self.loading or times == self.made_of and time.monotonic() - self.at < 300:
                return
            self.loading = True
        threading.Thread(target=self._load, args=(times,), daemon=True).start()

    def _load(self, times):
        to = None
        with suppress(OSError, ValueError, subprocess.SubprocessError, IndexError):
            HOME.mkdir(parents=True, exist_ok=True)
            env = {**os.environ, "PYTHONPATH": str(AGENT_DIR), "PYTHONUTF8": "1"}
            out = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "maxedcode.models.slots", "--key"],
                                 capture_output=True, cwd=HOME, env=env, timeout=30, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            to = json.loads(out.decode("utf-8").strip().splitlines()[-1])
        with self.lock:
            self.to, self.at, self.made_of, self.loading = to, time.monotonic(), times, False

    def seen(self):
        """The slots right now, not as they were at the start: {"total", "busy"}, None when no server is known."""
        to = self.to
        return slots.told(slots.look(to["base"], to["key"], to["kind"], to["model"]), self.cfg["slots"]) if to else None

    def room(self, ours=1):
        """Is there a slot for one more request, besides the ours running turns?"""
        with suppress(Exception):
            seen = self.seen()
            return bool(seen) and slots.free(seen, ours) > 0
        return False

    def report(self, ours):
        """For Settings -> Voice."""
        self.refresh()
        until = time.monotonic() + 6
        while self.loading and time.monotonic() < until:
            time.sleep(0.1)
        seen = None
        with suppress(Exception):
            seen = self.seen()
        up = bool(seen) and (self.to["cloud"] or not servers.port_down(self.to["base"]))
        return {"up": up, "known": bool(up and seen["known"]), "model": (self.to or {}).get("model", ""), "kind": (self.to or {}).get("kind", ""),
                "total": seen["total"] if up else 0, "busy": max(seen["busy"] or 0, ours) if up else 0,
                "free": slots.free(seen, ours) if up else 0}

    # ── asking ──
    def ask(self, text, status, before=()):
        """The reply's pieces as they are written. status: what the working copy does; before: [(user, reply)]."""
        said = "".join(f"User: {q}\nYou: {a}\n" for q, a in list(before)[-4:])
        return self._stream([{"role": "system", "content": RULES},
                             {"role": "user", "content": f"<status>\n{status}\n</status>\n" + (f"Said before:\n{said}" if said else "")
                              + f"The user says now: {text}"}], 160, 0.5)

    def reply(self, messages, most):
        """A whole short answer, without thinking and always the same one (early.py)."""
        return "".join(self._stream(messages, most, 0.0))

    def _stream(self, messages, most, temperature):
        to = self.to
        body = {"model": to["model"], "stream": True, "temperature": temperature, **to["off"], "messages": messages}
        if not to["cloud"]:
            body["max_tokens"] = most
        req = urllib.request.Request(to["base"].rstrip("/") + "/chat/completions", data=json.dumps(body).encode("utf-8"), headers={
            "Content-Type": "application/json", **servers.UA, **({"Authorization": f"Bearer {to['key']}"} if to["key"] not in ("", "local") else {})})
        send = servers.NOPROXY.open if servers.is_local(servers.host_of(to["base"])) else urllib.request.urlopen
        with send(req, timeout=FIRST_WORD) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                for c in (json.loads(line[5:]).get("choices") or [])[:1]:
                    piece = (c.get("delta") or {}).get("content")
                    if piece:
                        yield piece


def tagged(text):
    return bool(re.match(r"[\s*_\[(\"']*(?:TALK|PASS)\b", str(text or ""), re.I))


def split(text):
    """("TALK" / "PASS" / "" while it is not known yet, the words after it). A reply without either word is a PASS:
    what the user said must never be lost."""
    t = text.lstrip(" \n*_[(\"'")
    for word in ("TALK", "PASS"):
        if t.upper().startswith(word):
            rest = t[len(word):]
            return (word, rest.lstrip(" \n*_])\"':.,-–—")) if rest else ("", "")
    return ("", "") if len(t) < 4 and any(w.startswith(t.upper()) for w in ("TALK", "PASS")) else ("PASS", t)

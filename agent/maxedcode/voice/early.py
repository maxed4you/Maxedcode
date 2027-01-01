"""The first step while the user is still speaking: "open Telegram and write to Ann that ..." opens Telegram at "and".

A short request without thinking, in a slot of the model server that nobody uses, gets the words so far and may name one
of two things that harm nobody: a program to open or an open window to go to. Its answer counts only when it is a name
from the lists it was given. What the words mean is the model's to decide, so it works in every language; clicks, typing
and everything else wait for the whole phrase. The turn is then told what is done already.

Only with "Control of the computer" on, in Auto, with a model in the own network and a second slot: with a single one the
turn's cached prompt would be lost. The idea is OpenAI Skydive's; BUA Dive and CPM-o-Desktop do it too.
"""
import asyncio
import re
import threading
import time
from contextlib import suppress

from ..settings import sections
from . import text as spoken_words

LONGEST = 0.7                            # s the end of a phrase waits for an answer that is on its way
TRIES = 4                                # requests for one phrase
APPS_FOR = 900                           # s the list of programs is good for
RULES = (
    "You are the quick hand of an assistant on the user's Windows computer. The user is speaking to the assistant; you get the "
    "words recognized so far: the end may be missing, a word may be misheard, and a program's name may be written in another "
    "alphabet. Decide whether the user has already asked for one of two things as the first step, to be done now: to open a "
    "program, or to go to a window that is open. Answer with one line and nothing else:\n"
    "SWITCH <title> - the window or program they want is in the list of open windows; the title exactly as it is there\n"
    "OPEN <name> - it is not open; the name exactly as it is in the list of programs\n"
    "WAIT - anything else: not clear yet, a question, talk about a program, a request to close it or not to open it, several "
    "different programs fit equally, or something else has to be done before.\n"
    "What they want done in the program afterwards does not matter: \"open X and ...\" broken off is clear already, answer for X. "
    "\"Start\", \"launch\", \"I need X\" in any language are requests to open. When it is not clear what they want: WAIT.\n"
    "The first message is the list of programs: answer it with READY.")


def steady(before, now):
    """The words two looks at a phrase agree on: the last word of a look is often half a word."""
    a, b, n = spoken_words.words(before), spoken_words.words(now), 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return " ".join(b[:n])


def choice(reply, apps, windows):
    """The model's line as a step for the computer tool, None for WAIT and for any name that is not in the lists."""
    found = re.match(r"\W*(SWITCH|OPEN)\b[\s:<\"'*-]*(.+)", str(reply or "").strip().split("\n")[0])
    if not found:
        return None
    name = found[2].strip(" <>\"'*").casefold()
    if found[1] == "OPEN":
        exact = next((a for a in apps if a.casefold() == name), None)
        return {"do": "open", "name": exact} if exact else None
    exact = next((w for w in windows if w.casefold() == name), None)
    return {"do": "focus", "window": exact} if exact else None


class Early:
    def __init__(self, cfg, talker, emit):
        self.cfg, self.talker, self.emit = cfg, talker, emit
        self.lock = threading.Lock()
        self.apps, self.apps_at, self.loading = [], 0.0, False
        self.phrase = 0                          # a new number makes a request on its way stale
        self.last = self.asked = ""
        self.tries, self.since = 0, 0.0          # since: when the request on its way was sent, 0 when there is none
        self.did = ""
        self.control, self.control_at = False, 0.0

    def allowed(self, mode):
        """Not with "answer only me": whose voice it is shows only when the phrase is over."""
        if not self.cfg["early"] or mode != "auto" or self.cfg["owner"]:
            return False
        if time.monotonic() - self.control_at > 5:
            self.control, self.control_at = bool(sections.get("tools").get("computer_tool")), time.monotonic()
        return self.control

    # ── what there is ──
    def prepare(self, mode):
        """When it is called: the list of programs, and the model has read it before the first words."""
        if self.loading or self.apps_at and time.monotonic() - self.apps_at < APPS_FOR or not self.allowed(mode):
            return
        self.loading, self.apps_at = True, time.monotonic()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            self.apps = self._programs()
            if self.ready():
                self.talker.reply(self._messages(), 4)
        except Exception as e:                   # it only ever saves time: without it the turn does it all
            self.emit("early_failed", text=str(e))
        finally:
            self.loading = False

    @staticmethod
    def _programs():
        from ..tools import computer
        try:
            found = computer.start_apps()
        finally:
            computer.HELPER.stop()               # 80 MB that are not needed until the next action
        return sorted(n for n, app in found.items() if not re.match(r"https?:", app) and not re.search(r"\.(txt|html?|chm|url|pdf|rtf)$", app, re.I))

    @staticmethod
    def _windows():
        from ..tools import computer
        return [w["title"] for w in computer.windows() if computer.usable(w)][:20] if computer.WINDOWS else []

    def ready(self):
        """A model in the own network with a slot besides the turn's own."""
        to = self.talker.to
        return bool(self.apps and to and not to["cloud"] and self.talker.room())

    def _messages(self, said="", windows=(), whole=False):
        """The list is a finished exchange of its own: servers that keep a prompt only up to the end of a reply (Qwen4 in
        Basalt) read it once, 1.6 s, and then only the words, 0.2 s."""
        first = [{"role": "system", "content": RULES}, {"role": "user", "content": "Programs:\n" + "\n".join(self.apps)}]
        if not said:
            return first
        return [*first, {"role": "assistant", "content": "READY"}, {"role": "user", "content": "Open windows, the one in front first:\n" + ("\n".join(windows) or "(none)")
                 + f"\n\n{'The whole phrase' if whole else 'The words so far'}: {said}"}]

    # ── the phrase ──
    def hear(self, said, mode, whole=False):
        """The words so far (whole: the phrase is over)."""
        with self.lock:
            sure = " ".join(spoken_words.words(said)) if whole else steady(self.last, said)
            self.last = said
            if self.did or self.since or self.tries >= TRIES or sure == self.asked or len(spoken_words.words(sure)) < 2 or not self.allowed(mode):
                return
            self.asked, self.since = sure, time.monotonic()
            self.tries += 1
            phrase = self.phrase
        threading.Thread(target=self._ask, args=(sure, phrase, whole), daemon=True).start()

    def _ask(self, said, phrase, whole):
        step = None
        try:
            if self.ready():
                windows = self._windows()
                step = choice(self.talker.reply(self._messages(said, windows, whole), 60), self.apps, windows)
        except Exception as e:
            self.emit("early_failed", text=str(e))
        with self.lock:
            if phrase != self.phrase:            # stopped, or the turn has the phrase already
                return
            self.since = 0.0
            if step and self._permitted(step):
                self.did = f"opened {step['name']}" if step["do"] == "open" else f"brought the window \"{step['window']}\" to the front"
            else:
                step = None
        if step:
            self.emit("early", text=step.get("name") or step["window"], did=step["do"])
            self._do(step)

    @staticmethod
    def _permitted(step):
        from ..tools import permissions
        return permissions.check_call("computer", step, step["do"]) not in ("deny", "ask")

    def _do(self, step):
        from ..tools import computer
        with suppress(Exception):
            try:
                out = asyncio.run(computer.act(step))
            finally:
                computer.HELPER.stop()
            if out.startswith("Error"):
                self.emit("early_failed", text=out[:300])

    def deciding(self):
        """An answer is on its way that the end of the phrase should wait for."""
        since = self.since
        return bool(since) and time.monotonic() - since < LONGEST

    def over(self):
        """The phrase goes to the turn, or is dropped: what was done for it, for the turn's message."""
        with self.lock:
            did, self.did = self.did, ""
            self.phrase += 1
            self.last = self.asked = ""
            self.tries, self.since = 0, 0.0
        return did

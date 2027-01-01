"""The conversation. One thread listens and decides, one speaks; the answer comes from brain.py.

asleep -> (its name, the hotkey, a button) -> listening -> thinking -> speaking -> listening for a while -> asleep

A job may take minutes, and the user is not left in silence: a ready phrase comes when the answer does not start at
once, what is said meanwhile is answered by a second request in a free slot (talker.py), and a long silence is broken
by what it is doing now.

A phrase is recognized during the pause after it; the pause then only has to reach its full length before the phrase
counts as finished, longer when it does not sound complete. While it speaks, any other voice makes it quieter at
once, and it stops when what was heard is not its own echo.
"""
import collections
import re
import threading
import time
import traceback

from . import languages, text as words
from .audio import chime
from .brain import Local
from .early import Early
from .talker import ASIDE, Talker, split, tagged

LESSON = 60                              # seconds without a word that end the learning of a voice
LINE_END = 1.0                           # seconds of silence after a line of it
SPOKEN_LIMIT = 1100                      # characters of one answer said aloud; the rest is on the screen
CALLED = 8                               # seconds to start talking after being called
ACK_AFTER = 1.4                          # seconds of silence after a request before "one second"
PROGRESS = (18, 35, 60, 120)             # ... before it says what it is doing: ever more rarely, the last one repeats
SIDE_FOLLOW = 8                          # seconds the name is not needed while it works
HOLD = 0.6                               # seconds somebody talks over it before it falls silent to listen
MORE = 1.1                               # seconds of silence when the phrase sounds unfinished

EDITS = ("edit_file", "write_file", "patch", "apply_diff")
# what a turn does now -> its phrase in phrases.json; any other tool: "still working"
DOING = {"think": "think", "write": "write", "powershell": "now_command", "bash": "now_command", "py_run": "now_code",
         "read_file": "now_read", "grep": "now_search", "glob": "now_search", "web_search": "now_web", "fetch_url": "now_page",
         "browser": "now_browser", "computer": "now_computer", "subagent": "now_helper", **{k: "now_edit" for k in EDITS}}
ASKS = {"powershell": "command", "bash": "command", "py_run": "code", "browser": "browser", "computer": "computer",
        "cloud_code": "cloud_code", **{k: "edit" for k in EDITS}}


class Job:
    """What the running turn does, for the second voice and for the phrases about progress."""

    def __init__(self, text, phrases):
        self.text, self.phrases, self.began = text, phrases, time.monotonic()
        self.steps, self.now, self.log, self.wrote, self.thought = 0, "think", [], "", ""

    def step(self, content, calls):
        self.steps += 1
        self.thought = ""
        if content.strip():
            self.wrote = words.to_speech(content)[:400]
        for c in calls:
            self.now = str(c.get("name") or "work")
            self.log.append(f"{self.now} {str(c.get('arguments') or '')[:140]}")
        del self.log[:-8]

    def doing(self):
        return self.phrases[DOING.get(self.now, "work")]

    def status(self):
        """In words, for the model of the second voice."""
        lines = [f"The job: {self.text[:600]}", f"Running for {int(time.monotonic() - self.began)} s, steps done: {self.steps}.",
                 f"Now: {self.doing()}"]
        if self.log:
            lines.append("Last actions:\n" + "\n".join("- " + x for x in self.log))
        if self.wrote:
            lines.append("It wrote last: " + self.wrote)
        if self.thought.strip():
            lines.append("What it is thinking about: ..." + " ".join(self.thought.split())[-500:])
        return "\n".join(lines)


class Talk:
    def __init__(self, cfg, mic, ear, mouth, speaker, emit, owner=None):
        self.owner, self.stranger_at, self.lesson_until, self.line = owner, 0.0, 0.0, []
        self.cfg, self.mic, self.ear, self.mouth, self.speaker, self.emit = cfg, mic, ear, mouth, speaker, emit
        self.local = Local(cfg, self)
        self.brain = self.local
        self.speak()
        self.talker = Talker(cfg)
        self.early = Early(cfg, self.talker, emit)
        self.job, self.asides, self.siding = None, [], 0
        self.waiting, self.asked = {}, 0          # asked of the turn itself, answered after its step: {id: words}
        self.acked, self.told, self.sound_at = True, 0, 0.0      # "one second" said; progress phrases said; last heard from
        self.by_side = False                      # what is being said comes from the second voice, not from the turn
        self.lock = threading.RLock()
        self.awake_until = 0.0
        self.engaged = False                     # called since it last went to sleep: with "listen": "always" it stays
        self.hearing = ""                        # the words of the phrase being said, so far (engine.Ear's look)
        self.said, self.deadline = "", None       # words waiting for the pause to end
        self.approval = None                      # {"id", "text"}
        self.dictating = 0.0                      # until when words go into an input field instead
        self.gen = 0                              # a new number makes everything queued to be said stale
        self.queue, self.cond = collections.deque(), threading.Condition()
        self.making = False
        self.cut = words.Sentences()
        self.streamed, self.count, self.gag, self.answered = "", 0, False, False
        self.was_speaking = False
        self.over_at = self.mistaken = 0.0        # talked over since; until when that is not trusted (its own echo, "uh-huh")
        self.muted, self.running, self.state = False, True, ""
        self.heard = self.answer = ""

    def speak(self):
        """The spoken language's words and phrases (again when the setting changes)."""
        lang = languages.chosen(self.cfg)
        self.phrases, self.lex = languages.pack(lang)["say"], words.lexicon(lang)

    def names(self):
        return self.cfg["word"] or ",".join(self.lex.names)

    # ── state ──
    @property
    def speaking(self):
        return self.making or bool(self.queue) or self.speaker.active

    @property
    def awake(self):
        """Listening without its name: called and set to listen without stopping, within "follow" seconds of the last
        words, or in the middle of what is being said."""
        return (self.engaged and self.cfg["listen"] == "always") or time.monotonic() < self.awake_until or bool(self.said)

    def show(self):
        """The state for the orb and the window; told only when it changes."""
        state = ("off" if self.muted else "nomic" if self.mic.error else "ask" if self.approval and not self.speaking
                 else "learn" if self.learning else "speak" if self.speaking else "dictate" if self.dictating else "think" if self.brain.busy
                 else "listen" if self.awake else "sleep")
        if state != self.state:
            self.state = state
            self.emit("state", state=state, error=self.mic.error)

    def sound(self, kind):
        if self.cfg["sounds"]:
            self.play(*chime(self.speaker.np, kind))

    def play(self, samples, rate, text=""):
        try:
            self.speaker.play(samples, rate, text)
        except Exception as e:
            self.emit("error", text=f"speakers: {e}")

    # ── speaking ──
    def say(self, text, aloud=False):
        """aloud: even with "Answer aloud" off (the sample of a voice)."""
        if not text or not (aloud or self.cfg["speak"]):
            return
        with self.cond:
            self.queue.append((self.gen, text))
            self.cond.notify()

    def voice_loop(self):
        while self.running:
            with self.cond:
                while not self.queue and self.running:
                    self.cond.wait()
                if not self.running:
                    return
                gen, text = self.queue.popleft()
                self.making = True
            try:
                if gen == self.gen:
                    samples, rate = self.mouth.say(text, self.cfg)
                    if gen == self.gen:
                        self.play(samples, rate, text)
            except Exception as e:
                self.emit("error", text=f"voice: {e}")
            finally:
                self.making = False

    def hush(self):
        """Silence now; what was still to be said of this answer is dropped."""
        with self.cond:
            self.gen += 1
            self.queue.clear()
        self.speaker.stop()
        self.cut = words.Sentences()

    # ── the answer comes in (from the brain's thread) ──
    def on_think(self, piece):
        if self.job:
            self.job.now = "think"
            self.job.thought = (self.job.thought + piece)[-2000:]

    def on_delta(self, piece):
        with self.lock:
            self.streamed += piece
            if self.job:
                self.job.now = "write"
            if not self.gag:
                for s in self.cut.feed(piece):
                    self._speak_part(s)

    def _speak_part(self, s):
        if self.count > SPOKEN_LIMIT:
            return
        self.count += len(s)
        self.answered, self.by_side = True, False
        self.say(self.phrases["rest"] if self.count > SPOKEN_LIMIT else s)

    def on_reset(self):
        """The model's reply is started again: what was not said yet of the first try is not said."""
        with self.lock:
            if self.streamed and not self.gag:
                self.hush()
            self.streamed = ""

    def on_message(self, content, calls):
        """A step is whole. A server that does not stream sent no deltas: its text is said now."""
        with self.lock:
            if self.job:
                self.job.step(content, calls)
            if not self.gag:
                if not self.streamed:
                    for s in self.cut.feed(content):
                        self._speak_part(s)
                for s in self.cut.end():
                    self._speak_part(s)
            if words.to_speech(content):
                self.answer = content
                self.emit("answer", text=content)
            self.streamed, self.gag = "", False

    def on_result(self, text):
        """The turn's final answer: said when the steps did not bring it (a question to the user, a finish tool)."""
        with self.lock:
            text = text.strip()
            if text and words.to_speech(text) not in words.to_speech(self.answer) and not self.gag:
                self.emit("answer", text=text)
                for s in self.cut.feed(text) + self.cut.end():
                    self._speak_part(s)
                self.answer = text

    def on_approval(self, rid, tool, data):
        t = self.phrases
        what = t[ASKS.get(tool, "other")].format(path=re.split(r"[\\/]", str(data.get("path") or ""))[-1], tool=tool)
        steps = [x for x in data.get("steps") or [] if isinstance(x, dict)]
        if tool == "computer" and data.get("mark"):
            what += f": {data['mark']}"          # "May I act on the screen: Send?"
        detail = str(data.get("told") or "; ".join(" ".join(map(str, x.values())) for x in steps) or data.get("command") or data.get("code") or data.get("path") or data.get("task") or
                     " ".join(str(v) for v in data.values()))[:600]
        with self.lock:
            self.approval = {"id": rid, "text": t["ask"].format(what=what), "detail": detail}
        self.emit("approval", **self.approval)
        self.say(self.approval["text"])

    def answer_approval(self, ok):
        with self.lock:
            asked, self.approval = self.approval, None
        if asked:
            self.brain.approve(asked["id"], ok)
            self.emit("approved", id=asked["id"], ok=ok)
            self.sound("ok" if ok else "sleep")

    def on_end(self, error=""):
        with self.lock:
            self.approval, self.job = None, None
            for s in self.cut.end():
                if not self.gag:
                    self._speak_part(s)
            self.gag, self.streamed = False, ""
            if error:
                t = self.phrases
                self.sound("error")
                self.emit("error", text=error)
                down = re.search(r"connect|refused|10061|timed? ?out", error, re.I)
                self.say(t["failed"] + (" " + t["nomodel"] if down else ""))
            self.awake_until = time.monotonic() + self.cfg["follow"]
        self.emit("end", error=error)

    # ── commands ──
    def called(self):
        """By name, the hotkey or a button: listen now."""
        self.hush()
        self.early.over()
        self.gag = self.brain.busy
        self.dictating = 0.0
        self.awake_until = time.monotonic() + CALLED
        self.engaged = True
        self.sound("wake")
        self.brain.warm()
        self.emit("called")

    def submit(self, text):
        with self.lock:
            self.heard = text
            self.emit("heard", text=text)
            did = self.early.over()
            if self.brain.busy:
                self.gag = bool(self.streamed)           # the step being written answers the old words
                self.count = 0
                self.awake_until = time.monotonic() + SIDE_FOLLOW
                threading.Thread(target=self.side, args=(text, self.gen), daemon=True).start()
                return
            asides, self.asides = self.asides, []
            self.begin(text)
            self.awake_until = time.monotonic() + SIDE_FOLLOW
            self.count, self.answered, self.answer, self.gag, self.streamed = 0, False, "", False, ""
            self.cut = words.Sentences()
        self.brain.start(text, asides, **({"did": did} if did else {}))

    def begin(self, text):
        """A turn starts (its own, or the attached window's)."""
        self.job, self.acked, self.told, self.sound_at = Job(text, self.phrases), False, 0, time.monotonic()
        self.answered = False

    def side(self, text, gen):
        """Said while a turn runs. With a free slot the second voice answers and decides whom the words are for.
        Without one a ready phrase tells what it is doing, and the turn decides and answers after its step."""
        kind = reply = ""
        self.siding += 1
        try:
            job = self.job
            if self.cfg["side"] and job and self.talker.room():
                cut, said = words.Sentences(), 0
                for piece in self.talker.ask(text, job.status(), self.asides):
                    reply += piece
                    kind, rest = split(reply)
                    if gen != self.gen:                  # interrupted, or something newer was said
                        break
                    if kind:
                        self.by_side = True
                        for s in cut.feed(rest[said:]):
                            self.say(s)
                        said = len(rest)
                for s in cut.end() if gen == self.gen else ():
                    self.say(s)
                kind, reply = split(reply)
        except (OSError, ValueError, KeyError) as e:     # queued behind the turn after all, or refused
            self.emit("side_failed", text=str(e))
        finally:
            self.siding -= 1
        if kind == "TALK" and reply.strip():
            with self.lock:
                self.asides = (self.asides + [(text, reply.strip())])[-6:]
        elif not reply.strip() and self.ask_turn(text):
            return None
        else:
            if not self.pass_on(text):
                return None
            if not reply.strip():
                reply = self.ready("passed")
        self.emit("side", text=text, answer=reply.strip(), passed=kind != "TALK")

    def ready(self, what):
        """A phrase that needs no model, with what the turn does now."""
        phrase = (self.phrases[what] + " " + (self.job.doing() if self.job else "")).strip()
        self.by_side = True
        self.say(phrase)
        return phrase

    def pass_on(self, text):
        """The words become part of the job. False: the turn ended meanwhile, they are a request of their own now."""
        with self.lock:
            asides, self.asides = self.asides, []
            busy = self.brain.busy
        if busy:
            self.brain.steer(text, asides)
        else:
            self.submit(text)
        return busy

    def ask_turn(self, text):
        """No slot is free: the turn itself is asked after the step it is in. False when that is not possible."""
        if not self.cfg["side"]:
            return False
        with self.lock:
            if not self.brain.busy:
                return False
            self.asked += 1
            rid = f"v{self.asked}"
            self.waiting[rid] = text
        if not self.brain.question(ASIDE.format(id=rid, text=text)):
            self.waiting.pop(rid, None)
            return False
        self.ready("wait")
        self.emit("side_wait", text=text)
        return True

    def on_aside(self, question, answer, stopped=False):
        """The turn's answer to ask_turn()."""
        found = re.search(r'<voice-aside id="(\w+)">', question)
        text = self.waiting.pop(found.group(1), None) if found else None
        if text is None or stopped:
            return
        kind, reply = split(answer) if tagged(answer) else ("PASS", "")       # an error or no answer: the words still count
        if kind == "TALK" and reply.strip():
            with self.lock:
                self.asides = (self.asides + [(text, reply.strip())])[-6:]
        elif not self.pass_on(text):
            return
        if reply.strip():
            self.by_side = True
            cut = words.Sentences()
            for s in cut.feed(reply) + cut.end():
                self.say(s)
        self.awake_until = max(self.awake_until, time.monotonic() + SIDE_FOLLOW)
        self.emit("side", text=text, answer=reply.strip(), passed=kind != "TALK")

    def unanswered(self):
        with self.lock:
            left, self.waiting = list(self.waiting.values()), {}
        return left

    def keep_company(self, now):
        """A turn that is silent for long: "one second" first, then what it is doing."""
        if self.speaking or self.siding or self.ear.talking or self.said or self.approval or self.dictating:
            self.sound_at = now
            return
        if not self.job or not self.brain.busy or not self.cfg["progress"]:
            return
        quiet = now - self.sound_at
        if not self.acked and not self.answered and quiet > ACK_AFTER:
            self.acked = self.by_side = True
            ready = self.phrases["ack"]
            self.say(ready[int(now * 10) % len(ready)])
        elif quiet > PROGRESS[min(self.told, len(PROGRESS) - 1)]:
            self.told, self.by_side = self.told + 1, True
            self.say(self.job.doing())

    def stop(self):
        """"Stop": the voice and the running turn; if neither, back to sleep. Said over the second voice it only
        silences that one: the job goes on, a "stop" in silence ends it."""
        was = self.speaking
        self.early.over()
        if was and self.by_side and self.brain.busy and not self.approval:
            self.said, self.deadline = "", None
            self.hush()
            self.awake_until = time.monotonic() + SIDE_FOLLOW
            return None
        self.said, self.deadline = "", None
        self.hush()
        if self.approval:
            self.answer_approval(False)
        if self.brain.busy:
            self.gag = True
            self.brain.stop()
        elif not was:
            return self.sleep()
        self.awake_until = time.monotonic() + self.cfg["follow"]

    def sleep(self):
        self.said, self.deadline, self.awake_until, self.engaged = "", None, 0.0, False
        self.early.over()
        self.sound("sleep")

    def dictate(self, on):
        """Words go to the window's input field until switched off (or a minute without speech)."""
        self.dictating = time.monotonic() + 60 if on else 0.0
        if on:
            self.hush()
            self.sound("wake")

    def attach(self, brain):
        """The window or the terminal takes the conversation over (None: back to its own)."""
        with self.lock:
            if brain is None and self.brain is not self.local:
                self.approval = None
            self.brain = brain or self.local

    # ── the owner's voice ──
    @property
    def learning(self):
        return bool(self.owner and self.owner.learning)

    def learn(self, on):
        """The next phrases are lines the owner reads. ValueError: why it cannot be now."""
        if not on:
            return self.owner.cancel()
        if self.brain.busy or self.approval:
            raise ValueError("busy")
        if self.muted:
            self.mute(False)
        self.hush()
        self.said, self.deadline, self.awake_until, self.dictating, self.line = "", None, 0.0, 0.0, []
        self.owner.begin()
        self.lesson_until = time.monotonic() + LESSON
        self.sound("wake")
        return None

    def on_line(self, now):
        """A line may be read with pauses, and each part comes alone: it is over after LINE_END of silence."""
        if now > self.lesson_until:
            return self.owner.cancel()
        if self.ear.talking or not self.line or now < self.line[-1][0] + LINE_END:
            return None
        parts, self.line, self.lesson_until = [x for _, x in self.line], [], now + LESSON
        try:
            done = self.owner.learn(parts)
        except Exception as e:
            self.owner.cancel()
            return self.emit("error", text=f"owner's voice: {e}")
        self.sound("error" if self.owner.why else "ok")
        self.emit("learned" if done else "lesson", **(self.owner.lesson() or {}))

    def allowed(self, what, samples):
        """Whether the one who said it may. Anybody's "stop" gets the benefit of the doubt."""
        if self.owner is None or self.owner.mine(samples, what):
            return True
        self.stranger_at = time.monotonic()
        self.speaker.duck(False)
        self.emit("stranger", score=round(self.owner.score, 2), need=round(self.owner.wanted, 2))
        return False

    # ── listening ──
    @property
    def mode(self):
        """The permission mode of the turns that answer: its own, or the attached chat's."""
        return self.cfg["mode"] if self.brain is self.local else getattr(self.brain, "mode", "")

    def first_step(self, so_far):
        """The words of a request while it is said: its first step may be clear already (early.py)."""
        if self.learning or self.muted or self.dictating or self.approval or self.speaking or self.brain.busy:
            return
        if not self.awake:
            called, so_far = words.wake(so_far, self.names(), self.lex) if self.cfg["wake"] else (False, "")
            if not called:
                return
        self.early.hear(f"{self.said} {so_far}".strip(), self.mode)

    def on_words(self, words):
        """What is said so far: to the window and the mark as it comes, while it dictates or listens. Not while it
        speaks itself: the microphone may hear its own voice then."""
        self.first_step(words)
        if self.learning or self.muted or not (self.dictating or self.awake) or self.speaking and not self.dictating:
            return
        self.hearing = words
        self.emit("hearing", text=words, dictation=bool(self.dictating))

    def on_text(self, text, seconds=0.0, samples=None):
        if self.hearing:                         # the phrase is over: what follows says what it was
            self.hearing = ""
            self.emit("hearing", text="", dictation=bool(self.dictating))
        if self.learning:
            if samples is not None:
                self.line.append((time.monotonic(), samples))
            return None
        if not text:
            self.mistaken = time.monotonic() + 10
            return self.speaker.duck(False)
        if self.dictating:
            if not self.allowed("dictation", samples):
                return None
            self.dictating = time.monotonic() + 60
            return self.emit("dictation", text=text)
        what, said = words.decide(text, names=self.names() if self.cfg["wake"] or self.awake else "\0", lex=self.lex,
                                  awake=self.awake, busy=self.brain.busy, approval=bool(self.approval),
                                  speaking=self.speaker.saying(), barge=self.cfg["barge"])
        if what == "ignore":
            self.early.over()
            self.mistaken = time.monotonic() + 10
            return self.speaker.duck(False)
        if not self.allowed(what, samples):
            return None
        if what == "wake":
            return self.called()
        if what == "stop":
            return self.stop()
        if what in ("yes", "no"):
            self.hush()
            return self.answer_approval(what == "yes")
        if what == "sleep":
            return self.sleep()
        if what == "hush":
            self.hush()
            self.gag = self.brain.busy
            self.awake_until = time.monotonic() + CALLED
            return None
        if self.approval:                        # neither yes nor no: asked once more, nothing is approved
            self.hush()
            return self.say(self.phrases["yesno"])
        self.hush()
        self.gag = self.gag or self.brain.busy and bool(self.streamed)       # what is still being written answers the old words
        if not self.said:
            self.brain.warm()
        self.said = (self.said + " " + said).strip()
        if not self.brain.busy:
            self.early.hear(self.said, self.mode, whole=True)
        # 0.25 s of silence and the recognizer's own time have passed already
        gone = 0.25 + getattr(self.ear, "took", 0.15)
        self.deadline = time.monotonic() + max(0.0, (self.cfg["pause"] if words.finished(said, self.lex) else MORE + 0.4) - gone)

    def make_way(self, now):
        """Somebody talks over the voice: quieter at once, silent when it goes on. What was said decides then whether
        the rest is dropped or read on from the same place."""
        over = self.ear.talking and self.speaking and not self.muted and self.cfg["barge"] != "off"
        if over or self.over_at:
            self.over_at = (self.over_at or now) if over else 0.0
            sure = self.cfg["barge"] == "any" and now > self.mistaken and not (self.owner and self.owner.on)
            self.speaker.duck(over, over and sure and now - self.over_at > HOLD)

    def step(self, frame):
        """20 ms of sound, as Mic.read gives them (None: none came)."""
        if frame is not None and not self.muted:
            for ev in self.ear.feed(*frame):
                if self.muted:                   # switched off while this was being recognized
                    break
                if ev[0] == "text":
                    self.on_text(*ev[1:])
                elif ev[0] == "words":
                    self.on_words(ev[1])
        elif self.muted and self.ear.talking:    # cut off in the middle of a phrase: its end never comes
            self.ear.reset()
        now = time.monotonic()
        self.make_way(now)
        if self.learning:
            self.on_line(now)
        if self.said and self.deadline and now >= self.deadline and not self.ear.talking and not self.early.deciding():
            text, self.said, self.deadline = self.said, "", None
            self.submit(text)
        if self.said and self.ear.talking:
            self.deadline = now + MORE
        elif self.ear.talking and now < self.awake_until:
            self.awake_until = max(self.awake_until, now + 2)      # still talking: do not fall asleep
        speaking = self.speaking
        if self.was_speaking and not speaking and self.awake_until:
            self.awake_until = max(self.awake_until, now + (SIDE_FOLLOW if self.brain.busy else self.cfg["follow"]))
        self.keep_company(now)
        self.was_speaking = speaking
        if self.dictating and now > self.dictating:
            self.dictating = 0.0
        if self.brain is not self.local and now - self.brain.seen > 45:       # the window went away without a word
            self.attach(None)
            self.emit("attached", name="")
        self.brain.tick()
        if (self.cfg["side"] or self.cfg["early"]) and self.awake and not self.brain.busy:
            self.talker.refresh()                        # who answers is known before the first job
            self.early.prepare(self.mode)
        self.speaker.tick()
        self.show()

    def loop(self):
        threading.Thread(target=self.voice_loop, daemon=True).start()
        self.mic.open()
        while self.running:
            try:
                if self.muted:                   # the microphone is closed: nothing to read, nothing to reopen
                    time.sleep(0.05)
                self.step(None if self.muted else self.mic.read())
            except Exception:
                self.emit("error", text=traceback.format_exc()[-1500:])
                time.sleep(0.2)

    def mute(self, on):
        """Only the microphone: the turn goes on and its answer is read to the end."""
        self.muted = on
        if on:
            self.said, self.deadline, self.awake_until, self.dictating = "", None, 0.0, 0.0
            self.speaker.duck(False)
            self.mic.close()
        else:
            self.ear.reset()
            self.mic.open()

    def unmute(self):
        """The microphone is on again and listens; an answer that is written or read meanwhile goes on."""
        self.mute(False)
        if self.speaking or self.brain.busy or self.approval:
            self.awake_until = time.monotonic() + CALLED
        else:
            self.called()

    def close(self):
        self.running = False
        with self.cond:
            self.cond.notify_all()
        self.local.close()
        self.mic.close()
        self.speaker.close()

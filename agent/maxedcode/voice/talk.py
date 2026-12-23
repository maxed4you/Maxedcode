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

from . import language, text as words
from .audio import chime
from .brain import Local
from .talker import ASIDE, Talker, split, tagged

SPOKEN_LIMIT = 1100                      # characters of one answer said aloud; the rest is on the screen
CALLED = 8                               # seconds to start talking after being called
ACK_AFTER = 1.4                          # seconds of silence after a request before "one second"
PROGRESS = (18, 35, 60, 120)             # ... before it says what it is doing: ever more rarely, the last one repeats
SIDE_FOLLOW = 8                          # seconds the name is not needed while it works
MORE = 1.1                               # seconds of silence when the phrase sounds unfinished

SAY = {
    "ru": {"rest": "Остальное на экране.", "failed": "Не получилось. ", "yesno": "Скажи: да или нет.",
           "ask": "Разрешаешь {what}?", "shell": "выполнить команду", "powershell": "выполнить команду",
           "bash": "выполнить команду", "py_run": "запустить код", "edit": "изменить файл {path}",
           "browser": "поработать в твоём браузере", "computer": "действие на экране", "cloud_code": "отправить задание в облако",
           "other": "использовать инструмент {tool}", "ready": "Я здесь.",
           "ack": ("Сейчас.", "Секунду.", "Сейчас посмотрю.", "Делаю."), "passed": "Понял, учту.", "wait": "Секунду.", "nomodel": "Сервер модели не отвечает."},
    "en": {"rest": "The rest is on the screen.", "failed": "It did not work. ", "yesno": "Say yes or no.",
           "ask": "May I {what}?", "shell": "run a command", "powershell": "run a command", "bash": "run a command",
           "py_run": "run some code", "edit": "change the file {path}", "browser": "work in your browser",
           "computer": "act on the screen", "cloud_code": "send a task to the cloud", "other": "use the tool {tool}",
           "ack": ("One second.", "On it.", "Let me see.", "Working on it."), "passed": "Got it.", "wait": "One second.",
           "ready": "I'm here.", "nomodel": "The model server does not answer."},
}
EDITS = ("edit_file", "write_file", "patch", "apply_diff")
# What it is doing, as one says it: [ru, en]. Any other tool: "working".
DOING = {"think": ("Думаю.", "Thinking."), "work": ("Ещё работаю.", "Still working."), "write": ("Пишу ответ.", "Writing the answer."),
         "powershell": ("Выполняю команду.", "Running a command."), "bash": ("Выполняю команду.", "Running a command."),
         "py_run": ("Запускаю код.", "Running some code."), "read_file": ("Читаю файлы.", "Reading files."),
         "grep": ("Ищу по файлам.", "Searching the files."), "glob": ("Ищу файлы.", "Looking for files."),
         "web_search": ("Ищу в интернете.", "Searching the web."), "fetch_url": ("Читаю страницу.", "Reading a page."),
         "browser": ("Работаю в браузере.", "Working in the browser."), "computer": ("Работаю с программой на экране.", "Working in a program on the screen."),
         "subagent": ("Помощник изучает вопрос.", "A helper is looking into it."), **{k: ("Правлю файлы.", "Editing files.") for k in EDITS}}


class Job:
    """What the running turn does, for the second voice and for the phrases about progress."""

    def __init__(self, text):
        self.text, self.began = text, time.monotonic()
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
        return DOING.get(self.now, DOING["work"])[0 if language() == "ru" else 1]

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
    def __init__(self, cfg, mic, ear, mouth, speaker, emit):
        self.cfg, self.mic, self.ear, self.mouth, self.speaker, self.emit = cfg, mic, ear, mouth, speaker, emit
        self.local = Local(cfg, self)
        self.brain = self.local
        self.talker = Talker(cfg)
        self.job, self.asides, self.siding = None, [], 0
        self.waiting, self.asked = {}, 0          # asked of the turn itself, answered after its step: {id: words}
        self.acked, self.told, self.sound_at = True, 0, 0.0      # "one second" said; progress phrases said; last heard from
        self.by_side = False                      # what is being said comes from the second voice, not from the turn
        self.lock = threading.RLock()
        self.awake_until = 0.0
        self.said, self.deadline = "", None       # words waiting for the pause to end
        self.approval = None                      # {"id", "text"}
        self.dictating = 0.0                      # until when words go into an input field instead
        self.gen = 0                              # a new number makes everything queued to be said stale
        self.queue, self.cond = collections.deque(), threading.Condition()
        self.making = False
        self.cut = words.Sentences()
        self.streamed, self.count, self.gag, self.answered = "", 0, False, False
        self.was_speaking = False
        self.muted, self.running, self.state = False, True, ""
        self.heard = self.answer = ""

    # ── state ──
    @property
    def speaking(self):
        return self.making or bool(self.queue) or self.speaker.active

    @property
    def awake(self):
        return time.monotonic() < self.awake_until or bool(self.said)

    def show(self):
        """The state for the orb and the window; told only when it changes."""
        state = ("off" if self.muted else "nomic" if self.mic.error else "ask" if self.approval and not self.speaking
                 else "speak" if self.speaking else "dictate" if self.dictating else "think" if self.brain.busy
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
    def say(self, text):
        if not text or not self.cfg["speak"]:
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
        self.say(SAY[language()]["rest"] if self.count > SPOKEN_LIMIT else s)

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
        t = SAY[language()]
        if tool in EDITS:
            what = t["edit"].format(path=re.split(r"[\\/]", str(data.get("path") or ""))[-1])
        else:
            what = t.get(tool) or t["other"].format(tool=tool)
        detail = str(data.get("command") or data.get("code") or data.get("path") or data.get("task") or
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
                t = SAY[language()]
                self.sound("error")
                self.emit("error", text=error)
                down = re.search(r"connect|refused|10061|timed? ?out", error, re.I)
                self.say(t["failed"] + (t["nomodel"] if down else ""))
            self.awake_until = time.monotonic() + self.cfg["follow"]
        self.emit("end", error=error)

    # ── commands ──
    def called(self):
        """By name, the hotkey or a button: listen now."""
        self.hush()
        self.gag = self.brain.busy
        self.dictating = 0.0
        self.awake_until = time.monotonic() + CALLED
        self.sound("wake")
        self.brain.warm()
        self.emit("called")

    def submit(self, text):
        with self.lock:
            self.heard = text
            self.emit("heard", text=text)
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
        self.brain.start(text, asides)

    def begin(self, text):
        """A turn starts (its own, or the attached window's)."""
        self.job, self.acked, self.told, self.sound_at = Job(text), False, 0, time.monotonic()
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
        phrase = (SAY[language()][what] + " " + (self.job.doing() if self.job else "")).strip()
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
            ready = SAY[language()]["ack"]
            self.say(ready[int(now * 10) % len(ready)])
        elif quiet > PROGRESS[min(self.told, len(PROGRESS) - 1)]:
            self.told, self.by_side = self.told + 1, True
            self.say(self.job.doing())

    def stop(self):
        """"Stop": the voice and the running turn; if neither, back to sleep. Said over the second voice it only
        silences that one: the job goes on, a "stop" in silence ends it."""
        was = self.speaking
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
        self.said, self.deadline, self.awake_until = "", None, 0.0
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

    # ── listening ──
    def on_text(self, text, seconds=0.0):
        if not text:
            return self.speaker.duck(False)
        if self.dictating:
            self.dictating = time.monotonic() + 60
            return self.emit("dictation", text=text)
        what, said = words.decide(text, names=self.cfg["word"] if self.cfg["wake"] or self.awake else "\0",
                                  awake=self.awake, busy=self.brain.busy, approval=bool(self.approval),
                                  speaking=self.speaker.saying(), barge=self.cfg["barge"])
        if what == "ignore":
            return self.speaker.duck(False)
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
            return self.say(SAY[language()]["yesno"])
        self.hush()
        if not self.said:
            self.brain.warm()
        self.said = (self.said + " " + said).strip()
        # the recognizer needed 0.25 s of silence and its own time already
        self.deadline = time.monotonic() + (max(0.0, self.cfg["pause"] - 0.4) if words.finished(said) else MORE)

    def step(self, frame):
        """20 ms of sound, as Mic.read gives them (None: none came)."""
        if frame is not None and not self.muted:
            for ev in self.ear.feed(*frame):
                if ev[0] == "start":
                    if self.speaking and self.cfg["barge"] != "off":
                        self.speaker.duck(True)
                else:
                    self.on_text(ev[1], ev[2])
        now = time.monotonic()
        if self.said and self.deadline and now >= self.deadline and not self.ear.talking:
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
        if self.cfg["side"] and self.awake and not self.brain.busy:
            self.talker.refresh()                        # who answers is known before the first job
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
        self.muted = on
        if on:
            self.stop()
            self.mic.close()
        else:
            self.ear.reset()
            self.mic.open()

    def close(self):
        self.running = False
        with self.cond:
            self.cond.notify_all()
        self.local.close()
        self.mic.close()
        self.speaker.close()

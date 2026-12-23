"""The conversation. One thread listens and decides, one speaks; the answer comes from brain.py.

asleep -> (its name, the hotkey, a button) -> listening -> thinking -> speaking -> listening for a while -> asleep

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

SPOKEN_LIMIT = 1100                      # characters of one answer said aloud; the rest is on the screen
CALLED = 8                               # seconds to start talking after being called
MORE = 1.1                               # seconds of silence when the phrase sounds unfinished

SAY = {
    "ru": {"rest": "Остальное на экране.", "failed": "Не получилось. ", "yesno": "Скажи: да или нет.",
           "ask": "Разрешаешь {what}?", "shell": "выполнить команду", "powershell": "выполнить команду",
           "bash": "выполнить команду", "py_run": "запустить код", "edit": "изменить файл {path}",
           "browser": "поработать в твоём браузере", "computer": "действие на экране", "cloud_code": "отправить задание в облако",
           "other": "использовать инструмент {tool}", "ready": "Я здесь.", "nomodel": "Сервер модели не отвечает."},
    "en": {"rest": "The rest is on the screen.", "failed": "It did not work. ", "yesno": "Say yes or no.",
           "ask": "May I {what}?", "shell": "run a command", "powershell": "run a command", "bash": "run a command",
           "py_run": "run some code", "edit": "change the file {path}", "browser": "work in your browser",
           "computer": "act on the screen", "cloud_code": "send a task to the cloud", "other": "use the tool {tool}",
           "ready": "I'm here.", "nomodel": "The model server does not answer."},
}
EDITS = ("edit_file", "write_file", "patch", "apply_diff")


class Talk:
    def __init__(self, cfg, mic, ear, mouth, speaker, emit):
        self.cfg, self.mic, self.ear, self.mouth, self.speaker, self.emit = cfg, mic, ear, mouth, speaker, emit
        self.local = Local(cfg, self)
        self.brain = self.local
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
    def on_delta(self, piece):
        with self.lock:
            self.streamed += piece
            if not self.gag:
                for s in self.cut.feed(piece):
                    self._speak_part(s)

    def _speak_part(self, s):
        if self.count > SPOKEN_LIMIT:
            return
        self.count += len(s)
        self.answered = True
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
            self.approval = None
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
                self.brain.steer(text)
                return
            self.count, self.answered, self.answer, self.gag, self.streamed = 0, False, "", False, ""
            self.cut = words.Sentences()
        self.brain.start(text)

    def stop(self):
        """"Stop": the voice first; a running turn; if neither, back to sleep."""
        was = self.speaking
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
        if self.was_speaking and not speaking and not self.brain.busy and self.awake_until:
            self.awake_until = max(self.awake_until, now + self.cfg["follow"])
        self.was_speaking = speaking
        if self.dictating and now > self.dictating:
            self.dictating = 0.0
        if self.brain is not self.local and now - self.brain.seen > 45:       # the window went away without a word
            self.attach(None)
            self.emit("attached", name="")
        self.brain.tick()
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

"""Whose voice it is: with the setting "owner" it answers one person, not the television or somebody else in the room.

The owner reads a few lines once; what is kept is their voiceprint (owner.json: 192 numbers, no recording), on this PC
only. It is a filter, not a lock: a recording of the owner, or a very similar voice, passes.

Measured 2026-12-25 on 54 Russian speakers (VoxForge), learned from one session and tried on others, cut by the same
speech detector. CAM++ (3D-Speaker) was the best of five models on short phrases: 0.5 s 5.8 % errors, 0.8 s 3.3 %,
1.2 s 2.1 %, 2 s 1.4 %, 27 ms a phrase. The same likeness means more in a short phrase than in a long one, so what is
asked for grows with the length (NEED). With noise or a television 10 dB below, NEED loses 17 % / 12 % of the owner's
phrases of 0.8 s and 2 % of those of 2 s; clean: 1 % / 1 %, and 6-8 % of the strangers' phrases pass.
"""
import json
import os
import sys
import threading
import time
from contextlib import suppress

from . import HOME, MODELS, language, save

PRINT = HOME / "owner.json"
RATE = 16000
NEED = ((0.3, 0.25), (0.5, 0.30), (0.8, 0.35), (1.2, 0.39), (2.0, 0.42), (3.0, 0.45))     # seconds of speech, likeness
STRICTER, LOOSER = 0.05, 0.15            # a yes to an approval; "stop" and its bare name, which must not be lost in noise
ALIKE = 0.45                             # the lines of one lesson among themselves (one person: 0.66 and more)
SHORTEST = 1.5                           # seconds of speech in a line worth learning from
LINES = {
    "ru": ("Джарвис, какая сегодня погода и что у меня запланировано на вечер?",
           "Открой браузер и найди хороший рецепт борща на четыре порции.",
           "Сделай музыку потише и напомни мне позвонить через двадцать минут.",
           "Проверь последние изменения в проекте и запусти все тесты."),
    "en": ("Jarvis, what is the weather like today, and what are my plans for the evening?",
           "Open the browser and find a good soup recipe for four people.",
           "Turn the music down and remind me to make a call in twenty minutes.",
           "Look at the latest changes in the project and run all the tests."),
}


def known():
    return PRINT.is_file()


def forget():
    with suppress(OSError):
        PRINT.unlink()


def need(seconds):
    """The likeness asked for in a phrase of this length."""
    if seconds <= NEED[0][0]:
        return NEED[0][1]
    for (a, low), (b, high) in zip(NEED, NEED[1:]):
        if seconds <= b:
            return low + (high - low) * (seconds - a) / (b - a)
    return NEED[-1][1]


class Owner:
    def __init__(self, cfg):
        self.cfg, self.model, self.kept, self.stamp = cfg, None, None, None
        self.score, self.wanted = None, None     # of the last phrase, for the settings page
        self.taken, self.odd, self.why = None, 0, ""         # a lesson: the voiceprints so far
        self.learned = False                     # the last lesson was read to its end
        self.lock = threading.Lock()
        if self.on:
            with suppress(Exception):            # loaded before the first phrase, not on its time
                self.embed(self._np().zeros(RATE, dtype="float32"))

    @staticmethod
    def _np():
        from .engine import libs
        return libs()[0]

    @property
    def on(self):
        return self.cfg["owner"] and known()

    def embed(self, samples):
        """The voiceprint of a phrase: a vector of length 1."""
        from . import install
        from .engine import libs
        np, so = libs()
        with self.lock:
            if self.model is None:
                self.model = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(
                    model=str(MODELS / install.SPEAKER[1].rsplit("/", 1)[-1]), num_threads=self.cfg["threads"]))
            s = self.model.create_stream()
            s.accept_waveform(RATE, samples)
            s.input_finished()
            v = np.array(self.model.compute(s), dtype="float32")
        return v / max(float(np.linalg.norm(v)), 1e-9)

    def _owner(self):
        stamp = PRINT.stat().st_mtime_ns
        if stamp != self.stamp:
            self.kept = self._np().array(json.loads(PRINT.read_text(encoding="utf-8"))["print"], dtype="float32")
            self.stamp = stamp
        return self.kept

    def mine(self, samples, what="command"):
        """Whether the owner said it. Everybody passes when the setting is off, and when the check itself fails: a
        damaged file must not make it deaf."""
        if not self.on or samples is None:
            return True
        try:
            self.wanted = need(len(samples) / RATE) + (STRICTER if what == "yes" else -LOOSER if what in ("stop", "no", "wake") else 0)
            self.score = float(self.embed(samples) @ self._owner())
        except Exception as e:
            self.score = None
            print(f"owner's voice: {e!r}", file=sys.stderr, flush=True)
            return True
        return self.score >= self.wanted

    # ── the lesson ──
    @property
    def learning(self):
        return self.taken is not None

    def begin(self):
        self.embed(self._np().zeros(RATE, dtype="float32"))       # the model is there and works, or it is said now
        self.taken, self.odd, self.why, self.learned = [], 0, "", False

    def cancel(self):
        self.taken, self.why = None, ""

    def lesson(self):
        """What the user is to read now; None when nothing is learned."""
        taken = self.taken
        if taken is None:
            return None
        lines = LINES[language()]
        return {"n": len(taken), "of": len(lines), "line": lines[min(len(taken), len(lines) - 1)], "why": self.why}

    def learn(self, parts):
        """One line read by the user, as the pieces between its pauses. True: it was the last one, the voice is known now. why: what was wrong with it."""
        np = self._np()
        samples = np.concatenate(parts)
        if len(samples) < SHORTEST * RATE:
            self.why = "short"
            return False
        v = self.embed(samples)
        if self.taken and float(v @ np.mean(self.taken, 0)) / float(np.linalg.norm(np.mean(self.taken, 0))) < ALIKE:
            self.why, self.odd = "other", self.odd + 1
            if self.odd > 1:                     # twice unlike: the first line was the wrong one
                self.taken, self.odd = [v], 0
            return False
        self.taken.append(v)
        self.why, self.odd = "", 0
        if len(self.taken) < len(LINES[language()]):
            return False
        mean = np.mean(self.taken, 0)
        mean /= np.linalg.norm(mean)
        HOME.mkdir(parents=True, exist_ok=True)
        tmp = PRINT.with_suffix(".tmp")
        tmp.write_text(json.dumps({"made": time.strftime("%Y-%m-%d"), "print": [round(float(x), 6) for x in mean]}), encoding="utf-8")
        with suppress(OSError):
            os.chmod(tmp, 0o600)
        os.replace(tmp, PRINT)
        self.cfg.update(save({"owner": True}))
        self.score, self.learned, self.taken = None, True, None
        return True

"""Recognition and speech, on the CPU. Loaded once in the voice process and kept warm.

Measured on a Ryzen 9 7900 (2026-12-23): 4 s of speech are recognized in 0.17 s, a short sentence is spoken after
~0.55 s, listening costs 0.6 % of one core. More than 4 threads are not faster, and the video memory stays the
language model's.
"""
import base64
import io
import subprocess
import sys
import threading
import time
import wave
from contextlib import suppress

from . import LIB, MODELS
from .install import ASR, SPEECH, recognizer, speech
from .languages import LANGS, UNSPOKEN, chosen, of_text, pack

RATE = 16000
LOOK_EVERY = 25                          # blocks of 20 ms: a phrase being said is recognized so far every 0.5 s


def libs():
    """numpy, sherpa_onnx from the voice's own folder."""
    if str(LIB) not in sys.path:
        sys.path.insert(0, str(LIB))
    import numpy
    import sherpa_onnx
    return numpy, sherpa_onnx


class Ear:
    """Audio in, phrases out. feed() takes 16 kHz float frames and returns what happened in them."""

    def __init__(self, cfg):
        self.np, so = libs()
        self.lang = chosen(cfg)
        self.asr = self._recognizer(so, cfg)
        self.took = 0.0                               # seconds the last phrase took
        v = so.VadModelConfig()
        v.silero_vad.model = str(MODELS / "silero_vad.onnx")
        v.silero_vad.threshold = 0.35                 # 0.5 missed one-word commands said over the voice
        v.silero_vad.min_silence_duration = 0.25      # recognized during the pause; talk.py waits for its end
        v.silero_vad.min_speech_duration = 0.15
        v.silero_vad.max_speech_duration = 25
        v.sample_rate = RATE
        self.vad = so.VoiceActivityDetector(v, 60)
        self.rest = self.np.zeros(0, dtype=self.np.float32)
        self.kept, self.count = [], 0                 # the last KEEP blocks of the words' signal; blocks fed so far
        self.talking = False
        # the words of a phrase while it is said (look): recognized so far in a thread of their own, the final
        # recognition of the phrase does not wait for them
        self.phrase = 0                               # the number of the phrase being said
        self.began = 0                                # the block it began at
        self.next_look = 0
        self.looking = False
        self.seen = None                              # (phrase, words) of the last look, given out by feed()
        self.lock = threading.Lock()
        self.hear(self.np.zeros(RATE, dtype=self.np.float32))       # the first run is slower: not on the user's time

    def _recognizer(self, so, cfg):
        kind = recognizer(cfg, self.lang)
        d, make = MODELS / ASR[kind][0], so.OfflineRecognizer
        args = {"tokens": str(d / "tokens.txt"), "num_threads": cfg["threads"]}
        if kind == "sense":
            make = make.from_sense_voice
            args.update(model=str(d / "model.int8.onnx"), language=self.lang, use_itn=True)
        elif kind == "qwen":
            make = make.from_qwen3_asr
            args.update(conv_frontend=str(d / "conv_frontend.onnx"), encoder=str(d / "encoder.int8.onnx"),
                        decoder=str(d / "decoder.int8.onnx"), tokenizer=str(d / "tokenizer"))
            del args["tokens"]
        else:
            make, small = make.from_transducer, ".int8" if kind == "parakeet" else ""
            args.update(encoder=str(d / "encoder.int8.onnx"), decoder=str(d / f"decoder{small}.onnx"),
                        joiner=str(d / f"joiner{small}.onnx"), model_type="nemo_transducer")
        if cfg["device"] != "cpu":
            with suppress(Exception):
                return make(**args, provider=cfg["device"])
        return make(**args)

    def hear(self, samples):
        began = time.monotonic()
        s = self.asr.create_stream()
        if len(LANGS[self.lang]) > 2:
            s.set_option("language", LANGS[self.lang][2])
        s.accept_waveform(RATE, samples)
        self.asr.decode_stream(s)
        self.took = time.monotonic() - began
        return s.result.text.strip()

    KEEP = 1600                                       # blocks of 320 samples: 32 s

    def _part(self, start, length):
        """The words' signal of a detected phrase, a little wider: the detector's own signal misses the edges."""
        first = self.count - len(self.kept)
        a, b = max(first, (start - RATE // 4) // 320), (start + length + RATE // 10) // 320 + 1
        got = self.kept[a - first:max(a, b) - first]
        return self.np.concatenate(got) if got else self.np.zeros(320, dtype=self.np.float32)

    def feed(self, frame, clear=None):
        """frame: where speech is looked for; clear: the same 20 ms as they are recognized (audio.Mic.read).
        -> [("start",), ("words", what is said so far), ("text", words, seconds of speech, the speech itself)]"""
        out = []
        self.kept.append(frame if clear is None else clear)
        self.count += 1
        del self.kept[:-self.KEEP]
        self.rest = self.np.concatenate((self.rest, frame))
        while len(self.rest) >= 512:
            self.vad.accept_waveform(self.rest[:512])
            self.rest = self.rest[512:]
            now = self.vad.is_speech_detected()
            if now and not self.talking:
                out.append(("start",))
                with self.lock:
                    self.phrase += 1
                self.began = max(0, self.count - 1 - (RATE // 4 + 512) // 320)    # the detector starts a little late
                self.next_look = self.count + LOOK_EVERY
            self.talking = now
            while not self.vad.empty():
                start, length = self.vad.front.start, len(self.vad.front.samples)
                self.vad.pop()
                part = self._part(start, length)
                with self.lock:                       # a look still on its way is of a phrase that is over
                    self.seen, done = None, self.phrase
                out.append(("text", self.hear(part), length / RATE, part[RATE // 4:][:length]))
                with self.lock:
                    if self.phrase == done:
                        self.seen = None
        if self.talking and self.count >= self.next_look and not self.looking:
            self._look()
        with self.lock:
            seen, self.seen = self.seen, None
        if seen and seen[0] == self.phrase and self.talking:
            out.append(("words", seen[1]))
        return out

    def _look(self):
        """What is said so far in this phrase, recognized in a thread of its own (feed gives it out). The next look
        waits at least twice as long as this one took: it never takes the computer from the final recognition."""
        first = self.count - len(self.kept)
        got = self.kept[max(0, self.began - first):]
        if not got:
            return
        samples, phrase = self.np.concatenate(got), self.phrase
        self.looking = True

        def run():
            began = time.monotonic()
            words = ""
            with suppress(Exception):
                s = self.asr.create_stream()
                if len(LANGS[self.lang]) > 2:
                    s.set_option("language", LANGS[self.lang][2])
                s.accept_waveform(RATE, samples)
                self.asr.decode_stream(s)
                words = s.result.text.strip()
            took = time.monotonic() - began
            with self.lock:
                if words and phrase == self.phrase:
                    self.seen = (phrase, words)
            self.next_look = self.count + max(LOOK_EVERY, int(2 * took * RATE / 320))
            self.looking = False
        threading.Thread(target=run, daemon=True).start()

    def reset(self):
        self.vad.reset()
        self.rest, self.kept, self.count, self.talking = self.rest[:0], [], 0, False
        with self.lock:
            self.phrase, self.seen = self.phrase + 1, None


class Supertonic:
    def __init__(self, cfg):
        self.np, self.so = libs()
        d = MODELS / SPEECH[speech(cfg)][0]
        c = self.so.OfflineTtsConfig()
        c.model.num_threads = cfg["threads"]
        s = c.model.supertonic
        for k in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder"):
            setattr(s, k, str(d / f"{k}.int8.onnx"))
        s.tts_json, s.unicode_indexer, s.voice_style = (str(d / f) for f in ("tts.json", "unicode_indexer.bin", "voice.bin"))
        self.tts = self.so.OfflineTts(c)
        self.lock = threading.Lock()

    def say(self, text, cfg):
        """(samples, rate)"""
        g = self.so.GenerationConfig()
        g.sid, g.speed, g.num_steps = max(0, cfg["voice"]), cfg["speed"], cfg["steps"]
        g.extra = {"lang": of_text(text, chosen(cfg))}
        with self.lock:
            a = self.tts.generate(text, g)
        return self.np.array(a.samples, dtype=self.np.float32), a.sample_rate


class WindowsVoice:
    """The voice built into Windows, through a PowerShell child kept running: no download, sounds plainer."""

    SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$names = @{}; foreach ($v in $s.GetInstalledVoices()) { if ($v.Enabled) { $c = $v.VoiceInfo.Culture.TwoLetterISOLanguageName; if (-not $names[$c]) { $names[$c] = $v.VoiceInfo.Name } } }
while ($null -ne ($line = [Console]::In.ReadLine())) {
  try {
    $a = $line.Split('|'); $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($a[2]))
    if (-not $names[$a[0]]) { throw 'no voice' }
    $s.SelectVoice($names[$a[0]])
    $s.Rate = [int]$a[1]; $m = New-Object IO.MemoryStream
    $s.SetOutputToWaveStream($m); $s.Speak($text); $s.SetOutputToNull()
    [Console]::Out.WriteLine([Convert]::ToBase64String($m.ToArray()))
  } catch { [Console]::Out.WriteLine('') }
}"""

    def __init__(self, cfg):
        self.np, _ = libs()
        self.proc, self.lock = None, threading.Lock()

    def say(self, text, cfg):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self.proc = subprocess.Popen(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                     base64.b64encode(self.SCRIPT.encode("utf-16-le")).decode()],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            rate = max(-5, min(8, round((cfg["speed"] - 1) * 10)))
            line = f"{of_text(text, chosen(cfg))}|{rate}|{base64.b64encode(text.encode()).decode()}\n"
            self.proc.stdin.write(line.encode("ascii"))
            self.proc.stdin.flush()
            data = base64.b64decode(self.proc.stdout.readline().strip())
        if not data:
            raise RuntimeError("no voice for this language is installed in Windows")
        with wave.open(io.BytesIO(data)) as w:
            pcm = self.np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(self.np.float32) / 32768
            return pcm, w.getframerate()


def trim(np, x, rate, text):
    """Supertonic puts about half a second of silence on each side of a phrase: over a second between two sentences.
    What is left: a short pause, shorter after a comma. Soft first and last sounds stay (the margins)."""
    w = max(1, rate // 100)
    n = len(x) // w
    if not n:
        return x
    loud = np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(axis=1))
    on = np.flatnonzero(loud > max(loud.max() * 0.01, 1e-4))
    if not len(on):
        return x
    pause = 0.12 if text.rstrip()[-1:] in ",;:—、，،" else 0.28
    start, end, rest = max(0, int(on[0]) * w - rate // 25), (int(on[-1]) + 1) * w, int(rate * pause)
    tail = x[end:end + rest]
    return np.concatenate([x[start:end], tail, np.zeros(rest - len(tail), dtype=x.dtype)])


class Mouth:
    """The chosen voice; the Windows one steps in when the other fails."""

    KEEP = 60                            # short phrases that are said again and again ("one second"): made once

    def __init__(self, cfg, warm=True):
        self.made, self.ready = {}, {}
        if not warm:
            return
        with suppress(Exception):
            self.say(pack(chosen(cfg))["say"]["wait"], cfg)      # warmed up before the first answer

    def _get(self, kind, cfg):
        if kind not in self.made:
            self.made[kind] = kind(cfg)
        return self.made[kind]

    def say(self, text, cfg):
        key = (text, cfg["voice"], cfg["speed"], cfg["steps"], chosen(cfg))
        if key in self.ready:
            return self.ready[key]
        got = self._say(text, cfg)
        if len(text) <= 45 and len(self.ready) < self.KEEP:
            self.ready[key] = got
        return got

    def _say(self, text, cfg):
        kinds = [Supertonic] + ([WindowsVoice] if sys.platform == "win32" else [])
        if of_text(text, chosen(cfg)) in UNSPOKEN:
            kinds.remove(Supertonic)
        elif cfg["voice"] < 0:
            kinds.reverse()
        if not kinds:
            raise RuntimeError("there is no voice for this language")
        for i, kind in enumerate(kinds):
            try:
                samples, rate = self._get(kind, cfg).say(text, cfg)
                if len(samples) and rate:
                    return trim(libs()[0], samples, rate, text), rate
                raise RuntimeError("no sound")
            except Exception:
                if i == len(kinds) - 1:
                    raise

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
import wave
from contextlib import suppress

from . import LIB, MODELS
from .install import ASR, TTS
from .text import cyrillic

RATE = 16000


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
        d = MODELS / ASR
        self.asr = self._recognizer(so, d, cfg)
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
        self.hear(self.np.zeros(RATE, dtype=self.np.float32))       # the first run is slower: not on the user's time

    @staticmethod
    def _recognizer(so, d, cfg):
        args = {"encoder": str(d / "encoder.int8.onnx"), "decoder": str(d / "decoder.onnx"),
                "joiner": str(d / "joiner.onnx"), "tokens": str(d / "tokens.txt"), "num_threads": cfg["threads"],
                "model_type": "nemo_transducer"}
        if cfg["device"] != "cpu":
            with suppress(Exception):
                return so.OfflineRecognizer.from_transducer(**args, provider=cfg["device"])
        return so.OfflineRecognizer.from_transducer(**args)

    def hear(self, samples):
        s = self.asr.create_stream()
        s.accept_waveform(RATE, samples)
        self.asr.decode_stream(s)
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
        -> [("start",), ("text", words, seconds of speech)]"""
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
            self.talking = now
            while not self.vad.empty():
                start, length = self.vad.front.start, len(self.vad.front.samples)
                self.vad.pop()
                out.append(("text", self.hear(self._part(start, length)), length / RATE))
        return out

    def reset(self):
        self.vad.reset()
        self.rest, self.kept, self.count, self.talking = self.rest[:0], [], 0, False


class Supertonic:
    def __init__(self, cfg):
        self.np, self.so = libs()
        d = MODELS / TTS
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
        g.extra = {"lang": "ru" if cyrillic(text) else "en"}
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
    if ($names[$a[0]]) { $s.SelectVoice($names[$a[0]]) }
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
            line = f"{'ru' if cyrillic(text) else 'en'}|{rate}|{base64.b64encode(text.encode()).decode()}\n"
            self.proc.stdin.write(line.encode("ascii"))
            self.proc.stdin.flush()
            data = base64.b64decode(self.proc.stdout.readline().strip())
        if not data:
            raise RuntimeError("the Windows voice did not answer")
        with wave.open(io.BytesIO(data)) as w:
            pcm = self.np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(self.np.float32) / 32768
            return pcm, w.getframerate()


class Mouth:
    """The chosen voice; the Windows one steps in when the other fails."""

    KEEP = 60                            # short phrases that are said again and again ("one second"): made once

    def __init__(self, cfg):
        self.made, self.ready = {}, {}
        with suppress(Exception):
            self.say("Да.", cfg)         # warmed up before the first answer

    def _get(self, kind, cfg):
        if kind not in self.made:
            self.made[kind] = kind(cfg)
        return self.made[kind]

    def say(self, text, cfg):
        key = (text, cfg["voice"], cfg["speed"], cfg["steps"])
        if key in self.ready:
            return self.ready[key]
        got = self._say(text, cfg)
        if len(text) <= 45 and len(self.ready) < self.KEEP:
            self.ready[key] = got
        return got

    def _say(self, text, cfg):
        kinds = [Supertonic] + ([WindowsVoice] if sys.platform == "win32" else [])
        if cfg["voice"] < 0:
            kinds.reverse()
        for i, kind in enumerate(kinds):
            try:
                samples, rate = self._get(kind, cfg).say(text, cfg)
                if len(samples) and rate:
                    return samples, rate
                raise RuntimeError("no sound")
            except Exception:
                if i == len(kinds) - 1:
                    raise

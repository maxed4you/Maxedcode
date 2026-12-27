"""Microphone and speakers. The microphone's signal is cleaned of the program's own voice, so it can be interrupted
without headphones. Twice, from exactly what goes to the speakers: WebRTC's canceller removes nearly all of it and
tells when somebody else speaks, but damages short words said over the voice; echo.py leaves a little echo and keeps
the words, so they are recognized from it. (45 one-phrase tests in a simulated room: 38 understood, WebRTC alone 29.)
"""
import collections
import queue
import sys
import threading
import time
from contextlib import suppress

from .echo import Canceller
from .engine import RATE, libs

OUT_RATE = 44100
BLOCK = 320                              # 20 ms at 16 kHz
IDLE_CLOSE = 8                           # seconds of silence before the speakers' stream is closed


_COM = threading.local()


def _sd():
    libs()
    if sys.platform == "win32" and not getattr(_COM, "on", False):
        import ctypes
        ctypes.windll.ole32.CoInitializeEx(None, 0)       # WASAPI opens a stream only in a thread prepared for COM
        _COM.on = True
    import sounddevice
    return sounddevice


def devices():
    """{"in": [names], "out": [names]} of the system's main sound API."""
    sd = _sd()
    api = _api(sd)
    out = {"in": [], "out": []}
    for d in sd.query_devices():
        if d["hostapi"] == api:
            for side, key in (("in", "max_input_channels"), ("out", "max_output_channels")):
                if d[key] > 0 and d["name"] not in out[side]:
                    out[side].append(d["name"])
    return out


def _api(sd):
    """WASAPI on Windows (short delays), the default one elsewhere."""
    if sys.platform == "win32":
        for i, a in enumerate(sd.query_hostapis()):
            if a["name"] == "Windows WASAPI":
                return i
    return sd.default.hostapi


def pick(sd, wanted, side):
    """The device whose name contains `wanted`, else the default one of the API. (index, extra settings)"""
    api = _api(sd)
    key = f"max_{side}put_channels"
    index = sd.query_hostapis(api)[f"default_{side}put_device"]
    if wanted:
        for i, d in enumerate(sd.query_devices()):
            if d["hostapi"] == api and d[key] > 0 and wanted.lower() in d["name"].lower():
                index = i
                break
    if index < 0:
        raise RuntimeError("no microphone" if side == "in" else "no speakers")
    extra = sd.WasapiSettings(auto_convert=True) if sd.query_hostapis(api)["name"] == "Windows WASAPI" else None
    return index, extra


def resample(np, x, rate, to):
    if rate == to or not len(x):
        return x
    n = max(2, round(len(x) * to / rate))
    spec, new = np.fft.rfft(x), np.zeros(n // 2 + 1, dtype=np.complex128)
    k = min(len(spec), len(new))
    new[:k] = spec[:k]
    return (np.fft.irfft(new, n) * (n / len(x))).astype(np.float32)


class Speaker:
    """Plays clips one after another; each block it plays also goes to the echo canceller."""

    def __init__(self, cfg):
        self.np, _ = libs()
        self.cfg, self.lock = cfg, threading.Lock()
        self.clips = collections.deque()             # [samples at OUT_RATE, the same at 16 kHz, text, position]
        self.ref = collections.deque()               # what was played, for the canceller
        self.ref_len = 0
        self.gain = self.target = 1.0
        self.held = False                            # paused: the clips wait where they are
        self.stream, self.quiet_at = None, 0.0
        self.recent = collections.deque(maxlen=6)    # (when, text): what the microphone may still hear
        self.stream_lock = threading.Lock()

    def play(self, samples, rate, text=""):
        np = self.np
        samples = samples * float(self.cfg["volume"])
        clip = [resample(np, samples, rate, OUT_RATE), resample(np, samples, rate, RATE), text, 0]
        with self.lock:
            self.clips.append(clip)
        self._open()

    def _open(self):
        with self.stream_lock:
            if self.stream is not None and self.stream.active:
                return
            self._shut()
            sd = _sd()

            def start(**how):
                self.stream = sd.OutputStream(samplerate=OUT_RATE, channels=1, dtype="float32", callback=self._fill, **how)
                self.stream.start()
            try:
                index, extra = pick(sd, self.cfg["speaker"], "out")
                start(device=index, extra_settings=extra, latency="low")
            except Exception:            # headphones that just went away, a busy device: the system's own choice
                self._shut()
                start()

    def _shut(self):
        if self.stream is not None:
            with suppress(Exception):
                self.stream.close(ignore_errors=True)
        self.stream = None

    def _fill(self, out, frames, _time, _status):
        np, buf, at = self.np, out[:, 0], 0
        buf.fill(0)
        heard = np.zeros(round(frames * RATE / OUT_RATE) + 1, dtype=np.float32)
        with self.lock:
            while at < frames and self.clips and not (self.held and self.gain < 0.01):
                clip = self.clips[0]
                pos = clip[3]
                part = clip[0][pos:pos + frames - at]
                if pos == 0 and clip[2]:
                    self.recent.append((time.monotonic(), clip[2]))
                buf[at:at + len(part)] = part
                a, b = round(pos * RATE / OUT_RATE), round(at * RATE / OUT_RATE)
                low = clip[1][a:a + round(len(part) * RATE / OUT_RATE)][:len(heard) - b]
                heard[b:b + len(low)] = low
                at += len(part)
                clip[3] = pos + len(part)
                if clip[3] >= len(clip[0]):
                    self.clips.popleft()
            ramp = np.linspace(self.gain, self.gain + (self.target - self.gain) * 0.5, frames, dtype=np.float32)
            self.gain = float(ramp[-1]) if frames else self.gain
            buf *= ramp
            if at:
                self.quiet_at = time.monotonic()
            heard = heard[:round(frames * RATE / OUT_RATE)] * self.gain
            self.ref.append(heard)
            self.ref_len += len(heard)
            while self.ref_len > RATE // 10 and len(self.ref) > 1:   # never far behind the microphone
                self.ref_len -= len(self.ref.popleft())

    def take(self, n):
        """n samples of what was just played (silence when nothing was)."""
        out = self.np.zeros(n, dtype=self.np.float32)
        at = 0
        with self.lock:
            while at < n and self.ref:
                part = self.ref.popleft()
                self.ref_len -= len(part)
                fit = part[:n - at]
                out[at:at + len(fit)] = fit
                at += len(fit)
                if len(part) > len(fit):
                    rest = part[len(fit):]
                    self.ref.appendleft(rest)
                    self.ref_len += len(rest)
        return out

    @property
    def active(self):
        return bool(self.clips)

    def saying(self, within=1.5):
        """What the microphone may be hearing from the speakers now: the clip being played and the last ones."""
        now = time.monotonic()
        with self.lock:
            if not self.clips and now - self.quiet_at > within:
                return ""
            return " ".join(t for at, t in self.recent if now - at < 30)

    def duck(self, on, hold=False):
        """Quieter while somebody talks over it; hold: silent, to go on from the same place."""
        self.held = on and hold
        self.target = 0.0 if self.held else 0.2 if on else 1.0

    def stop(self):
        with self.lock:
            self.clips.clear()
        self.held, self.target = False, 1.0

    def tick(self):
        """Closes the stream after a while of silence: an open one keeps Bluetooth headphones and the PC awake."""
        if self.stream is not None and not self.clips and time.monotonic() - self.quiet_at > IDLE_CLOSE:
            with self.stream_lock:
                if not self.clips:
                    self._shut()

    def close(self):
        self.stop()
        with self.stream_lock:
            self._shut()


class Mic:
    """Frames of clean 16 kHz audio. A device that disappears is looked for again."""

    def __init__(self, cfg, speaker):
        self.np, _ = libs()
        self.cfg, self.speaker = cfg, speaker
        self.q = queue.Queue(maxsize=3000)           # a minute: recognition of a long phrase never loses sound
        self.stream, self.last, self.error = None, 0.0, ""
        self.sound_at = 0.0                          # when it last gave anything but digital silence
        self.gave_sound = False                      # it gave some since it was opened: then silence is no fault
        self.level = 0.0
        self.clean = None
        with suppress(ImportError):          # not here (install.OPTIONAL: no build, no compiler): echo.py does it
            from pywebrtc_audio import AudioProcessor
            self.clean = AudioProcessor(sample_rate=RATE, echo_cancellation=True)
        self.clear = Canceller(self.np)

    def open(self):
        self.close()
        sd = _sd()
        try:
            index, extra = pick(sd, self.cfg["mic"], "in")
            self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK, device=index,
                                         extra_settings=extra, callback=self._take, latency="low")
            self.stream.start()
            self.error = ""
        except Exception as e:
            self.error = str(e)
            self.stream = None
        self.last = self.sound_at = time.monotonic()
        self.gave_sound = False

    def _take(self, data, frames, _time, _status):
        self.last = time.monotonic()
        if abs(data).max() > 5e-5:                   # a live microphone is never this quiet: one step of 16 bits is 3e-5
            self.sound_at, self.error, self.gave_sound = self.last, "", True
        elif not self.gave_sound and self.last - self.sound_at > 10:
            # a muted headset, a virtual device: said, not switched by itself. Only when it never gave a sound since it
            # was opened: a microphone with the system's noise suppression (Windows Studio Effects, Voice Focus) gives
            # exact zeros between phrases, and the voice showed "No microphone" while it heard fine
            self.error = "the microphone gives only silence"
        with suppress(queue.Full):
            self.q.put_nowait((data[:, 0].copy(), self.speaker.take(frames)))

    def read(self, timeout=0.1):
        """The next 20 ms without the echo: (to find speech in, to recognize), None when there is none."""
        try:
            near, far = self.q.get(timeout=timeout)
        except queue.Empty:
            if self.stream is not None and time.monotonic() - self.last > 4 or \
                    self.stream is None and time.monotonic() - self.last > 5:
                self._again()
            return None
        clear = self.clear.process(near, far)
        # where speech is looked for: WebRTC's canceller, else the own one with its suppressor of the echo left
        x = self.clean.process(near, far) if self.clean else self.clear.speech()
        self.level = max(float(self.np.sqrt((x * x).mean())), self.level * 0.85)
        return x, clear

    def _again(self):
        """Unplugged, or the default changed: PortAudio only sees new devices after a restart, which also ends the
        speakers' stream, so not in the middle of a sentence."""
        if self.speaker.active:
            return
        self.close()
        self.speaker.close()
        sd = _sd()
        with suppress(Exception):
            sd._terminate()
            sd._initialize()
        self.open()

    def close(self):
        if self.stream is not None:
            with suppress(Exception):
                self.stream.close(ignore_errors=True)
        self.stream = None
        with suppress(queue.Empty):
            while True:
                self.q.get_nowait()


def chime(np, kind):
    """Short soft signals: called / done listening / error. (samples, rate)"""
    notes = {"wake": (660, 990), "sleep": (740, 494), "error": (330, 262), "ok": (880,)}[kind]
    parts = []
    for f in notes:
        t = np.arange(int(OUT_RATE * 0.09)) / OUT_RATE
        env = np.minimum(1, t / 0.008) * np.exp(-t * 22)
        parts.append(0.16 * np.sin(2 * np.pi * f * t) * env)
    return np.concatenate(parts).astype(np.float32), OUT_RATE

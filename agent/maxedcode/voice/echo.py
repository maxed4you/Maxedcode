"""Takes the program's own voice out of the microphone's signal.

A frequency-domain Kalman filter (partitioned, overlap-save): it learns how the room turns what is played into what
the microphone hears and subtracts that. In a simulated room it takes 25-32 dB off once it has heard a sentence or
two (it keeps what it learned from answer to answer). What it gives is what is recognized: no suppressor behind it,
so a short "stop" said over the voice stays whole (text.is_echo knows the echo left in it by its words).

speech() gives the same 20 ms with what is left of the echo suppressed too: that is where speech is looked for when
WebRTC's canceller is not there (audio.Mic). Without it the echo that is left made the voice hear itself: it went
quieter for its own words (talked over) and took them for a new phrase. The suppressor estimates the echo that is
left from the filter's own estimate (the leak: how much of it gets through, learned the way Speex does, from how the
two change together, which a person's speech hardly moves) and takes out of each frequency only that: a person
talking over the voice is louder there and passes, so interrupting it still works.
"""
BLOCK = 320                              # 20 ms at 16 kHz
PARTS = 18                               # 360 ms of delay and reverberation
OVER = 2.5                               # the echo left is taken out this much more strongly than it is estimated
FLOOR = 0.03                             # nothing is taken out below this (-30 dB): no holes in a person's speech


class Canceller:
    def __init__(self, np):
        self.np = np
        self.reset()

    def reset(self):
        np = self.np
        bins = BLOCK + 1
        self.x = np.zeros((PARTS, bins), dtype=np.complex64)          # spectra of what was played, newest first
        self.w = np.zeros((PARTS, bins), dtype=np.complex64)          # the room
        self.p = np.full((PARTS, bins), 1.0, dtype=np.float32)        # how unsure the filter is about it
        self.noise = np.full(bins, 1e-3, dtype=np.float32)
        self.last = np.zeros(BLOCK, dtype=np.float32)
        self.quiet = PARTS
        # the suppressor of what is left (speech): the leak and the echo estimate's power, smoothed
        self.mean_e = np.zeros(bins, dtype=np.float32)
        self.mean_y = np.zeros(bins, dtype=np.float32)
        self.pey = self.pyy = 1e-12                                  # a leak of 1 until it has heard something
        self.echo = np.zeros(bins, dtype=np.float32)
        self.for_speech = np.zeros(BLOCK, dtype=np.float32)

    def process(self, near, far):
        """20 ms of the microphone without 20 ms (and the past) of what was played."""
        np = self.np
        self.quiet = self.quiet + 1 if not far.any() else 0
        if self.quiet > PARTS:                       # nothing was played lately: nothing to take out
            self.last = far
            self.for_speech = near
            return near
        self.x = np.roll(self.x, 1, axis=0)
        self.x[0] = np.fft.rfft(np.concatenate((self.last, far)))
        self.last = far
        heard = np.fft.irfft((self.w * self.x).sum(0))[BLOCK:]
        clean = near - heard
        err = np.fft.rfft(np.concatenate((np.zeros(BLOCK), clean)))
        power = np.abs(self.x) ** 2
        self.noise = 0.7 * self.noise + 0.3 * np.abs(err) ** 2
        gain = self.p / ((power * self.p).sum(0) + 2 * self.noise + 1e-6)
        step = np.fft.irfft(gain * np.conj(self.x) * err, axis=1)
        step[:, BLOCK:] = 0
        self.w = (self.w + np.fft.rfft(step, axis=1)).astype(np.complex64)
        self.p = np.maximum((1 - 0.5 * gain * power) * self.p * 0.9994 + 0.0006 * np.abs(self.w) ** 2, 1e-8).astype(np.float32)
        self.for_speech = self._suppress(err, heard)
        # a filter that went wrong must not add sound: then the plain signal is better
        return (clean if (clean ** 2).sum() <= 1.5 * (near ** 2).sum() else near).astype(np.float32)

    def speech(self):
        """The 20 ms process() was last given, with what is left of the echo suppressed too: to find speech in."""
        return self.for_speech

    def _suppress(self, err, heard):
        np = self.np
        e = np.abs(err) ** 2                                         # what is left after the filter, per frequency
        y = np.abs(np.fft.rfft(np.concatenate((np.zeros(BLOCK), heard)))) ** 2     # the echo the filter took out
        # the leak: how much of the echo gets through, from how the two powers change together (Speex's way)
        self.mean_e = 0.9 * self.mean_e + 0.1 * e
        self.mean_y = 0.9 * self.mean_y + 0.1 * y
        eh, yh = e - self.mean_e, y - self.mean_y
        self.pey = 0.95 * self.pey + 0.05 * float((eh * yh).sum())
        self.pyy = 0.95 * self.pyy + 0.05 * float((yh * yh).sum())
        leak = min(1.0, max(0.0, self.pey / max(self.pyy, 1e-12)))
        # the echo left now, held a little (the room still rings after a loud sound)
        self.echo = np.maximum(leak * y, 0.6 * self.echo).astype(np.float32)
        gain = np.clip(1 - OVER * self.echo / (e + 1e-12), FLOOR, 1)
        return np.fft.irfft(gain * err)[BLOCK:].astype(np.float32)

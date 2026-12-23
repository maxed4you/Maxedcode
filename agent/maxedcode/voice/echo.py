"""Takes the program's own voice out of the microphone's signal.

A frequency-domain Kalman filter (partitioned, overlap-save): it learns how the room turns what is played into what
the microphone hears and subtracts that. Unlike WebRTC's canceller it has no suppressor behind it: some echo is left
(text.is_echo knows it by its words), but a short "stop" said over the voice stays whole. Measured 2026-12-23 on a
simulated room: WebRTC lost or garbled most one-word commands said over the voice (tests/test_voice.py has the check).
"""
BLOCK = 320                              # 20 ms at 16 kHz
PARTS = 18                               # 360 ms of delay and reverberation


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

    def process(self, near, far):
        """20 ms of the microphone without 20 ms (and the past) of what was played."""
        np = self.np
        self.quiet = self.quiet + 1 if not far.any() else 0
        if self.quiet > PARTS:                       # nothing was played lately: nothing to take out
            self.last = far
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
        # a filter that went wrong must not add sound: then the plain signal is better
        return (clean if (clean ** 2).sum() <= 1.5 * (near ** 2).sum() else near).astype(np.float32)

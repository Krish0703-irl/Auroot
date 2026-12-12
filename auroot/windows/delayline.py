"""A per-headphone buffer that delays audio by a set time and absorbs clock drift.

The capture side writes blocks as they arrive; the headphone's output callback reads
blocks. The buffer holds `delay + cushion` of audio. Each device runs on its own clock, so
the fill level slowly wanders; when it strays more than 10 ms, single frames are dropped
or repeated, a correction too small to hear. Changing the delay takes effect at once.
"""
import threading

import numpy as np


class DelayLine:
    def __init__(self, rate=48000, channels=2, delay_ms=0, cushion_ms=40, capacity_s=2.0):
        self.rate, self.channels = rate, channels
        self.cushion = int(rate * cushion_ms / 1000)
        self.tolerance = int(rate * 0.010)
        self.buf = np.zeros((int(rate * capacity_s), channels), dtype=np.float32)
        self.read_pos = 0
        self.fill = 0
        self.primed = False      # False until `target` frames are buffered
        self.lock = threading.Lock()
        self.underruns = 0
        self.corrections = 0
        self.target = self.cushion
        self.set_delay(delay_ms)

    @property
    def delay_ms(self):
        return round((self.target - self.cushion) * 1000 / self.rate)

    def set_delay(self, delay_ms):
        size = len(self.buf)
        with self.lock:
            new = min(size - self.rate // 10, self.cushion + int(self.rate * max(0, delay_ms) / 1000))
            diff, self.target = new - self.target, new
            if not self.primed:
                return
            if diff > 0:   # insert silence in front of what is buffered
                diff = min(diff, size - self.fill)
                start = (self.read_pos - diff) % size
                self._zero(start, diff)
                self.read_pos, self.fill = start, self.fill + diff
            elif diff < 0:  # skip ahead
                skip = min(-diff, self.fill)
                self.read_pos = (self.read_pos + skip) % size
                self.fill -= skip

    def _zero(self, start, n):
        size = len(self.buf)
        first = min(n, size - start)
        self.buf[start:start + first] = 0
        self.buf[:n - first] = 0

    def write(self, block):
        n = len(block)
        size = len(self.buf)
        with self.lock:
            if self.fill + n > size:  # overflow: forget the oldest audio
                drop = self.fill + n - size
                self.read_pos = (self.read_pos + drop) % size
                self.fill -= drop
            start = (self.read_pos + self.fill) % size
            first = min(n, size - start)
            self.buf[start:start + first] = block[:first]
            self.buf[:n - first] = block[first:]
            self.fill += n

    def read(self, n):
        out = np.zeros((n, self.channels), dtype=np.float32)
        size = len(self.buf)
        with self.lock:
            if not self.primed:
                if self.fill < self.target:
                    return out          # still filling up to the delay
                self.primed = True
            take, stretch = n, False
            if self.fill < n:           # ran dry: play what is left, then refill
                self.underruns += 1
                self.primed = False
                take = self.fill
            else:
                error = self.fill - self.target
                if error > self.tolerance:
                    # Far off (e.g. a stream that started late): jump straight back.
                    # Slightly off (clock drift): a few frames per block, inaudible.
                    step = error if error > 5 * self.tolerance else max(1, n // 100)
                    skip = min(error - self.tolerance, step, self.fill - n)
                    self.read_pos = (self.read_pos + skip) % size
                    self.fill -= skip
                    self.corrections += 1
                elif error < -self.tolerance and n > 1:
                    take = n - min(max(1, n // 100), -error - self.tolerance, n - 1)
                    stretch = True
                    self.corrections += 1
            first = min(take, size - self.read_pos)
            out[:first] = self.buf[self.read_pos:self.read_pos + first]
            out[first:take] = self.buf[:take - first]
            if stretch:
                out[take:] = out[take - 1]
            self.read_pos = (self.read_pos + take) % size
            self.fill -= take
        return out

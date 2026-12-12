"""Audio routing on Windows: VB-CABLE capture -> one delayed WASAPI output per headphone.

Windows only (sounddevice / PortAudio). The capture callback copies each block into every
headphone's DelayLine; each headphone's output callback reads from its own line.
"""
import time

import sounddevice as sd

from .delayline import DelayLine

RATE, CHANNELS, BLOCK = 48000, 2, 480   # 10 ms blocks
ALIVE_S = 1.0                            # a stream is "alive" if it ran this recently


def _wasapi_settings():
    try:
        return sd.WasapiSettings(auto_convert=True)  # let Windows convert sample rates
    except TypeError:
        return sd.WasapiSettings()


def _wasapi():
    for i, api in enumerate(sd.query_hostapis()):
        if "WASAPI" in api["name"]:
            return i
    raise RuntimeError("WASAPI audio is not available")


def find_device(name, direction):
    """PortAudio index of the WASAPI device called `name` ('input' or 'output')."""
    api = _wasapi()
    candidates = [(i, d) for i, d in enumerate(sd.query_devices())
                  if d["hostapi"] == api and d[f"max_{direction}_channels"] > 0]
    for i, d in candidates:
        if d["name"] == name:
            return i
    for i, d in candidates:
        if name in d["name"] or d["name"] in name:
            return i
    return None


class Output:
    def __init__(self, device_name, delay_ms):
        index = find_device(device_name, "output")
        if index is None:
            raise LookupError(f"output not found: {device_name}")
        self.device_name = device_name
        self.line = DelayLine(RATE, CHANNELS, delay_ms)
        self.last_callback = 0.0
        self.started = time.monotonic()
        self.stream = sd.OutputStream(device=index, samplerate=RATE, channels=CHANNELS,
                                      dtype="float32", blocksize=BLOCK, latency="low",
                                      callback=self._callback,
                                      extra_settings=_wasapi_settings())
        self.stream.start()

    def _callback(self, outdata, frames, _time, _status):
        outdata[:] = self.line.read(frames)
        self.last_callback = time.monotonic()

    @property
    def delay_ms(self):
        return self.line.delay_ms

    def alive(self):
        return self.stream.active and time.monotonic() - self.last_callback < ALIVE_S

    def close(self):
        try:
            self.stream.abort()
            self.stream.close()
        except Exception:
            pass


class Router:
    def __init__(self, log=print):
        self.log = log
        self.outputs = {}     # sink name -> Output
        self.input = None
        self.input_name = None
        self.last_input = 0.0

    # --- capture -----------------------------------------------------------
    def start_input(self, device_name):
        index = find_device(device_name, "input")
        if index is None:
            raise LookupError(f"capture device not found: {device_name}")
        self.input_name = device_name
        self.input = sd.InputStream(device=index, samplerate=RATE, channels=CHANNELS,
                                    dtype="float32", blocksize=BLOCK, latency="low",
                                    callback=self._on_input, extra_settings=_wasapi_settings())
        self.input.start()
        self.log(f"capturing from {sd.query_devices(index)['name']}")

    def _on_input(self, indata, _frames, _time, _status):
        block = indata.copy()
        for out in list(self.outputs.values()):
            out.line.write(block)
        self.last_input = time.monotonic()

    def input_alive(self):
        return (self.input is not None and self.input.active
                and time.monotonic() - self.last_input < ALIVE_S)

    def restart_input(self):
        self._close_input()
        self.start_input(self.input_name)

    def _close_input(self):
        if self.input is not None:
            try:
                self.input.abort()
                self.input.close()
            except Exception:
                pass
            self.input = None

    # --- outputs -------------------------------------------------------------
    def add(self, name, device_name, delay_ms):
        try:
            out = Output(device_name, delay_ms)
        except LookupError:
            # A newly connected device: PortAudio only sees it after a rescan, which
            # briefly restarts the other streams.
            self.rescan()
            out = Output(device_name, delay_ms)
        self.outputs[name] = out
        return out

    def remove(self, name):
        out = self.outputs.pop(name, None)
        if out:
            out.close()

    def set_delay(self, name, delay_ms):
        if name in self.outputs:
            self.outputs[name].line.set_delay(delay_ms)

    def rescan(self):
        self.log("rescanning audio devices")
        keep = {n: (o.device_name, o.delay_ms) for n, o in self.outputs.items()}
        for name in list(self.outputs):
            self.remove(name)
        self._close_input()
        sd._terminate()
        sd._initialize()
        if self.input_name:
            self.start_input(self.input_name)
        for name, (device_name, delay) in keep.items():
            try:
                self.outputs[name] = Output(device_name, delay)
            except Exception as e:  # gone while rescanning; the engine retries
                self.log(f"{device_name}: {e}")

    def close(self):
        for name in list(self.outputs):
            self.remove(name)
        self._close_input()

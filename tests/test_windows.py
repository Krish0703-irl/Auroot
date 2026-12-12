"""Tests for the Windows backend's logic, using fake Windows devices and a fake router.

They run on any OS: no Windows APIs are touched.
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auroot import config as cfgmod  # noqa: E402
from auroot import core  # noqa: E402
from auroot.windows import devices  # noqa: E402
from auroot.windows.delayline import DelayLine  # noqa: E402
from auroot.windows.engine import RESTORE_KEY, WindowsEngine  # noqa: E402

SPEAKERS = {"id": "spk", "name": "Speakers (Realtek(R) Audio)", "interface_name": "Realtek(R) Audio",
            "enumerator": "HDAUDIO", "form_factor": devices.SPEAKERS, "volume": 0.5}
HDMI = {"id": "hdmi", "name": "LG TV (Intel Display Audio)", "enumerator": "INTELAUDIO",
        "form_factor": devices.DIGITAL_DISPLAY}
BT = {"id": "bt", "name": "Headphones (Px7 S2)", "interface_name": "Px7 S2", "enumerator": "BTHENUM",
      "form_factor": devices.HEADPHONES, "volume": 0.8}
BT_HANDSFREE = {"id": "bthf", "name": "Headset (Px7 S2 Hands-Free)", "interface_name": "Px7 S2 Hands-Free",
                "enumerator": "BTHHFENUM", "form_factor": devices.HEADSET}
USB = {"id": "usb", "name": "Headphones (USB-C Earphones)", "interface_name": "USB-C Earphones",
       "enumerator": "USB", "form_factor": devices.HEADPHONES}
JACK = {"id": "jack", "name": "Headphones (Realtek(R) Audio)", "interface_name": "Realtek(R) Audio",
        "enumerator": "HDAUDIO", "form_factor": devices.HEADPHONES}
CABLE = {"id": "cable", "name": "CABLE Input (VB-Audio Virtual Cable)",
         "interface_name": "VB-Audio Virtual Cable", "enumerator": "ROOT", "form_factor": devices.SPEAKERS}
CABLE_OUT = {"id": "cable-out", "name": "CABLE Output (VB-Audio Virtual Cable)", "enumerator": "ROOT"}


class FakeBackend:
    def __init__(self, render, capture=(CABLE_OUT,), default="spk"):
        self.render, self.capture, self.default = list(render), list(capture), default
        self.volumes = {}

    def list_endpoints(self, flow):
        return self.render if flow == 0 else self.capture

    def default_render_id(self):
        return self.default

    def set_default_render(self, endpoint_id):
        self.default = endpoint_id

    def set_volume(self, endpoint_id, fraction):
        self.volumes[endpoint_id] = fraction


class FakeOutput:
    def __init__(self, device_name, delay):
        self.device_name, self.delay_ms, self.ok, self.started = device_name, delay, True, 0.0

    def alive(self):
        return self.ok


class FakeRouter:
    instances = []

    def __init__(self, log):
        self.outputs, self.input_ok, self.closed, self.input_name = {}, True, False, None
        FakeRouter.instances.append(self)

    def start_input(self, name):
        self.input_name = name

    def input_alive(self):
        return self.input_ok

    def restart_input(self):
        self.input_ok = True

    def add(self, name, device_name, delay):
        self.outputs[name] = FakeOutput(device_name, delay)

    def remove(self, name):
        self.outputs.pop(name, None)

    def set_delay(self, name, delay):
        self.outputs[name].delay_ms = delay

    def close(self):
        self.closed = True
        self.outputs.clear()


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def make(render, cfg=None, **kw):
    backend = FakeBackend(render, **kw)
    clock = Clock()
    e = WindowsEngine(config=cfg or cfgmod.load("/nonexistent.json", fallbacks=[]),
                      save=lambda c: None, clock=clock, backend=backend,
                      router_factory=FakeRouter)
    e.tick()
    return e, backend, clock


class ClassifyTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(devices.classify(BT), "bluetooth")
        self.assertEqual(devices.classify(USB), "usb")
        self.assertEqual(devices.classify(JACK), "jack")

    def test_never_speakers_hdmi_handsfree_or_cable(self):
        for ep in (SPEAKERS, HDMI, BT_HANDSFREE, CABLE):
            self.assertIsNone(devices.classify(ep), ep["name"])

    def test_labels_and_latency(self):
        st = devices.WindowsState([BT, USB, JACK, SPEAKERS, CABLE])
        self.assertEqual(sorted(s["label"] for s in st.sinks.values()),
                         ["Headphones (audio jack)", "Px7 S2", "USB-C Earphones"])
        self.assertEqual(st.sinks["bt"]["latency"], devices.BLUETOOTH_LATENCY_MS)
        self.assertEqual(st.sinks["bt"]["device_name"], "Headphones (Px7 S2)")
        self.assertAlmostEqual(st.sinks["bt"]["volume"], 0.8)


class DelayLineTests(unittest.TestCase):
    RATE = 1000  # small numbers keep the arithmetic readable: 1 frame = 1 ms

    def feed(self, line, blocks, n=10, start=0):
        for b in range(blocks):
            line.write(np.full((n, 2), start + b + 1, dtype=np.float32))

    def test_delays_by_target(self):
        line = DelayLine(rate=self.RATE, delay_ms=50, cushion_ms=20)
        self.assertEqual(line.target, 70)
        self.feed(line, 6)                       # 60 frames: not enough yet
        self.assertTrue((line.read(10) == 0).all())
        self.feed(line, 2, start=6)              # 80 frames buffered
        self.assertEqual(line.read(10)[0, 0], 1.0)  # first audio comes out, 70+ ms late

    def test_delay_change_is_immediate(self):
        line = DelayLine(rate=self.RATE, delay_ms=0, cushion_ms=20)
        self.feed(line, 3)
        line.read(10)
        before = line.fill
        line.set_delay(100)
        self.assertEqual(line.fill, before + 100)   # silence inserted at once
        line.set_delay(0)
        self.assertEqual(line.fill, before)          # and skipped at once
        self.assertEqual(line.delay_ms, 0)

    def test_drift_is_corrected(self):
        line = DelayLine(rate=48000, delay_ms=0, cushion_ms=40)
        block = np.zeros((480, 2), dtype=np.float32)
        for _ in range(10):
            line.write(block)
        line.read(480)
        for _ in range(300):                  # the input clock runs slightly fast
            line.write(np.zeros((482, 2), dtype=np.float32))
            line.read(480)
        self.assertLess(abs(line.fill - line.target), line.tolerance + 480)
        self.assertGreater(line.corrections, 0)

    def test_slow_input_is_stretched(self):
        line = DelayLine(rate=48000, delay_ms=0, cushion_ms=40)
        for _ in range(4):
            line.write(np.zeros((480, 2), dtype=np.float32))
        line.read(480)
        for _ in range(300):                  # the input clock runs slightly slow
            line.write(np.zeros((478, 2), dtype=np.float32))
            line.read(480)
        self.assertEqual(line.underruns, 0)
        # Settles at the edge of the tolerance band (measured after a read).
        self.assertLessEqual(abs(line.fill - line.target), line.tolerance + 480)

    def test_underrun_refills(self):
        line = DelayLine(rate=self.RATE, delay_ms=0, cushion_ms=20)
        self.feed(line, 2)
        line.read(10)
        line.read(10)
        line.read(10)                          # ran dry
        self.assertEqual(line.underruns, 1)
        self.assertFalse(line.primed)


class EngineTests(unittest.TestCase):
    def setUp(self):
        FakeRouter.instances.clear()

    def test_needs_vb_cable(self):
        e, _, _ = make([BT, SPEAKERS])
        self.assertIsNotNone(e.setup_problem())
        self.assertFalse(e.can_start())
        self.assertFalse(e.start())

    def test_session_routes_and_restores(self):
        e, backend, _ = make([BT, USB, SPEAKERS, CABLE])
        self.assertIsNone(e.setup_problem())
        self.assertTrue(e.start())
        self.assertEqual(backend.default, "cable")
        self.assertEqual(e.config[RESTORE_KEY], "spk")
        router = FakeRouter.instances[-1]
        self.assertEqual(router.input_name, "CABLE Output")
        self.assertEqual(set(router.outputs), {"bt", "usb"})
        self.assertEqual(router.outputs["usb"].delay_ms, devices.BLUETOOTH_LATENCY_MS)
        self.assertEqual(router.outputs["bt"].delay_ms, 0)
        bt = dict(e.state.sinks["bt"], connected=True)
        self.assertEqual(e.status(bt), core.PLAYING)
        self.assertEqual(e.sync_status(), "estimated")
        e.stop()
        self.assertEqual(backend.default, "spk")
        self.assertNotIn(RESTORE_KEY, e.config)
        self.assertTrue(router.closed)

    def test_failing_output_is_repaired(self):
        e, _, clock = make([BT, CABLE])
        e.start()
        router = FakeRouter.instances[-1]
        router.outputs["bt"].ok = False
        clock.t += core.LINK_GRACE_S + 1
        e.tick()
        self.assertEqual(len(e.repairs["bt"]), 1)
        self.assertTrue(router.outputs["bt"].ok)  # reopened

    def test_delay_change_does_not_reopen(self):
        e, _, _ = make([BT, USB, CABLE])
        e.start()
        router = FakeRouter.instances[-1]
        out = router.outputs["usb"]
        e.set_delay("usb", 90)
        self.assertIs(router.outputs["usb"], out)
        self.assertEqual(out.delay_ms, 90)

    def test_deselect_and_disconnect(self):
        e, backend, _ = make([BT, USB, CABLE])
        e.start()
        router = FakeRouter.instances[-1]
        e.set_selected("usb", False)
        self.assertNotIn("usb", router.outputs)
        backend.render = [USB, CABLE]  # Bluetooth headphones switched off
        e.tick()
        self.assertNotIn("bt", router.outputs)
        self.assertEqual(e.status({"key": "bt", "connected": False}), core.WAITING)

    def test_crash_recovery_restores_default(self):
        cfg = cfgmod.load("/nonexistent.json", fallbacks=[])
        cfg[RESTORE_KEY] = "spk"
        _, backend, _ = make([BT, SPEAKERS, CABLE], cfg=cfg, default="cable")
        self.assertEqual(backend.default, "spk")
        self.assertNotIn(RESTORE_KEY, cfg)

    def test_volume(self):
        e, backend, _ = make([BT, CABLE])
        e.set_volume("bt", 0.4)
        self.assertEqual(backend.volumes["bt"], 0.4)

    def test_capabilities(self):
        self.assertTrue(WindowsEngine.CAN_RESTART)
        self.assertFalse(WindowsEngine.CAN_CONNECT or WindowsEngine.CAN_DISCONNECT)


if __name__ == "__main__":
    unittest.main()

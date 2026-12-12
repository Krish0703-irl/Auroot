"""Tests for device detection, sync maths, session state and settings.

They build fake PipeWire graphs, so they need no audio hardware and change nothing:
    python3 -m unittest discover -s tests
"""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")

from auroot import config as cfgmod  # noqa: E402
from auroot import engine as eng  # noqa: E402
from auroot.pipewire import HUB_NAME, PipeWireState, loopback_tag, pretty_label  # noqa: E402

BT, USB, CARD = 10, 11, 12


def device(i, api, bus, name, **extra):
    p = {"device.api": api, "device.bus": bus, "device.name": name, **extra}
    return {"id": i, "type": "PipeWire:Interface:Device", "info": {"props": p, "params": {}}}


def node(i, name, cls, dev=None, desc=None, latency_ms=None, volume=None, **extra):
    p = {"node.name": name, "media.class": cls, **extra}
    if dev is not None:
        p["device.id"] = dev
    if desc:
        p["node.description"] = desc
    params = {}
    if latency_ms is not None:
        params["Latency"] = [{"direction": "Input", "minNs": latency_ms * 1_000_000}]
    if volume is not None:
        params["Props"] = [{"channelVolumes": [volume ** 3, volume ** 3], "mute": False}]
    return {"id": i, "type": "PipeWire:Interface:Node", "info": {"props": p, "params": params}}


def port(i, node_id, direction, monitor=False):
    return {"id": i, "type": "PipeWire:Interface:Port",
            "info": {"props": {"node.id": node_id, "port.direction": direction,
                               "port.monitor": monitor}}}


def link(i, out_port, in_port):
    return {"id": i, "type": "PipeWire:Interface:Link",
            "info": {"output-port-id": out_port, "input-port-id": in_port}}


def graph(extra=()):
    """Bluetooth + USB-C + jack headphones, speakers, HDMI and the Auroot output."""
    return [
        device(BT, "bluez5", "bluetooth", "bluez_card.AA_BB", **{"api.bluez5.address": "AA:BB:CC:DD:EE:01"}),
        device(USB, "alsa", "usb", "alsa_card.usb-Brand_Phones-00"),
        device(CARD, "alsa", "pci", "alsa_card.pci-0000"),
        node(100, "bluez_output.AA:BB:CC:DD:EE:01", "Audio/Sink", BT, "Px7 S2", latency_ms=180, volume=0.5),
        node(101, "bluez_output_internal.AA_BB.1", "Audio/Sink/Internal", BT, **{"api.bluez5.codec": "sbc"}),
        node(102, "alsa_output.usb-Brand_Phones-00.analog-stereo", "Audio/Sink", USB,
             "Brand Phones Analog Stereo", latency_ms=0),
        node(103, "alsa_output.pci.HiFi__Headphones__sink", "Audio/Sink", CARD, "Headphones"),
        node(104, "alsa_output.pci.HiFi__Speaker__sink", "Audio/Sink", CARD, "Speaker",
             **{"device.profile.name": "HiFi: Speaker: sink"}),
        node(105, "alsa_output.pci.HiFi__HDMI1__sink", "Audio/Sink", CARD, "HDMI 1",
             **{"device.profile.name": "HiFi: HDMI1: sink"}),
        node(200, HUB_NAME, "Audio/Sink"),
        *extra,
    ]


class FakeProc:
    def __init__(self, *cmd, **kw):
        self.cmd, self.returncode, self.terminated = cmd, None, False
        self.pid = 4242
        self.stdin = io.StringIO()

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.terminate()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make_engine(objs_fn, cfg=None, default_id=104):
    clock = Clock()
    e = eng.Engine(config=cfg or cfgmod.load("/nonexistent/auroot.json"),
                   save=lambda c: None,
                   state_factory=lambda objs=None, default_id_=None, **kw:
                   PipeWireState(objs=objs_fn() if objs is None else objs, default_id=default_id),
                   clock=clock)
    return e, clock


class PatchedProcesses(unittest.TestCase):
    def setUp(self):
        self.commands, self.spawned = [], []
        self._run, self._spawn = eng.run, eng.spawn
        self.configured = None  # what `pw-metadata 0 default.configured.audio.sink` reports

        def fake_run(*cmd, **kw):
            self.commands.append(cmd)
            if cmd[:2] == ("pw-metadata", "0") and len(cmd) == 3 and self.configured:
                return (f"update: id:0 key:'{cmd[2]}' value:'{{\"name\":\"{self.configured}\"}}' "
                        "type:'Spa:String:JSON'")
            return ""
        eng.run = fake_run

        def fake_spawn(*cmd, **kw):
            p = FakeProc(*cmd)
            self.spawned.append(p)
            return p
        eng.spawn = fake_spawn

    def tearDown(self):
        eng.run, eng.spawn = self._run, self._spawn


class DetectionTests(unittest.TestCase):
    def test_finds_headphones_and_skips_speakers_and_hdmi(self):
        st = PipeWireState(objs=graph(), default_id=104)
        kinds = {s["kind"] for s in st.sinks.values()}
        self.assertEqual(kinds, {"bluetooth", "usb", "jack"})
        names = set(st.sinks)
        self.assertNotIn("alsa_output.pci.HiFi__Speaker__sink", names)
        self.assertNotIn("alsa_output.pci.HiFi__HDMI1__sink", names)
        self.assertEqual(st.hub_id, 200)

    def test_device_details(self):
        st = PipeWireState(objs=graph(), default_id=104)
        bt = st.sinks["bluez_output.AA:BB:CC:DD:EE:01"]
        self.assertEqual((bt["key"], bt["latency"], bt["codec"]), ("AA:BB:CC:DD:EE:01", 180, "sbc"))
        self.assertAlmostEqual(bt["volume"], 0.5, places=3)
        usb = st.sinks["alsa_output.usb-Brand_Phones-00.analog-stereo"]
        self.assertEqual((usb["label"], usb["key"]), ("Brand Phones", "alsa_card.usb-Brand_Phones-00"))
        jack = st.sinks["alsa_output.pci.HiFi__Headphones__sink"]
        self.assertEqual((jack["label"], jack["key"]), ("Headphones (audio jack)", "headphone-jack"))

    def test_jack_on_cards_without_ucm(self):
        card = device(CARD, "alsa", "pci", "card")
        card["info"]["params"]["Route"] = [
            {"device": 4, "direction": "Output", "name": "analog-output-headphones"}]
        objs = [card, node(1, "alsa_output.pci.analog-stereo", "Audio/Sink", CARD, "Analog",
                           **{"card.profile.device": 4})]
        self.assertEqual(len(PipeWireState(objs=objs).sinks), 1)
        card["info"]["params"]["Route"][0]["name"] = "analog-output-speaker"
        self.assertEqual(len(PipeWireState(objs=objs).sinks), 0)

    def test_helpers(self):
        self.assertEqual(loopback_tag({"key": "AA:BB", "id": 3}), "AA_BB")
        self.assertEqual(pretty_label("Brand Phones Analog Stereo"), "Brand Phones")
        self.assertEqual(pretty_label("Analog Stereo"), "Analog Stereo")


class SyncTests(PatchedProcesses):
    def test_auto_sync_holds_faster_devices_back(self):
        e, _ = make_engine(graph)
        e.tick()
        d = e.delays()
        self.assertEqual(d["bluez_output.AA:BB:CC:DD:EE:01"], 0)
        self.assertEqual(d["alsa_output.usb-Brand_Phones-00.analog-stereo"], 180)

    def test_delay_is_capped(self):
        objs = lambda: graph()[:3] + [node(100, "bluez_output.AA:BB:CC:DD:EE:01", "Audio/Sink", BT,
                                           "Slow", latency_ms=900),
                                      node(102, "alsa_output.usb-x", "Audio/Sink", USB, "Fast")]
        e, _ = make_engine(objs)
        e.tick()
        self.assertEqual(e.delays()["alsa_output.usb-x"], eng.MAX_DELAY_MS)

    def test_manual_delay_keeps_others_and_turns_auto_off(self):
        e, _ = make_engine(graph)
        e.tick()
        e.set_delay("headphone-jack", 40)
        self.assertFalse(e.config["auto"])
        self.assertEqual(e.config["delays"]["headphone-jack"], 40)
        self.assertEqual(e.config["delays"]["alsa_card.usb-Brand_Phones-00"], 180)
        self.assertEqual(e.delays()["alsa_output.pci.HiFi__Headphones__sink"], 40)

    def test_deselected_devices_are_left_out(self):
        e, _ = make_engine(graph)
        e.tick()
        e.set_selected("AA:BB:CC:DD:EE:01", False)
        self.assertNotIn("bluez_output.AA:BB:CC:DD:EE:01", e.delays())
        # Without the slow Bluetooth device the wired ones need no delay.
        self.assertEqual(set(e.delays().values()), {0})


class SessionTests(PatchedProcesses):
    def wire(self, extra):
        """Graph where the USB loopback output (node 300) is linked to the USB headphones."""
        return graph(extra + [
            node(300, "output.bt-multi-alsa_card_usb_Brand_Phones_00", "Stream/Output/Audio"),
            port(1, 300, "out"), port(2, 102, "in"), link(9, 1, 2)])

    def test_nothing_changes_before_start(self):
        e, _ = make_engine(graph)
        e.tick()
        e.tick()
        self.assertFalse(e.active)
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.commands, [])

    def test_cannot_start_without_selection(self):
        e, _ = make_engine(graph)
        e.tick()
        for key in list(e.connected()):
            e.set_selected(key, False)
        self.assertFalse(e.start())
        self.assertFalse(e.active)

    def test_start_routes_selected_devices_and_stop_restores(self):
        e, _ = make_engine(graph)
        self.assertTrue(e.start())
        self.assertEqual(self.spawned[0].cmd[0], "pw-cli")
        loopbacks = [p.cmd for p in self.spawned if p.cmd[0] == "pw-loopback"]
        self.assertEqual(len(loopbacks), 3)
        self.assertIn(("wpctl", "set-default", "200"), self.commands)
        e.stop()
        self.assertTrue(all(p.terminated for p in self.spawned))
        # Nothing was chosen before, so the choice is handed back to the system.
        self.assertEqual(self.commands[-1], ("pw-metadata", "-d", "0", "default.configured.audio.sink"))
        self.assertFalse(e.active)

    def test_stop_restores_the_users_chosen_output(self):
        self.configured = "alsa_output.usb-Brand_Phones-00.analog-stereo"
        e, _ = make_engine(graph)
        e.start()
        e.stop()
        self.assertEqual(self.commands[-1], (
            "pw-metadata", "0", "default.configured.audio.sink",
            '{"name": "alsa_output.usb-Brand_Phones-00.analog-stereo"}', "Spa:String:JSON"))

    def test_leftover_auroot_default_is_cleared(self):
        self.configured = HUB_NAME
        e, _ = make_engine(lambda: graph()[:-1])   # Auroot's output no longer exists
        e.tick()
        self.assertIn(("pw-metadata", "-d", "0", "default.configured.audio.sink"), self.commands)
        e.start()
        self.assertIsNone(e.prev_configured)       # never "restore" Auroot itself

    def test_session_keeps_bluetooth_links_alive(self):
        e, _ = make_engine(graph)
        e.start()
        hub = self.spawned[0].stdin.getvalue()
        self.assertIn("node.always-process=true", hub)
        self.assertIn("session.suspend-timeout-seconds=0", hub)
        loop = next(p.cmd for p in self.spawned if p.cmd[0] == "pw-loopback")
        self.assertNotIn("node.passive=true", " ".join(loop))

    def test_playing_only_when_linked(self):
        linked = [False]
        e, clock = make_engine(lambda: self.wire([]) if linked[0] else graph())
        e.start()
        usb = dict(e.state.sinks["alsa_output.usb-Brand_Phones-00.analog-stereo"], connected=True)
        self.assertEqual(e.status(usb), eng.CONNECTING)
        linked[0] = True
        e.tick()
        self.assertEqual(e.status(usb), eng.PLAYING)
        self.assertEqual(e.status(dict(usb, key="other", connected=False)), eng.WAITING)

    def test_repairs_and_failing_state(self):
        e, clock = make_engine(graph)
        e.start()
        usb = dict(e.state.sinks["alsa_output.usb-Brand_Phones-00.analog-stereo"], connected=True)
        for n in range(1, 4):
            clock.t += eng.LINK_GRACE_S + 1   # still not linked -> repaired
            e.tick()
            self.assertEqual(len(e.repairs[usb["key"]]), n)
        self.assertEqual(e.status(usb), eng.FAILING)
        clock.t += eng.RETRY_WINDOW_S + eng.LINK_GRACE_S
        self.assertEqual(e.status(usb), eng.CONNECTING)

    def test_recreated_device_output_is_relinked(self):
        objs = [graph()]
        e, _ = make_engine(lambda: objs[0])
        e.start()
        before = len(self.spawned)
        g = graph()
        for o in g:
            if o["id"] == 102:
                o["id"] = 150  # device reconnected with a new node id
        objs[0] = g
        e.tick()
        self.assertEqual(len(self.spawned), before + 1)

    def test_stray_app_streams_are_moved(self):
        app = node(400, "Chrome", "Stream/Output/Audio")
        e, _ = make_engine(lambda: graph([app, port(5, 400, "out"), port(6, 100, "in"),
                                          link(10, 5, 6)]))
        e.start()
        self.assertIn(("pw-metadata", "400", "target.object", HUB_NAME), self.commands)
        e.stop()
        self.assertIn(("pw-metadata", "-d", "400", "target.object"), self.commands)

    def test_session_tracks_its_devices(self):
        e, _ = make_engine(graph)
        e.start()
        self.assertIn("AA:BB:CC:DD:EE:01", e.session_keys)
        e.stop()
        e.config["known"]["remembered"] = {"label": "Old", "kind": "bluetooth", "address": ""}
        e.start()
        self.assertNotIn("remembered", e.session_keys)

    def test_sync_status(self):
        e, _ = make_engine(graph)
        self.assertIsNone(e.sync_status())
        e.start()
        self.assertEqual(e.sync_status(), "syncing")
        e.set_auto(False)
        self.assertEqual(e.sync_status(), "manual")


class DeviceListTests(PatchedProcesses):
    def test_remembers_and_lists_disconnected(self):
        present = [True]
        e, _ = make_engine(lambda: graph() if present[0] else graph()[:3])
        e.tick()
        present[0] = False
        e.tick()
        rows = {r["key"]: r for r in e.devices()}
        self.assertFalse(rows["AA:BB:CC:DD:EE:01"]["connected"])
        e.forget("AA:BB:CC:DD:EE:01")
        self.assertNotIn("AA:BB:CC:DD:EE:01", {r["key"] for r in e.devices()})

    def test_same_names_are_told_apart(self):
        twin = device(13, "bluez5", "bluetooth", "b2", **{"api.bluez5.address": "AA:BB:CC:DD:EE:02"})
        e, _ = make_engine(lambda: graph([twin, node(106, "bluez_output.AA:BB:CC:DD:EE:02",
                                                     "Audio/Sink", 13, "Px7 S2")]))
        e.tick()
        titles = sorted(r["title"] for r in e.devices() if r["kind"] == "bluetooth")
        self.assertEqual(titles, ["Px7 S2 ·EE:01", "Px7 S2 ·EE:02"])

    def test_restart_only_for_bluetooth(self):
        e, _ = make_engine(graph)
        e.tick()
        self.assertFalse(e.restart_device("alsa_card.usb-Brand_Phones-00"))


class ConfigTests(unittest.TestCase):
    def test_defaults_and_bad_values(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.json")
            with open(path, "w") as f:
                json.dump({"auto": False, "delays": [], "known": "x"}, f)
            cfg = cfgmod.load(path)
            self.assertFalse(cfg["auto"])
            self.assertEqual((cfg["delays"], cfg["known"], cfg["theme"]), ({}, {}, "light"))

    def test_corrupt_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.json")
            with open(path, "w") as f:
                f.write("{not json")
            self.assertTrue(cfgmod.load(path)["auto"])

    def test_settings_carry_over_from_old_name(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.path.join(d, "auditree.json")
            with open(old, "w") as f:
                json.dump({"auto": False, "delays": {"x": 120}}, f)
            cfg = cfgmod.load(os.path.join(d, "auroot.json"), fallbacks=[old])
            self.assertEqual((cfg["auto"], cfg["delays"]), (False, {"x": 120}))

    def test_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.json")
            cfg = cfgmod.load(path)
            cfg["delays"]["x"] = 25
            cfgmod.save(cfg, path)
            self.assertEqual(cfgmod.load(path)["delays"], {"x": 25})


if __name__ == "__main__":
    unittest.main()

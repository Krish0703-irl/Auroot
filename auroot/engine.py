"""The audio engine: everything that changes the PipeWire graph lives here.

A listening session works like this:
  * a virtual output "Auroot" (a null sink owned by a pw-cli child) becomes the default,
  * each selected headphone gets a pw-loopback that copies the Auroot output to it with
    its own delay, so faster devices wait for the slowest one,
  * every tick re-reads the graph and repairs whatever went missing.
Outside a session nothing is changed; the engine only watches which headphones exist.
"""
import json
import re
import subprocess
import time

from gi.repository import GLib

from . import config as cfgmod
from .core import (CONNECTING, FAILING, FAILING_AFTER, LINK_GRACE_S, MAX_DELAY_MS,  # noqa: F401
                   PLAYING, RECONNECTING, RETRY_WINDOW_S, STANDBY, WAITING, BaseEngine)
from .pipewire import (HUB_NAME, LOOPBACK_PREFIX, PipeWireState, loopback_tag, run, spawn)


class Loopback:
    def __init__(self, proc, delay, sink_id, started):
        self.proc, self.delay, self.sink_id, self.started = proc, delay, sink_id, started


class Engine(BaseEngine):
    """Linux engine: PipeWire virtual output plus one pw-loopback per headphone."""
    CAN_CONNECT = CAN_DISCONNECT = CAN_RESTART = True

    def __init__(self, config=None, save=cfgmod.save, state_factory=PipeWireState,
                 clock=time.monotonic):
        super().__init__(config, save, clock)
        self._state_factory = state_factory
        self.state = state_factory(objs=[], default_id=None)
        self.hub = None
        self.prev_default = None
        self.prev_configured = None   # the default output the user had chosen, if any
        self.checked_leftover = False
        self.loopbacks = {}   # sink name -> Loopback
        self.moved = set()    # app stream ids redirected to Auroot

    # --- device actions ----------------------------------------------------
    @staticmethod
    def set_volume(sink_id, fraction):
        run("wpctl", "set-volume", str(sink_id), f"{max(0.0, min(1.0, fraction)):.2f}")

    def restart_device(self, key, done=None):
        """Turn a Bluetooth device's audio off and on again to unstick a silent link."""
        sink = self.connected().get(key)
        if not sink or sink["kind"] != "bluetooth" or sink["profile"] in (None, 0):
            return False
        dev, profile = str(sink["device_id"]), str(sink["profile"])
        self.log(f"restart audio: {sink['label']} device {dev} profile {profile} -> 0 -> {profile}")
        run("wpctl", "set-profile", dev, "0")

        def back_on():
            run("wpctl", "set-profile", dev, profile)
            self.tick()
            if done:
                done()
            return False
        GLib.timeout_add(1500, back_on)
        return True

    def disconnect_device(self, address):
        if address:
            self.log(f"bluetoothctl disconnect {address}")
            spawn("bluetoothctl", "disconnect", address)

    def connect_device(self, address):
        if address:
            self.log(f"bluetoothctl connect {address}")
            spawn("bluetoothctl", "connect", address)

    # --- session ---------------------------------------------------------
    def start(self):
        if self.active:
            return True
        self.state = self._state_factory()
        if not self.can_start():
            return False
        st = self.state
        self.prev_default = st.default_id if st.default_id != st.hub_id else None
        configured = self.configured_sink()
        self.prev_configured = configured if configured != HUB_NAME else None
        self.remove_old_links(st)
        self.start_hub()
        self.active = True
        self.repairs.clear()
        self.session_keys.clear()
        self.log(f"session started; previous default output id {self.prev_default}")
        self.tick()
        return True

    def stop(self):
        for lb in self.loopbacks.values():
            lb.proc.terminate()
        self.loopbacks.clear()
        for stream in self.moved:  # let apps fall back to the normal output
            run("pw-metadata", "-d", str(stream), "target.object")
        self.moved.clear()
        if self.hub and self.hub.poll() is None:
            self.hub.terminate()
            try:
                self.hub.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.hub.kill()
        self.hub = None
        if self.active:
            # Put back exactly what was chosen before (or nothing), so the system goes on
            # picking outputs as usual: new headphones take over, speakers otherwise.
            self.set_configured_sink(self.prev_configured)
            self.log(f"session stopped; default output choice restored to "
                     f"{self.prev_configured or 'automatic'}")
        self.active = False

    # --- the system's chosen default output ----------------------------------
    CONFIGURED_KEY = "default.configured.audio.sink"

    @classmethod
    def configured_sink(cls):
        """The default output the user chose (WirePlumber remembers it), or None."""
        out = run("pw-metadata", "0", cls.CONFIGURED_KEY)
        match = re.search(r"value:'(.*?)' type:", out)
        if match:
            try:
                return json.loads(match.group(1)).get("name")
            except (ValueError, AttributeError):
                pass
        return None

    @classmethod
    def set_configured_sink(cls, name):
        if name:
            run("pw-metadata", "0", cls.CONFIGURED_KEY, json.dumps({"name": name}),
                "Spa:String:JSON")
        else:
            run("pw-metadata", "-d", "0", cls.CONFIGURED_KEY)

    def clear_leftover_default(self, st):
        """An earlier session that didn't end cleanly may have left Auroot as the chosen
        default; with Auroot gone that pins sound to a fallback. Hand the choice back."""
        self.checked_leftover = True
        if st.hub_id is None and self.configured_sink() == HUB_NAME:
            self.set_configured_sink(None)
            self.log("cleared a default output left by an earlier session")

    def start_hub(self):
        # pw-cli owns the virtual output; it disappears as soon as pw-cli exits.
        self.hub = spawn("pw-cli", stdin=subprocess.PIPE, text=True)
        self.hub.stdin.write(
            "create-node adapter { factory.name=support.null-audio-sink "
            f"node.name={HUB_NAME} node.description=\"Auroot\" "
            "media.class=Audio/Sink audio.position=[FL FR] monitor.channel-volumes=true "
            "priority.session=3000 priority.driver=3000 object.linger=false "
            # Keep running while silent: if the chain idles, Bluetooth headphones drop
            # their audio link and some don't play again when it is re-opened.
            "node.always-process=true session.suspend-timeout-seconds=0 }\n")
        self.hub.stdin.flush()
        self.log(f"virtual output {HUB_NAME} requested (pw-cli pid {self.hub.pid})")

    @staticmethod
    def remove_old_links(st):
        """Drop direct sink-monitor -> sink links left by very old versions."""
        ids = {s["id"] for s in st.sinks.values()}
        monitors = {p for p, n, d, m in st.ports if n in ids and d == "out" and m}
        inputs = {p for p, n, d, m in st.ports if n in ids and d == "in"}
        for lid, o, i in st.links:
            if o in monitors and i in inputs:
                run("pw-link", "-d", str(lid))

    def tick(self):
        """Re-read the graph; during a session, repair and update the routing."""
        st = self.state = self._state_factory()
        self.remember(st)
        if not self.active:
            if not self.checked_leftover:
                self.clear_leftover_default(st)
            return
        if self.hub is None or self.hub.poll() is not None:
            self.log("virtual output process exited; starting it again")
            self.start_hub()
        if st.hub_id is not None and st.default_id != st.hub_id:
            run("wpctl", "set-default", str(st.hub_id))
        self.session_keys.update(s["key"] for s in self.selected_sinks())
        want = self.delays(st.sinks) if st.hub_id is not None else {}
        if st.hub_id is not None:
            self.move_streams(st)

        now = self._clock()
        for name, lb in list(self.loopbacks.items()):
            sink = st.sinks.get(name)
            # Restart when the delay changed, the process died, the device's output was
            # recreated (common right after connecting), or it is still not linked.
            reason = None
            if name not in want:
                reason = "device removed or deselected"
            elif want[name] != lb.delay:
                reason = f"delay {lb.delay} -> {want[name]} ms"
            elif lb.proc.poll() is not None:
                reason = f"loopback process exited ({lb.proc.returncode})"
            elif sink["id"] != lb.sink_id:
                reason = f"device output recreated ({lb.sink_id} -> {sink['id']})"
            elif now - lb.started > LINK_GRACE_S and not self.linked(st, sink):
                reason = f"loopback not linked after {LINK_GRACE_S}s"
            if reason:
                lb.proc.terminate()
                del self.loopbacks[name]
                self.log(f"{name}: {reason}")
                if sink and name in want and not reason.startswith("delay"):
                    self.repairs.setdefault(sink["key"], []).append(now)
        for name, delay in want.items():
            if name not in self.loopbacks:
                sink = st.sinks[name]
                self.loopbacks[name] = Loopback(self.start_loopback(sink, delay), delay,
                                                sink["id"], now)
                self.log(f"{name}: loopback started, delay {delay} ms")

    def move_streams(self, st):
        """Send apps that are playing straight to one headphone to every headphone."""
        ids = {s["id"] for s in st.sinks.values()}
        port_node = st.port_nodes()
        for _, o, i in st.links:
            stream = port_node.get(o)
            if stream in st.streams and port_node.get(i) in ids and stream not in self.moved:
                run("pw-metadata", str(stream), "target.object", HUB_NAME)
                self.moved.add(stream)
                self.log(f"moved app stream {stream} to Auroot")

    @staticmethod
    def linked(st, sink):
        """True if this device's loopback output is actually connected to the device."""
        out_id = st.node_ids.get(f"output.{LOOPBACK_PREFIX}{loopback_tag(sink)}")
        if out_id is None:
            return False
        port_node = st.port_nodes()
        return any(port_node.get(o) == out_id and port_node.get(i) == sink["id"]
                   for _, o, i in st.links)

    @staticmethod
    def start_loopback(sink, delay_ms):
        tag = loopback_tag(sink)
        return spawn(
            "pw-loopback", "-n", f"{LOOPBACK_PREFIX}{tag}", "-d", f"{delay_ms / 1000:.3f}",
            "-C", HUB_NAME, "-P", sink["name"],
            "-i", "stream.capture.sink=true node.dont-reconnect=true "
                  f"node.description=\"Auroot in ({sink['label']})\"",
            "-o", "node.dont-reconnect=true "
                  f"node.description=\"Auroot out ({sink['label']})\"",
        )

    def status(self, device):
        """What a device is really doing. PLAYING only when its audio path is linked."""
        if not self.active or not self.is_selected(device["key"]):
            return STANDBY
        if not device.get("connected"):
            return WAITING
        sink = self.state.sinks.get(device["name"])
        lb = self.loopbacks.get(device["name"])
        if (sink and lb and lb.proc.poll() is None and self.state.hub_id is not None
                and self.linked(self.state, sink)):
            return PLAYING
        repairs = self.recent_repairs(device["key"])
        if repairs >= FAILING_AFTER:
            return FAILING
        return RECONNECTING if repairs else CONNECTING


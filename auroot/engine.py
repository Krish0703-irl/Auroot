"""The audio engine: everything that changes the PipeWire graph lives here.

A listening session works like this:
  * a virtual output "Auroot" (a null sink owned by a pw-cli child) becomes the default,
  * each selected headphone gets a pw-loopback that copies the Auroot output to it with
    its own delay, so faster devices wait for the slowest one,
  * every tick re-reads the graph and repairs whatever went missing.
Outside a session nothing is changed; the engine only watches which headphones exist.
"""
import collections
import subprocess
import time

from gi.repository import GLib

from . import config as cfgmod
from .pipewire import (HUB_NAME, LOOPBACK_PREFIX, PipeWireState, loopback_tag, run, spawn)

MAX_DELAY_MS = 500
LINK_GRACE_S = 4      # how long a new device link may take before it is retried
RETRY_WINDOW_S = 30   # repairs within this window count towards "trying again"
FAILING_AFTER = 3     # this many repairs in the window means a device keeps failing

# Device statuses shown to the user.
STANDBY = "standby"            # not part of a session (or not selected)
CONNECTING = "connecting"      # loopback started, not linked yet
PLAYING = "playing"            # loopback linked to the device: audio is really going out
RECONNECTING = "reconnecting"  # was repaired recently
FAILING = "failing"            # keeps failing; still retrying
WAITING = "waiting"            # selected but currently disconnected


class Loopback:
    def __init__(self, proc, delay, sink_id, started):
        self.proc, self.delay, self.sink_id, self.started = proc, delay, sink_id, started


class Engine:
    def __init__(self, config=None, save=cfgmod.save, state_factory=PipeWireState,
                 clock=time.monotonic):
        self.config = config if config is not None else cfgmod.load()
        self._save = save
        self._state_factory = state_factory
        self._clock = clock
        self.state = state_factory(objs=[], default_id=None)
        self.active = False
        self.hub = None
        self.prev_default = None
        self.loopbacks = {}   # sink name -> Loopback
        self.repairs = {}     # device key -> [times]
        self.moved = set()    # app stream ids redirected to Auroot
        self.session_keys = set()  # devices that have been part of the current session
        self.diagnostics = collections.deque(maxlen=300)

    # --- bookkeeping -----------------------------------------------------
    def log(self, message):
        self.diagnostics.append(time.strftime("%H:%M:%S ") + message)

    def save(self):
        self._save(self.config)

    def remember(self, st):
        known = self.config["known"]
        changed = False
        for s in st.sinks.values():
            entry = {"label": s["label"], "kind": s["kind"], "address": s["address"]}
            if known.get(s["key"]) != entry:
                if s["key"] not in known:
                    self.log(f"new device {s['label']} ({s['kind']}, {s['name']})")
                known[s["key"]] = entry
                changed = True
        if changed:
            self.save()

    def is_selected(self, key):
        return key not in self.config["deselected"]

    def connected(self):
        """Connected headphones, by device key."""
        return {s["key"]: s for s in self.state.sinks.values()}

    def selected_sinks(self):
        return [s for s in self.state.sinks.values() if self.is_selected(s["key"])]

    def can_start(self):
        return bool(self.selected_sinks())

    def devices(self):
        """Every headphone to show: connected ones first, then remembered ones."""
        live = self.connected()
        rows = []
        for key, s in live.items():
            rows.append(dict(s, connected=True))
        for key, k in self.config["known"].items():
            if key not in live:
                rows.append({"key": key, "label": k.get("label", key), "kind": k.get("kind", ""),
                             "address": k.get("address", ""), "connected": False,
                             "latency": 0, "codec": "", "volume": 1.0, "muted": False})
        labels = collections.Counter(r["label"] for r in rows)
        for r in rows:
            r["title"] = r["label"]
            if labels[r["label"]] > 1 and r["address"]:
                r["title"] = f"{r['label']} ·{r['address'][-5:]}"
        return rows

    # --- user actions ----------------------------------------------------
    def set_selected(self, key, on):
        des = self.config["deselected"]
        if on and key in des:
            des.remove(key)
        elif not on and key not in des:
            des.append(key)
        self.save()
        if self.active:
            self.tick()

    def set_auto(self, on):
        self.config["auto"] = bool(on)
        self.save()
        if self.active:
            self.tick()

    def set_delay(self, key, ms):
        if self.config["auto"]:  # keep the other devices where auto sync put them
            live = self.connected()
            for k, d in self.delays_by_key().items():
                if k in live:
                    self.config["delays"][k] = d
        self.config["delays"][key] = int(max(0, min(MAX_DELAY_MS, ms)))
        self.config["auto"] = False
        self.save()
        if self.active:
            self.tick()

    def delay_for(self, key):
        return self.delays_by_key().get(key, self.config["delays"].get(key, 0))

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

    def forget(self, key):
        for section in ("known", "delays"):
            self.config[section].pop(key, None)
        if key in self.config["deselected"]:
            self.config["deselected"].remove(key)
        self.save()

    # --- session ---------------------------------------------------------
    def start(self):
        if self.active:
            return True
        self.state = self._state_factory()
        if not self.can_start():
            return False
        st = self.state
        self.prev_default = st.default_id if st.default_id != st.hub_id else None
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
            if self.prev_default is not None:
                run("wpctl", "set-default", str(self.prev_default))
            self.log(f"session stopped; restored default output id {self.prev_default}")
        self.active = False

    def start_hub(self):
        # pw-cli owns the virtual output; it disappears as soon as pw-cli exits.
        self.hub = spawn("pw-cli", stdin=subprocess.PIPE, text=True)
        self.hub.stdin.write(
            "create-node adapter { factory.name=support.null-audio-sink "
            f"node.name={HUB_NAME} node.description=\"Auroot\" "
            "media.class=Audio/Sink audio.position=[FL FR] monitor.channel-volumes=true "
            "priority.session=3000 priority.driver=3000 object.linger=false }\n")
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

    def delays(self, sinks=None):
        """Delay in ms for each selected, connected headphone (by node name)."""
        sinks = self.state.sinks if sinks is None else sinks
        active = [s for s in sinks.values() if self.is_selected(s["key"])]
        if self.config["auto"]:
            slowest = max((s["latency"] for s in active), default=0)
            return {s["name"]: min(MAX_DELAY_MS, slowest - s["latency"]) for s in active}
        return {s["name"]: self.config["delays"].get(s["key"], 0) for s in active}

    def delays_by_key(self):
        by_name = self.delays()
        return {s["key"]: by_name[s["name"]] for s in self.state.sinks.values()
                if s["name"] in by_name}

    def tick(self):
        """Re-read the graph; during a session, repair and update the routing."""
        st = self.state = self._state_factory()
        self.remember(st)
        if not self.active:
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
            "-i", "stream.capture.sink=true node.passive=true node.dont-reconnect=true "
                  f"node.description=\"Auroot in ({sink['label']})\"",
            "-o", "node.dont-reconnect=true "
                  f"node.description=\"Auroot out ({sink['label']})\"",
        )

    # --- status for the interface ----------------------------------------
    def recent_repairs(self, key):
        now = self._clock()
        times = [t for t in self.repairs.get(key, []) if now - t < RETRY_WINDOW_S]
        self.repairs[key] = times
        return len(times)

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

    def sync_status(self):
        """'in_sync', 'syncing', 'manual', 'estimated' or None outside a session."""
        if not self.active:
            return None
        if not self.config["auto"]:
            return "manual"
        chosen = self.selected_sinks()
        if any(s["kind"] == "bluetooth" and not s["latency"] for s in chosen):
            return "estimated"
        if chosen and all(self.status(dict(s, connected=True)) == PLAYING for s in chosen):
            return "in_sync"
        return "syncing"

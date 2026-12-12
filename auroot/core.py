"""What every Auroot audio engine shares: settings, selection, sync maths and statuses.

A platform engine (PipeWire on Linux, WASAPI on Windows) subclasses BaseEngine and adds
start(), stop(), tick(), status(), set_volume() and the device actions it supports.
`state.sinks` maps an output name to a headphone dict with at least: id, name, label, kind
("bluetooth" | "usb" | "jack"), key, address, latency (ms), volume (0..1), muted, codec.
"""
import collections
import time

from . import config as cfgmod

MAX_DELAY_MS = 500
LINK_GRACE_S = 4      # how long a new device link may take before it is retried
RETRY_WINDOW_S = 30   # repairs within this window count towards "trying again"
FAILING_AFTER = 3     # this many repairs in the window means a device keeps failing

# Device statuses shown to the user.
STANDBY = "standby"            # not part of a session (or not selected)
CONNECTING = "connecting"      # route started, not delivering audio yet
PLAYING = "playing"            # audio is really going out to the device
RECONNECTING = "reconnecting"  # was repaired recently
FAILING = "failing"            # keeps failing; still retrying
WAITING = "waiting"            # selected but currently disconnected


class EmptyState:
    sinks = {}


class BaseEngine:
    # What this platform can do; the interface hides the rest.
    CAN_CONNECT = False      # connect a remembered Bluetooth headphone
    CAN_DISCONNECT = False   # disconnect a Bluetooth headphone
    CAN_RESTART = False      # restart a Bluetooth headphone's audio link

    def __init__(self, config=None, save=cfgmod.save, clock=time.monotonic):
        self.config = config if config is not None else cfgmod.load()
        self._save = save
        self._clock = clock
        self.state = EmptyState()
        self.active = False
        self.repairs = {}          # device key -> [times]
        self.session_keys = set()  # devices that have been part of the current session
        self.diagnostics = collections.deque(maxlen=300)

    def setup_problem(self):
        """None, or (title, explanation, link label, url) when something must be installed."""
        return None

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

    def forget(self, key):
        for section in ("known", "delays"):
            self.config[section].pop(key, None)
        if key in self.config["deselected"]:
            self.config["deselected"].remove(key)
        self.save()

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

    def recent_repairs(self, key):
        now = self._clock()
        times = [t for t in self.repairs.get(key, []) if now - t < RETRY_WINDOW_S]
        self.repairs[key] = times
        return len(times)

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

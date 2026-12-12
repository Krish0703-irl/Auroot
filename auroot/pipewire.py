"""Read-only view of the PipeWire graph, plus helpers for the processes Auroot starts.

Nothing here changes the audio setup; see engine.py for that.
"""
import ctypes
import json
import signal
import subprocess

# Internal node names are kept from earlier versions so old leftovers are still recognised.
HUB_NAME = "bt_multi_audio"      # the virtual "Auroot" output
LOOPBACK_PREFIX = "bt-multi-"    # one pw-loopback per headphone: input./output.<prefix><tag>

LABEL_SUFFIXES = (" Analog Stereo", " Digital Stereo")


def run(*cmd, timeout=5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def die_with_parent():
    # Child processes get SIGTERM if Auroot dies, so nothing is ever left running.
    ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG


def spawn(*cmd, **kw):
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            preexec_fn=die_with_parent, **kw)


def props(obj):
    return (obj.get("info") or {}).get("props") or {}


def params(obj):
    return (obj.get("info") or {}).get("params") or {}


def loopback_tag(sink):
    return "".join(c if c.isalnum() else "_" for c in sink["key"]) or str(sink["id"])


def pretty_label(raw):
    for suffix in LABEL_SUFFIXES:
        if raw.endswith(suffix) and len(raw) > len(suffix):
            return raw[: -len(suffix)]
    return raw


def is_headphone_jack(node_props, device):
    """True for the built-in card's output only while it plays to the headphone jack."""
    text = " ".join(str(node_props.get(k, "")) for k in
                    ("node.name", "device.profile.name", "device.profile.description")).lower()
    if "headphone" in text or "headset" in text:
        return True
    # Cards without UCM have one output that switches between speaker and jack.
    dev_idx = node_props.get("card.profile.device")
    for route in params(device).get("Route") or []:
        if route.get("device") == dev_idx and route.get("direction") == "Output":
            return "headphone" in str(route.get("name", "")).lower()
    return False


def default_sink_id():
    out = run("wpctl", "inspect", "@DEFAULT_AUDIO_SINK@")
    if out.startswith("id "):
        try:
            return int(out.split(",")[0][3:])
        except ValueError:
            pass
    return None


class PipeWireState:
    """Snapshot of the headphone outputs, the Auroot output and the default output.

    Pass `objs` (parsed pw-dump output) and `default_id` to build one without PipeWire,
    as the tests do.
    """

    def __init__(self, objs=None, default_id=None):
        if objs is None:
            try:
                objs = json.loads(run("pw-dump") or "[]")
            except json.JSONDecodeError:
                objs = []
            default_id = default_sink_id()
        self.default_id = default_id
        device_objs = {o["id"]: o for o in objs if o["type"].endswith(":Device")}
        devices = {i: props(o) for i, o in device_objs.items()}
        self.sinks = {}       # node name -> headphone dict
        self.hub_id = None
        self.ports = []       # (port id, node id, direction, is monitor)
        self.links = []       # (link id, out port, in port)
        self.streams = set()  # app playback stream node ids
        self.node_ids = {}    # node name -> node id
        codecs = {}           # device id -> Bluetooth codec
        for o in objs:
            p = props(o)
            if o["type"].endswith(":Node"):
                self.node_ids[p.get("node.name")] = o["id"]
                if p.get("api.bluez5.codec"):
                    codecs[int(p.get("device.id", -1))] = p["api.bluez5.codec"]
            if (o["type"].endswith(":Node") and p.get("media.class") == "Stream/Output/Audio"
                    and not str(p.get("node.name", "")).startswith("output." + LOOPBACK_PREFIX)):
                self.streams.add(o["id"])
            if o["type"].endswith(":Port"):
                self.ports.append((o["id"], int(p.get("node.id", -1)),
                                   p.get("port.direction"), bool(p.get("port.monitor"))))
            elif o["type"].endswith(":Link"):
                i = o.get("info") or {}
                self.links.append((o["id"], i.get("output-port-id"), i.get("input-port-id")))
            if not o["type"].endswith(":Node") or p.get("media.class") != "Audio/Sink":
                continue
            if p.get("node.name") == HUB_NAME:
                self.hub_id = o["id"]
                continue
            dev_id = int(p.get("device.id", -1))
            dev = devices.get(dev_id, {})
            if dev.get("device.api") == "bluez5":
                kind, key = "bluetooth", dev.get("api.bluez5.address", "")
            elif dev.get("device.api") == "alsa" and dev.get("device.bus") == "usb":
                kind, key = "usb", dev.get("device.name", "")  # USB / USB-C headphones
            elif dev.get("device.api") == "alsa" and is_headphone_jack(p, device_objs[dev_id]):
                kind, key = "jack", "headphone-jack"  # never the speakers or HDMI
            else:
                continue  # built-in speakers, HDMI, ...
            latency_ms = 0
            for lat in params(o).get("Latency") or []:
                if lat.get("direction") == "Input":
                    latency_ms = round(lat.get("minNs", 0) / 1e6)
            volume, muted = 1.0, False
            for pr in params(o).get("Props") or []:
                if pr.get("channelVolumes"):
                    vols = pr["channelVolumes"]
                    volume = (sum(vols) / len(vols)) ** (1 / 3)  # PipeWire stores cubic volume
                    muted = bool(pr.get("mute"))
                    break
            name = p.get("node.name", "")
            active = params(device_objs.get(dev_id, {})).get("Profile") or []
            self.sinks[name] = {
                "device_id": dev_id,
                "profile": active[0].get("index") if active else None,
                "id": o["id"],
                "name": name,
                "label": "Headphones (audio jack)" if kind == "jack" else pretty_label(
                    p.get("node.description") or dev.get("device.description") or name),
                "kind": kind,
                "key": key or name,  # stable id for saved settings
                "address": dev.get("api.bluez5.address", ""),
                "latency": latency_ms,
                "volume": volume,
                "muted": muted,
            }
        for sink in self.sinks.values():
            sink["codec"] = codecs.get(sink["device_id"], "")

    def port_nodes(self):
        return {p: n for p, n, _, _ in self.ports}

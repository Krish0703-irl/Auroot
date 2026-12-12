"""Turn Windows audio endpoints into Auroot headphones. Pure logic, testable anywhere.

An endpoint is a dict read from Core Audio (see wasapi.py):
  id              endpoint id, stable for a device across reconnects
  name            PKEY_Device_FriendlyName, e.g. "Headphones (Px7 S2)"
  interface_name  PKEY_DeviceInterface_FriendlyName, e.g. "Px7 S2"
  enumerator      PKEY_Device_EnumeratorName, e.g. "BTHENUM", "USB", "HDAUDIO"
  form_factor     PKEY_AudioEndpoint_FormFactor (EndpointFormFactor enum)
  volume, muted   endpoint master volume (0..1) and mute
"""

# EndpointFormFactor values.
SPEAKERS, LINE_LEVEL, HEADPHONES, HEADSET, HANDSET = 1, 2, 3, 5, 6
DIGITAL_DISPLAY, SPDIF = 9, 8

# Windows reports no Bluetooth latency, so Auto sync uses a typical A2DP figure.
BLUETOOTH_LATENCY_MS = 180

CABLE_RENDER = "CABLE Input"     # what apps play into while listening
CABLE_CAPTURE = "CABLE Output"   # where Auroot reads that sound back


def is_cable(endpoint):
    text = f"{endpoint.get('name', '')} {endpoint.get('interface_name', '')}"
    return "VB-Audio Virtual Cable" in text or CABLE_RENDER in text


def classify(endpoint):
    """'bluetooth', 'usb', 'jack' or None for outputs Auroot must not use."""
    if is_cable(endpoint):
        return None
    enum = (endpoint.get("enumerator") or "").upper()
    ff = endpoint.get("form_factor")
    if enum == "BTHHFENUM":
        return None  # hands-free (call) profile: mono and switches the headset to call mode
    if enum.startswith("BTH"):  # BTHENUM (classic A2DP), BTHLEDEVICE (LE Audio)
        return "bluetooth"
    if enum == "USB":
        return None if ff in (SPEAKERS, DIGITAL_DISPLAY, SPDIF) else "usb"
    if ff in (HEADPHONES, HEADSET, HANDSET):
        return "jack"  # built-in sound card, only while headphones are plugged in
    return None  # laptop speakers, HDMI / DisplayPort, line out, S/PDIF, ...


def label(endpoint, kind):
    if kind == "jack":
        return "Headphones (audio jack)"
    return endpoint.get("interface_name") or endpoint.get("name") or endpoint.get("id", "")


def to_sink(endpoint):
    kind = classify(endpoint)
    if kind is None:
        return None
    return {
        "id": endpoint["id"],
        "name": endpoint["id"],
        "label": label(endpoint, kind),
        "kind": kind,
        "key": endpoint["id"],
        "address": "",
        "latency": BLUETOOTH_LATENCY_MS if kind == "bluetooth" else 0,
        "latency_estimated": kind == "bluetooth",
        "volume": float(endpoint.get("volume", 1.0)),
        "muted": bool(endpoint.get("muted", False)),
        "codec": "",
        "device_name": endpoint.get("name", ""),   # how PortAudio names this output
    }


class WindowsState:
    """Same shape as the Linux PipeWireState that the engine and interface expect."""

    def __init__(self, endpoints=(), default_id=None, cable_present=False):
        self.default_id = default_id
        self.cable_present = cable_present
        self.sinks = {}
        for ep in endpoints:
            sink = to_sink(ep)
            if sink:
                self.sinks[sink["name"]] = sink
        self.endpoint_ids = frozenset(ep["id"] for ep in endpoints)

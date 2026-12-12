"""Reusable interface components. They only display data and report user intent;
all audio work goes through the engine owned by the window."""
import gi

gi.require_version("Gsk", "4.0")
from gi.repository import GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from .. import core as eng  # noqa: E402
from .icons import KIND_ICON, LineIcon  # noqa: E402

KIND_NAME = {"bluetooth": "Bluetooth", "usb": "USB", "jack": "Wired"}

STATUS_CHIP = {  # status -> (text, style)
    eng.PLAYING: ("PLAYING", "ok"),
    eng.CONNECTING: ("CONNECTING…", ""),
    eng.RECONNECTING: ("RECONNECTING…", "warn"),
    eng.FAILING: ("TRYING AGAIN…", "warn"),
    eng.WAITING: ("DISCONNECTED", ""),
}


def label(text="", css=(), xalign=0.0, wrap=False, **kw):
    w = Gtk.Label(label=text, xalign=xalign, wrap=wrap, **kw)
    if wrap:
        w.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in css:
        w.add_css_class(c)
    return w


def box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, css=(), **kw):
    b = Gtk.Box(orientation=orientation, spacing=spacing, **kw)
    for c in css:
        b.add_css_class(c)
    return b


def vbox(spacing=0, css=(), **kw):
    return box(Gtk.Orientation.VERTICAL, spacing, css, **kw)


def icon_button(icon, tooltip, css="icon", size=18):
    b = Gtk.Button(tooltip_text=tooltip)
    b.add_css_class(css)
    b.set_child(LineIcon(icon, size))
    b.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
    return b


def text_button(text, css=(), icon=None):
    b = Gtk.Button()
    for c in css:
        b.add_css_class(c)
    if icon:
        inner = box(spacing=8, halign=Gtk.Align.CENTER)
        inner.append(LineIcon(icon, 16))
        inner.append(Gtk.Label(label=text))
        b.set_child(inner)
    else:
        b.set_label(text)
    return b


def clear(container):
    while (child := container.get_first_child()) is not None:
        container.remove(child)


class Clamp(Gtk.Widget):
    """Centres its child and limits it to a comfortable reading width."""
    __gtype_name__ = "AurootClamp"

    def __init__(self, child, maximum=620, on_width=None):
        super().__init__()
        self.child, self.maximum, self.on_width = child, maximum, on_width
        self.last_width = None
        child.set_parent(self)

    def margin(self, width):
        return 16 if width < 480 else 32

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            mn, nat, _, _ = self.child.measure(orientation, -1)
            return mn + 32, min(max(nat, self.maximum), self.maximum) + 64, -1, -1
        width = -1
        if for_size > 0:
            width = max(min(for_size - 2 * self.margin(for_size), self.maximum),
                        self.child.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
        mn, nat, _, _ = self.child.measure(orientation, width)
        return mn, nat, -1, -1

    def do_size_allocate(self, width, height, baseline):
        if self.on_width and width != self.last_width:
            self.last_width = width
            GLib.idle_add(self.on_width, width)  # never change layout mid-allocation
        child_min = self.child.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
        w = max(min(width - 2 * self.margin(width), self.maximum), min(child_min, width))
        x = max(0, (width - w) // 2)
        self.child.allocate(w, height, baseline,
                            Gsk.Transform().translate(Graphene.Point().init(x, 0)))

    def do_dispose(self):
        if self.child is not None:
            self.child.unparent()
            self.child = None


class StatusDot(Gtk.Box):
    def __init__(self):
        super().__init__(valign=Gtk.Align.CENTER)
        self.add_css_class("dot")

    def set_state(self, state):  # "", "ok", "live", "warn"
        for c in ("ok", "live", "warn"):
            self.remove_css_class(c)
        if state:
            self.add_css_class(state)


class SectionHeader(Gtk.Box):
    def __init__(self, title):
        super().__init__(spacing=12, margin_bottom=10)
        self.title = label(title, ("section-title",), hexpand=True)
        self.meta = label("", ("section-meta",), xalign=1)
        self.append(self.title)
        self.append(self.meta)


class Banner(Gtk.Revealer):
    """A calm notice for problems the user should know about."""

    def __init__(self):
        super().__init__(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
                         transition_duration=220)
        inner = box(spacing=10, css=("banner",))
        self.dot = StatusDot()
        self.dot.set_state("warn")
        self.text = label("", wrap=True, hexpand=True)
        inner.append(self.dot)
        inner.append(self.text)
        self.set_child(inner)

    def show(self, text):
        if text:
            self.text.set_text(text)
        self.set_reveal_child(bool(text))


class DeviceRow(Gtk.Box):
    """One headphone. Modes: 'select' (home), 'live' (in a session), 'available'
    (connected but not in the session) and 'offline' (remembered, not connected)."""

    def __init__(self, win, device, mode):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.win, self.mode, self.key = win, mode, device["key"]
        self.device = device
        self.updating = False
        self.last_user_volume = 0.0
        self.add_css_class("device-row")

        top = box(spacing=14)
        self.check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        self.check.update_property([Gtk.AccessibleProperty.LABEL], [f"Use {device['title']}"])
        self.check.connect("toggled", self.on_check)
        tile = box(css=("icon-tile",), valign=Gtk.Align.CENTER, hexpand=False)
        self.icon = LineIcon(KIND_ICON.get(device["kind"], "headphones"), 20)
        self.icon.set_hexpand(True)
        self.icon.set_halign(Gtk.Align.CENTER)
        self.icon.set_valign(Gtk.Align.CENTER)
        tile.append(self.icon)
        text = vbox(spacing=3, hexpand=True, valign=Gtk.Align.CENTER)
        self.title = label(device["title"], ("device-title",), wrap=True, lines=2,
                           ellipsize=Pango.EllipsizeMode.END)
        self.meta = label("", ("device-meta",), ellipsize=Pango.EllipsizeMode.END)
        text.append(self.title)
        text.append(self.meta)
        self.chip = label("", ("chip",), valign=Gtk.Align.CENTER)
        self.action = None
        self.forget = None
        if mode == "select":
            top.append(self.check)
        top.append(tile)
        top.append(text)
        top.append(self.chip)
        if mode == "offline":
            if device["kind"] == "bluetooth" and win.engine.CAN_CONNECT:
                self.action = text_button("Connect")
                self.action.set_valign(Gtk.Align.CENTER)
                self.action.connect("clicked", lambda *_: win.connect_device(self.device))
                top.append(self.action)
            self.forget = icon_button("close", "Forget this device", size=14)
            self.forget.set_valign(Gtk.Align.CENTER)
            self.forget.connect("clicked", lambda *_: win.forget_device(self.key))
            top.append(self.forget)
        elif mode == "available":
            self.action = text_button("Add", ("flat",), icon="plus")
            self.action.set_valign(Gtk.Align.CENTER)
            self.action.connect("clicked", lambda *_: win.set_selected(self.key, True))
            top.append(self.action)
        elif mode == "live":
            self.action = icon_button("close", "Stop playing on this headphone", size=14)
            self.action.set_valign(Gtk.Align.CENTER)
            self.action.connect("clicked", lambda *_: win.set_selected(self.key, False))
            top.append(self.action)
        self.append(top)

        self.volume_row = None
        if mode in ("select", "live"):
            self.volume_row = box(spacing=10, margin_start=(18 + 14 if mode == "select" else 0) + 54)
            vol_icon = LineIcon("volume", 16)
            vol_icon.add_css_class("dim")
            self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            self.volume.set_hexpand(True)
            self.volume.set_draw_value(False)
            self.volume.update_property([Gtk.AccessibleProperty.LABEL],
                                        [f"Volume for {device['title']}"])
            self.volume.connect("value-changed", self.on_volume)
            self.volume_value = label("", ("mono",), xalign=1, width_chars=4)
            self.volume_row.append(vol_icon)
            self.volume_row.append(self.volume)
            self.volume_row.append(self.volume_value)
            self.append(self.volume_row)

        click = Gtk.GestureClick()
        click.connect("released", self.on_row_click)
        self.add_controller(click)
        self.update(device)

    # --- updates from the window -------------------------------------
    def update(self, device):
        self.device = device
        self.updating = True
        selected = self.win.engine.is_selected(self.key)
        connected = device.get("connected", False)
        self.title.set_text(device["title"])
        for c in ("selected", "off", "offline"):
            self.remove_css_class(c)
        if not connected:
            self.add_css_class("offline")
        elif self.mode == "select":
            self.add_css_class("selected" if selected else "off")
        elif self.mode == "live":
            self.add_css_class("selected")
        else:
            self.add_css_class("off")
        self.check.set_active(selected and connected)
        self.check.set_sensitive(connected)

        kind = KIND_NAME.get(device["kind"], "Audio").upper()
        if not connected:
            hint = "NOT CONNECTED" if device["kind"] == "bluetooth" else "PLUG IN TO USE"
            self.meta.set_text(f"{kind} · {hint}")
        elif self.mode == "live":
            delay = self.win.engine.delay_for(self.key)
            extra = f" · {device['codec'].upper()}" if device.get("codec") else ""
            self.meta.set_text(f"{kind}{extra} · +{delay} MS")
        else:
            self.meta.set_text(f"{kind} · CONNECTED")

        status = self.win.engine.status(device) if self.mode == "live" else None
        text, style = STATUS_CHIP.get(status, ("", ""))
        self.chip.set_text(text)
        self.chip.set_visible(bool(text))
        for c in ("ok", "warn"):
            self.chip.remove_css_class(c)
        if style:
            self.chip.add_css_class(style)
        if self.mode == "live" and self.action is not None:
            others = [s for s in self.win.engine.selected_sinks() if s["key"] != self.key]
            self.action.set_sensitive(bool(others))

        if self.volume_row is not None:
            self.volume_row.set_visible(connected)
            recently_dragged = GLib.get_monotonic_time() / 1e6 - self.last_user_volume < 2
            if connected and not recently_dragged:
                self.volume.set_value(round(device.get("volume", 1.0) * 100))
            self.volume_value.set_text(f"{int(self.volume.get_value())}%")
            self.volume.set_sensitive(connected)
        self.updating = False

    # --- user input ------------------------------------------------------
    def on_check(self, btn):
        if not self.updating:
            self.win.set_selected(self.key, btn.get_active())

    def on_row_click(self, gesture, _n, _x, _y):
        if self.mode == "select" and self.device.get("connected"):
            self.check.set_active(not self.check.get_active())

    def on_volume(self, scale):
        self.volume_value.set_text(f"{int(scale.get_value())}%")
        if not self.updating and self.device.get("connected"):
            self.last_user_volume = GLib.get_monotonic_time() / 1e6
            self.win.engine.set_volume(self.device["id"], scale.get_value() / 100)


class DelayRow(Gtk.Box):
    """Settings row: manual delay for one connected headphone."""

    def __init__(self, win, device):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add_css_class("panel-row")
        self.win, self.key = win, device["key"]
        self.timer = None
        self.updating = False
        head = box(spacing=10)
        head.append(LineIcon(KIND_ICON.get(device["kind"], "headphones"), 16))
        self.name = label(device["title"], ("setting-label",), hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.reported = label("", ("mono",), xalign=1)
        head.append(self.name)
        head.append(self.reported)
        line = box(spacing=12)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, eng.MAX_DELAY_MS, 5)
        self.scale.set_hexpand(True)
        self.scale.set_draw_value(False)
        self.scale.update_property([Gtk.AccessibleProperty.LABEL],
                                   [f"Delay for {device['title']}"])
        self.scale.connect("value-changed", lambda s: self.value.set_text(f"{int(s.get_value())} ms"))
        self.scale.connect("change-value", self.on_user_change)
        self.value = label("", ("mono",), xalign=1, width_chars=7)
        line.append(self.scale)
        line.append(self.value)
        self.append(head)
        self.append(line)
        self.update(device)

    def update(self, device):
        self.name.set_text(device["title"])
        lat = device.get("latency") or 0
        if lat:
            self.reported.set_text(f"REPORTS {lat} MS")
        else:
            self.reported.set_text("NO REPORTED DELAY" if device["kind"] == "bluetooth"
                                   else "WIRED · ≈0 MS")
        if self.timer is None:  # don't fight the user while they drag
            self.scale.set_value(self.win.engine.delay_for(self.key))
        self.value.set_text(f"{int(self.scale.get_value())} ms")

    def on_user_change(self, _scale, _scroll, _value):
        # Apply after the slider settles; changing a delay briefly restarts that headphone.
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(500, self.apply)
        return False

    def apply(self):
        self.timer = None
        ms = int(round(self.scale.get_value() / 5) * 5)
        self.scale.set_value(ms)
        self.win.set_delay(self.key, ms)
        return False

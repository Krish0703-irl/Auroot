"""The Auroot window: Select → Start Listening → Listening, plus Settings.

Presentation only. Every change to audio goes through self.engine.
"""
import os
import signal

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

try:
    from gi.repository import GLibUnix  # noqa: E402
    signal_add = GLibUnix.signal_add
except ImportError:
    signal_add = getattr(GLib, "unix_signal_add", None)  # not available on Windows

from .. import APP_ID, __version__  # noqa: E402
from .. import core as eng  # noqa: E402
from .. import platform  # noqa: E402
from . import theme  # noqa: E402
from .icons import LineIcon  # noqa: E402
from .widgets import (Banner, Clamp, DelayRow, DeviceRow, SectionHeader, StatusDot,  # noqa: E402
                      box, clear, icon_button, label, text_button, vbox)

REFRESH_MS = 2000
COMPACT_WIDTH = 540

SYNC_TEXT = {
    "in_sync": "In sync. Auroot is timing each headphone automatically.",
    "syncing": "Bringing your headphones into sync…",
    "manual": "Using your own timing from Settings.",
    "estimated": "Close to sync. One headphone didn't report its delay — "
                 "fine-tune it in Settings if it sounds early.",
}
SYNC_EYEBROW = {"in_sync": "IN SYNC", "syncing": "SYNCING", "manual": "MANUAL TIMING",
                "estimated": "SYNC ESTIMATED"}


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


class AurootWindow(Gtk.ApplicationWindow):
    def __init__(self, app, engine):
        super().__init__(application=app, title="Auroot")
        self.engine = engine
        self.add_css_class("auroot")
        self.set_default_size(600, 760)
        self.set_size_request(360, 520)
        self.rows = {}          # (page, key) -> DeviceRow
        self.delay_rows = {}    # key -> DelayRow
        self.started_at = None
        self.updating_settings = False
        self.apply_theme(engine.config.get("theme", "light"))

        self.header = Gtk.HeaderBar()
        self.header.set_show_title_buttons(True)
        brand = box(spacing=9)
        logo = LineIcon("logo", 22, stroke=1.7)
        logo.add_css_class("brand-mark")
        brand.append(logo)
        brand.append(label("Auroot", ("brand",)))
        self.header.set_title_widget(Gtk.Box())
        self.header.pack_start(brand)
        self.settings_btn = icon_button("settings", "Settings")
        self.settings_btn.connect("clicked", lambda *_: self.show_page("settings"))
        self.header.pack_end(self.settings_btn)
        self.set_titlebar(self.header)

        self.stack = Gtk.Stack(transition_duration=260, vexpand=True)
        self.stack.add_named(self.build_select(), "select")
        self.stack.add_named(self.build_live(), "live")
        self.stack.add_named(self.build_settings(), "settings")
        self.set_child(self.stack)
        self.page_before_settings = "select"

        self.connect("close-request", self.on_close)

    # --- scaffolding -------------------------------------------------------
    def scroller(self, content):
        sw = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_child(Clamp(content))
        sw.get_vadjustment().connect("value-changed", self.on_scroll)
        return sw

    def on_scroll(self, adj):
        (self.header.add_css_class if adj.get_value() > 4 else
         self.header.remove_css_class)("scrolled")

    def footer(self, content):
        f = vbox(css=("footer",))
        f.append(Clamp(content, on_width=self.relayout))
        return f

    def steps(self):
        b = box(spacing=10, margin_bottom=18)
        self.step_labels = []
        for i, name in enumerate(("CONNECT", "SELECT", "LISTEN"), 1):
            if i > 1:
                b.append(label("—", ("eyebrow",)))
            lab = label(f"0{i} {name}", ("eyebrow",))
            self.step_labels.append(lab)
            b.append(lab)
        return b

    # --- page: select -------------------------------------------------------
    def build_select(self):
        page = vbox()
        content = vbox(margin_top=18, margin_bottom=28)
        content.append(self.steps())
        content.append(label("Listen together.", ("display",)))
        content.append(label("Pick the headphones that should play your computer's sound. "
                             "Auroot keeps every one of them in time.",
                             ("lede",), wrap=True, margin_top=10, margin_bottom=30))
        self.setup_box = self.build_setup()
        content.append(self.setup_box)
        self.select_header = SectionHeader("Headphones")
        content.append(self.select_header)
        self.select_list = vbox(css=("device-list",))
        content.append(self.select_list)
        self.empty = self.build_empty()
        content.append(self.empty)
        self.more_hint = box(spacing=4, margin_top=14)
        self.more_hint.append(label("More headphones? Connect them in your system, "
                                    "they'll appear here.", ("caption",), wrap=True, hexpand=True))
        bt = text_button("Bluetooth settings", ("link",))
        bt.connect("clicked", lambda *_: self.open_bluetooth_settings())
        self.more_hint.append(bt)
        content.append(self.more_hint)
        page.append(self.scroller(content))

        bar = box(spacing=16)
        summary = vbox(spacing=3, hexpand=True, valign=Gtk.Align.CENTER)
        self.summary_title = label("", ("setting-label",))
        auto_row = box(spacing=8, margin_top=4)
        self.home_auto = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.home_auto.add_css_class("small")
        self.home_auto.set_tooltip_text("Line up every headphone automatically, using the "
                                        "delay each one reports")
        self.home_auto.update_property([Gtk.AccessibleProperty.LABEL], ["Auto sync"])
        self.home_auto.connect("notify::active", self.on_auto)
        self.summary_meta = label("", ("mono",), valign=Gtk.Align.CENTER)
        auto_row.append(self.home_auto)
        auto_row.append(self.summary_meta)
        summary.append(self.summary_title)
        summary.append(auto_row)
        self.start_btn = text_button("Start Listening", ("primary",))
        self.start_btn.connect("clicked", lambda *_: self.start_listening())
        self.select_bar = bar
        bar.append(summary)
        bar.append(self.start_btn)
        page.append(self.footer(bar))
        return page

    def build_setup(self):
        """Shown when something must be installed before listening (VB-CABLE on Windows)."""
        b = vbox(spacing=6, css=("banner",), margin_bottom=26)
        self.setup_title = label("", ("setting-label",))
        self.setup_text = label("", ("caption",), wrap=True)
        self.setup_link = text_button("", icon="plus")
        self.setup_link.set_halign(Gtk.Align.START)
        self.setup_link.set_margin_top(8)
        self.setup_link.connect("clicked", lambda *_: self.open_setup_link())
        b.append(self.setup_title)
        b.append(self.setup_text)
        b.append(self.setup_link)
        return b

    def open_setup_link(self):
        problem = self.engine.setup_problem()
        if problem:
            Gtk.UriLauncher.new(problem[3]).launch(self, None, None, None)

    def build_empty(self):
        e = vbox(spacing=8, css=("empty",))
        art = LineIcon("headphones", 52, stroke=1.4)
        art.add_css_class("art")
        art.set_halign(Gtk.Align.CENTER)
        e.append(art)
        e.append(label("No headphones yet", ("empty-title",), xalign=0.5, margin_top=10))
        e.append(label("Connect a pair and it will show up here on its own.",
                       ("caption",), xalign=0.5, wrap=True, margin_bottom=14))
        steps = vbox(spacing=8, css=("steps",), halign=Gtk.Align.CENTER)
        for num, text in (("01", "Bluetooth: turn the headphones on and connect them "
                                 "in Bluetooth settings."),
                          ("02", "USB-C: plug them into a USB port."),
                          ("03", "Wired: plug them into the headphone jack.")):
            row = box(spacing=10)
            row.append(label(num, ("num",), valign=Gtk.Align.START))
            row.append(label(text, ("caption",), wrap=True, max_width_chars=46))
            steps.append(row)
        e.append(steps)
        bt = text_button("Open Bluetooth settings", icon="bluetooth")
        bt.set_halign(Gtk.Align.CENTER)
        bt.set_margin_top(16)
        bt.connect("clicked", lambda *_: self.open_bluetooth_settings())
        e.append(bt)
        return e

    # --- page: live -----------------------------------------------------------
    def build_live(self):
        page = vbox()
        content = vbox(margin_top=18, margin_bottom=28)
        eyebrow = box(spacing=8, margin_bottom=18)
        self.live_dot = StatusDot()
        self.live_eyebrow = label("", ("eyebrow",))
        eyebrow.append(self.live_dot)
        eyebrow.append(self.live_eyebrow)
        content.append(eyebrow)
        self.live_title = label("", ("display",), wrap=True)
        content.append(self.live_title)
        self.live_lede = label("", ("lede",), wrap=True, margin_top=10, margin_bottom=22)
        content.append(self.live_lede)
        self.banner = Banner()
        self.banner.set_margin_bottom(20)
        content.append(self.banner)
        self.live_header = SectionHeader("Playing on")
        content.append(self.live_header)
        self.live_list = vbox(css=("device-list",))
        content.append(self.live_list)
        self.avail_box = vbox(margin_top=30)
        self.avail_header = SectionHeader("Also available")
        self.avail_box.append(self.avail_header)
        self.avail_list = vbox(css=("device-list",))
        self.avail_box.append(self.avail_list)
        content.append(self.avail_box)
        page.append(self.scroller(content))

        bar = box(spacing=16)
        bar.append(label("Closing Auroot also stops listening and puts your sound back.",
                         ("caption",), wrap=True, hexpand=True, valign=Gtk.Align.CENTER))
        stop = text_button("Stop Listening", ("stop",))
        stop.connect("clicked", lambda *_: self.stop_listening())
        bar.append(stop)
        self.live_bar = bar
        page.append(self.footer(bar))
        return page

    # --- page: settings ---------------------------------------------------------
    def build_settings(self):
        content = vbox(margin_top=10, margin_bottom=36)
        back = text_button("Back", ("flat",), icon="back")
        back.set_halign(Gtk.Align.START)
        back.set_margin_bottom(14)
        back.connect("clicked", lambda *_: self.show_page(self.page_before_settings))
        content.append(back)
        content.append(label("Settings", ("settings-title",), margin_bottom=26))

        # Timing
        content.append(SectionHeader("Timing"))
        timing = vbox(css=("panel",), margin_bottom=30)
        auto = box(spacing=14, css=("panel-row",))
        txt = vbox(spacing=3, hexpand=True)
        txt.append(label("Auto sync", ("setting-label",)))
        txt.append(label("Use the delay each headphone reports to line them up. Moving a "
                         "slider below switches to your own timing.", ("caption",), wrap=True))
        auto.append(txt)
        self.auto_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.auto_switch.update_property([Gtk.AccessibleProperty.LABEL], ["Auto sync"])
        self.auto_switch.connect("notify::active", self.on_auto)
        auto.append(self.auto_switch)
        timing.append(auto)
        self.delay_list = vbox()
        timing.append(self.delay_list)
        self.delay_empty = label("Connect headphones to adjust their timing.", ("caption",),
                                 margin_top=12, margin_bottom=14, margin_start=16)
        timing.append(self.delay_empty)
        content.append(timing)

        # Bluetooth
        content.append(SectionHeader("Bluetooth"))
        self.bt_panel = vbox(css=("panel",), margin_bottom=8)
        content.append(self.bt_panel)
        content.append(label("Restart audio fixes a headphone that is connected but silent.",
                             ("caption",), wrap=True, margin_bottom=30))

        # Remembered
        self.known_section = vbox(margin_bottom=30)
        self.known_section.append(SectionHeader("Remembered headphones"))
        self.known_panel = vbox(css=("panel",))
        self.known_section.append(self.known_panel)
        content.append(self.known_section)

        # Appearance
        content.append(SectionHeader("Appearance"))
        seg = box(css=("segmented",), halign=Gtk.Align.START, margin_bottom=30)
        self.theme_btns = {}
        for name in ("light", "dark"):
            b = Gtk.Button(label=name.capitalize())
            b.connect("clicked", lambda _b, n=name: self.set_theme(n))
            seg.append(b)
            self.theme_btns[name] = b
        content.append(seg)

        # Diagnostics
        content.append(SectionHeader("Diagnostics"))
        diag_head = box(spacing=8, margin_bottom=8)
        self.diag_toggle = text_button("Show technical details", ("flat",))
        self.diag_toggle.connect("clicked", self.on_diag_toggle)
        diag_head.append(self.diag_toggle)
        diag_head.append(box(hexpand=True))
        copy = text_button("Copy", ("flat",))
        copy.connect("clicked", self.on_copy_diag)
        diag_head.append(copy)
        content.append(diag_head)
        self.diag_reveal = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        diag_box = vbox(css=("diag-box",))
        self.diag_text = label("", ("diag",), wrap=True, selectable=True)
        diag_box.append(self.diag_text)
        self.diag_reveal.set_child(diag_box)
        content.append(self.diag_reveal)
        content.append(label(f"AUROOT {__version__}", ("eyebrow",), margin_top=34))
        return self.scroller(content)

    # --- navigation and layout -----------------------------------------------
    def show_page(self, name):
        current = self.stack.get_visible_child_name()
        if name == current:
            return
        if name == "settings":
            self.page_before_settings = current
            self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT)
        elif current == "settings":
            self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_RIGHT)
        else:
            self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.settings_btn.set_visible(name != "settings")
        self.stack.set_visible_child_name(name)
        self.refresh_ui()

    def relayout(self, width):
        compact = width < COMPACT_WIDTH
        for bar in (self.select_bar, self.live_bar):
            bar.set_orientation(Gtk.Orientation.VERTICAL if compact else Gtk.Orientation.HORIZONTAL)
            bar.set_spacing(12 if compact else 16)
        self.start_btn.set_hexpand(compact)
        return False

    def apply_theme(self, name):
        (self.add_css_class if name == "dark" else self.remove_css_class)("dark")

    def set_theme(self, name):
        self.engine.config["theme"] = name
        self.engine.save()
        self.apply_theme(name)
        self.refresh_ui()

    # --- actions -----------------------------------------------------------------
    def start_listening(self):
        if not self.engine.start():
            self.refresh_ui()
            error = getattr(self.engine, "last_error", None)
            if error:
                self.summary_title.set_text(error)
            return
        self.started_at = GLib.get_monotonic_time()
        self.show_page("live")
        for ms in (500, 1200, 2500):  # pick up the new links quickly
            GLib.timeout_add(ms, self.tick_once)

    def stop_listening(self):
        self.engine.stop()
        self.started_at = None
        self.engine.tick()
        self.show_page("select")

    def set_selected(self, key, on):
        self.engine.set_selected(key, on)
        if self.engine.active:
            GLib.timeout_add(800, self.tick_once)
        self.refresh_ui()

    def set_delay(self, key, ms):
        self.engine.set_delay(key, ms)
        self.refresh_ui()

    def on_auto(self, switch, _):
        if not self.updating_settings:
            self.engine.set_auto(switch.get_active())
            self.refresh_ui()

    def connect_device(self, device):
        self.engine.connect_device(device.get("address"))
        for ms in (1500, 4000, 8000):
            GLib.timeout_add(ms, self.tick_once)

    def disconnect_device(self, device):
        self.engine.disconnect_device(device.get("address"))
        GLib.timeout_add(1500, self.tick_once)

    def restart_device(self, device):
        self.engine.restart_device(device["key"], done=self.refresh_ui)

    def forget_device(self, key):
        self.engine.forget(key)
        self.refresh_ui()

    def open_bluetooth_settings(self):
        try:
            platform.open_bluetooth_settings()
        except OSError as e:
            self.engine.log(f"could not open Bluetooth settings: {e}")

    def on_diag_toggle(self, btn):
        show = not self.diag_reveal.get_reveal_child()
        self.diag_reveal.set_reveal_child(show)
        btn.set_label("Hide technical details" if show else "Show technical details")
        self.refresh_diag()

    def on_copy_diag(self, _btn):
        self.get_clipboard().set("\n".join(self.engine.diagnostics) or "(no events yet)")

    def on_close(self, *_):
        self.engine.stop()
        return False

    # --- refresh ---------------------------------------------------------------------
    def tick(self):
        self.engine.tick()
        self.refresh_ui()
        return True

    def tick_once(self):
        self.tick()
        return False

    def sync_rows(self, container, page, devices, mode_for):
        """Show `devices` in `container`, reusing rows; rebuild only when the set changes."""
        wanted = [(d["key"], mode_for(d)) for d in devices]
        current = [(r.key, r.mode) for r in self._children(container)]
        if wanted != current:
            clear(container)
            for d, (key, mode) in zip(devices, wanted):
                row = self.rows.get((page, key, mode))
                if row is None:
                    row = self.rows[(page, key, mode)] = DeviceRow(self, d, mode)
                container.append(row)
        for row, d in zip(self._children(container), devices):
            row.update(d)

    @staticmethod
    def _children(container):
        child, out = container.get_first_child(), []
        while child is not None:
            out.append(child)
            child = child.get_next_sibling()
        return out

    def refresh_ui(self):
        e = self.engine
        devices = e.devices()
        connected = [d for d in devices if d["connected"]]
        page = self.stack.get_visible_child_name()
        if e.active and page == "select":
            self.show_page("live")
            return
        if not e.active and page == "live":
            self.show_page("select")
            return

        # Select page
        self.sync_rows(self.select_list, "select", devices,
                       lambda d: "select" if d["connected"] else "offline")
        self.select_list.set_visible(bool(devices))
        self.empty.set_visible(not devices)
        self.more_hint.set_visible(bool(devices))
        self.select_header.meta.set_text(f"{len(connected)} CONNECTED" if devices else "")
        problem = e.setup_problem()
        self.setup_box.set_visible(bool(problem))
        if problem:
            self.setup_title.set_text(problem[0])
            self.setup_text.set_text(problem[1])
            self.setup_link.get_child().get_last_child().set_text(problem[2])
        chosen = e.selected_sinks()
        for i, lab in enumerate(self.step_labels):
            done = (i == 0 and connected) or (i == 1 and chosen)
            lab.set_opacity(1.0 if done or i == (2 if chosen else 1 if connected else 0) else 0.55)
        if problem:
            self.summary_title.set_text(problem[0])
        elif chosen:
            self.summary_title.set_text(f"{plural(len(chosen), 'headphone')} selected")
        elif connected:
            self.summary_title.set_text("Select at least one headphone")
        else:
            self.summary_title.set_text("Connect headphones to begin")
        self.summary_meta.set_text("AUTO SYNC · ON" if e.config["auto"] else
                                   "AUTO SYNC · OFF — USING YOUR DELAYS")
        self.start_btn.set_sensitive(e.can_start())

        # Live page
        if e.active:
            # Connected selected headphones, plus ones that dropped out of this session.
            live = [d for d in devices if e.is_selected(d["key"])
                    and (d["connected"] or d["key"] in e.session_keys)]
            avail = [d for d in connected if not e.is_selected(d["key"])]
            self.sync_rows(self.live_list, "live", live, lambda d: "live")
            self.sync_rows(self.avail_list, "live", avail, lambda d: "available")
            self.avail_box.set_visible(bool(avail))
            statuses = {d["key"]: e.status(d) for d in live}
            playing = [d for d in live if statuses[d["key"]] == eng.PLAYING]
            self.live_header.meta.set_text(f"{len(playing)} OF {len(live)} PLAYING")
            n = len([d for d in live if d["connected"]])
            self.live_title.set_text(f"Listening on {plural(n, 'headphone')}." if n else
                                     "Waiting for your headphones.")
            sync = e.sync_status()
            self.live_lede.set_text(SYNC_TEXT.get(sync, "") if n else
                                    "Your selected headphones disconnected. Auroot will "
                                    "continue as soon as one is back — or stop listening to "
                                    "return sound to your computer.")
            self.live_dot.set_state("live" if playing else "warn")
            self.update_clock(sync)
            self.banner.show(self.problem_text(live, statuses))

        self.refresh_settings(devices, connected)
        return False

    def update_clock(self, sync=None):
        if self.started_at is None:
            return
        secs = int((GLib.get_monotonic_time() - self.started_at) / 1e6)
        sync = sync or self.engine.sync_status()
        self.live_eyebrow.set_text(
            f"LIVE · {secs // 3600:02d}:{secs // 60 % 60:02d}:{secs % 60:02d}"
            f" · {SYNC_EYEBROW.get(sync, '')}")

    @staticmethod
    def problem_text(live, statuses):
        failing_devs = [d for d in live if statuses[d["key"]] == eng.FAILING]
        failing = [d["title"] for d in failing_devs]
        waiting = [d["title"] for d in live if statuses[d["key"]] == eng.WAITING]
        reconnecting = [d["title"] for d in live if statuses[d["key"]] == eng.RECONNECTING]
        if failing:
            tip = ("If it stays silent, try Restart audio in Settings."
                   if any(d["kind"] == "bluetooth" for d in failing_devs) else
                   "If it stays silent, unplug it and plug it back in.")
            return f"We couldn't reconnect to {', '.join(failing)}. Trying again… {tip}"
        if reconnecting:
            others = " The others keep playing." if len(live) > len(reconnecting) else ""
            return f"Reconnecting to {', '.join(reconnecting)}…{others}"
        if waiting and len(waiting) < len(live):
            return (f"{', '.join(waiting)} disconnected. It will join again "
                    "automatically when it's back.")
        return ""

    def refresh_settings(self, devices, connected):
        e = self.engine
        self.updating_settings = True
        self.auto_switch.set_active(e.config["auto"])
        self.home_auto.set_active(e.config["auto"])
        self.updating_settings = False
        for name, b in self.theme_btns.items():
            (b.add_css_class if e.config.get("theme", "light") == name else
             b.remove_css_class)("active")
        if self.stack.get_visible_child_name() != "settings":
            return

        keys = [d["key"] for d in connected]
        if keys != list(self.delay_rows):
            clear(self.delay_list)
            self.delay_rows = {}
            for d in connected:
                self.delay_rows[d["key"]] = DelayRow(self, d)
                self.delay_list.append(self.delay_rows[d["key"]])
        for d in connected:
            self.delay_rows[d["key"]].update(d)
        self.delay_empty.set_visible(not connected)

        clear(self.bt_panel)
        bts = [d for d in connected if d["kind"] == "bluetooth"]
        for i, d in enumerate(bts):
            row = box(spacing=10, css=("panel-row",) + (("last",) if i == len(bts) - 1 else ()))
            row.append(LineIcon("bluetooth", 16))
            txt = vbox(spacing=2, hexpand=True)
            txt.append(label(d["title"], ("setting-label",), ellipsize=Pango.EllipsizeMode.END))
            if d.get("codec"):
                txt.append(label(f"CODEC {d['codec'].upper()}", ("mono",)))
            row.append(txt)
            if e.CAN_RESTART:
                r = text_button("Restart audio", ("flat",), icon="restart")
                r.connect("clicked", lambda _b, dev=d: self.restart_device(dev))
                row.append(r)
            if e.CAN_DISCONNECT:
                dis = text_button("Disconnect", ("flat",), icon="power")
                dis.connect("clicked", lambda _b, dev=d: self.disconnect_device(dev))
                row.append(dis)
            self.bt_panel.append(row)
        if not bts:
            self.bt_panel.append(label("No Bluetooth headphones connected.", ("caption",),
                                       margin_top=14, margin_bottom=14, margin_start=16))

        clear(self.known_panel)
        offline = [d for d in devices if not d["connected"]]
        self.known_section.set_visible(bool(offline))
        for i, d in enumerate(offline):
            row = box(spacing=10, css=("panel-row",) + (("last",) if i == len(offline) - 1 else ()))
            row.append(LineIcon({"bluetooth": "bluetooth", "usb": "usb"}.get(d["kind"], "jack"), 16))
            row.append(label(d["title"], ("setting-label",), hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            f = text_button("Forget", ("flat",))
            f.connect("clicked", lambda _b, k=d["key"]: self.forget_device(k))
            row.append(f)
            self.known_panel.append(row)
        self.refresh_diag()

    def refresh_diag(self):
        if self.diag_reveal.get_reveal_child():
            self.diag_text.set_text("\n".join(list(self.engine.diagnostics)[-60:])
                                    or "No events yet.")


class AurootApp(Gtk.Application):
    def __init__(self, engine_factory):
        super().__init__(application_id=APP_ID)
        self.engine_factory = engine_factory
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        theme.load_fonts()
        theme.install_icons()
        Gtk.Window.set_default_icon_name(APP_ID)
        errors = theme.install_css()
        settings = Gtk.Settings.get_default()
        if settings:
            settings.set_property("gtk-font-name", "Manrope 10.5")
        self.css_errors = errors

    def do_activate(self):
        if self.win:
            self.win.present()
            return
        engine = self.engine_factory()
        for msg in self.css_errors:
            engine.log(f"stylesheet: {msg}")
        self.win = AurootWindow(self, engine)
        engine.tick()
        self.win.refresh_ui()
        self.win.present()
        GLib.timeout_add(REFRESH_MS, self.win.tick)
        GLib.timeout_add(1000, self.on_second)
        if signal_add is not None:
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal_add(GLib.PRIORITY_DEFAULT, sig, self.on_signal)
        if os.environ.get("AUROOT_SMOKE_TEST"):  # used by the automated builds
            GLib.timeout_add(3000, self.smoke_report)

    def smoke_report(self):
        e = self.win.engine
        lines = [f"AUROOT SMOKE OK engine={type(e).__name__} devices={len(e.devices())} "
                 f"setup_problem={bool(e.setup_problem())} css_errors={len(self.css_errors)}"]
        lines += ["  " + line for line in e.diagnostics]
        target = os.environ["AUROOT_SMOKE_TEST"]
        if target == "1":
            print("\n".join(lines), flush=True)
        else:  # a file path: windowed builds have no console
            with open(target, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        self.win.close()
        return False

    def on_second(self):
        if self.win and self.win.engine.active:
            self.win.update_clock()
        return True

    def on_signal(self):
        if self.win:
            self.win.engine.stop()
        self.quit()
        return False


def main():
    return AurootApp(platform.create_engine).run(None)

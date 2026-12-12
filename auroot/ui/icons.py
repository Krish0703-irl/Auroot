"""Auroot's own line icons, drawn with Cairo in the widget's current text colour.

Each icon is drawn on a 24×24 grid with a 1.6 px stroke, so the set stays consistent and
follows the light/dark theme automatically.
"""
import math

import cairo
import gi

gi.require_version("Graphene", "1.0")
from gi.repository import Graphene, Gtk  # noqa: E402

TAU = math.tau


def _rrect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -TAU / 4, 0)
    cr.arc(x + w - r, y + h - r, r, 0, TAU / 4)
    cr.arc(x + r, y + h - r, r, TAU / 4, TAU / 2)
    cr.arc(x + r, y + r, r, TAU / 2, 3 * TAU / 4)
    cr.close_path()


def _poly(cr, *pts):
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)


def _dot(cr, x, y, r=1.7):
    cr.new_sub_path()
    cr.arc(x, y, r, 0, TAU)
    cr.fill()


def logo(cr):
    # One source branching to three listeners.
    _poly(cr, (12, 20.5), (12, 12))
    _poly(cr, (12, 12), (12, 4.5))
    cr.move_to(12, 13.5)
    cr.curve_to(12, 9.5, 6, 9.5, 5, 5)
    cr.move_to(12, 13.5)
    cr.curve_to(12, 9.5, 18, 9.5, 19, 5)
    cr.stroke()
    for x, y in ((5, 4.6), (12, 3.6), (19, 4.6)):
        _dot(cr, x, y, 1.9)
    _dot(cr, 12, 20.6, 1.5)


def headphones(cr):
    cr.arc(12, 13, 8, TAU / 2, TAU)
    cr.stroke()
    _rrect(cr, 3.2, 12.5, 4.3, 7.5, 1.6)
    _rrect(cr, 16.5, 12.5, 4.3, 7.5, 1.6)
    cr.stroke()


def bluetooth(cr):
    _poly(cr, (7, 7.5), (16.5, 16.2), (12, 20.5), (12, 3.5), (16.5, 7.8), (7, 16.5))
    cr.stroke()


def usb(cr):
    # USB-C plug: rounded tip, body, cable.
    _rrect(cr, 9.4, 2.8, 5.2, 4.6, 1.8)
    cr.stroke()
    _rrect(cr, 8, 7.4, 8, 9.2, 1.6)
    cr.stroke()
    _poly(cr, (12, 16.6), (12, 21.2))
    cr.stroke()


def jack(cr):
    # 3.5 mm plug: segmented tip, body, cable.
    _poly(cr, (12, 2.8), (12, 9.6))
    cr.stroke()
    for y in (5.2, 7.6):
        _poly(cr, (10.6, y), (13.4, y))
    cr.stroke()
    _rrect(cr, 9, 9.6, 6, 7.6, 1.4)
    cr.stroke()
    _poly(cr, (12, 17.2), (12, 21.2))
    cr.stroke()


def settings(cr):
    # Three faders: precision controls rather than a generic gear.
    for y, knob in ((6.5, 15.5), (12, 8.5), (17.5, 13.5)):
        _poly(cr, (4, y), (knob - 2.3, y))
        _poly(cr, (knob + 2.3, y), (20, y))
        cr.stroke()
        cr.arc(knob, y, 2.3, 0, TAU)
        cr.stroke()


def back(cr):
    _poly(cr, (19, 12), (5.5, 12))
    _poly(cr, (11, 6.5), (5.5, 12), (11, 17.5))
    cr.stroke()


def volume(cr):
    _poly(cr, (4, 9.6), (7.6, 9.6), (12, 5.6), (12, 18.4), (7.6, 14.4), (4, 14.4))
    cr.close_path()
    cr.stroke()
    cr.arc(12.5, 12, 4, -0.75, 0.75)
    cr.stroke()
    cr.arc(12.5, 12, 7.5, -0.8, 0.8)
    cr.stroke()


def restart(cr):
    cr.arc(12, 12, 7, -TAU * 0.20, TAU * 0.70)
    cr.stroke()
    _poly(cr, (14.6, 2.9), (16.3, 5.4), (13.4, 6.9))
    cr.stroke()


def power(cr):
    cr.arc(12, 13, 7.2, -TAU / 4 + 0.75, 3 * TAU / 4 - 0.75)
    cr.stroke()
    _poly(cr, (12, 3.5), (12, 11))
    cr.stroke()


def plus(cr):
    _poly(cr, (12, 5.5), (12, 18.5))
    _poly(cr, (5.5, 12), (18.5, 12))
    cr.stroke()


def close(cr):
    _poly(cr, (6.5, 6.5), (17.5, 17.5))
    _poly(cr, (17.5, 6.5), (6.5, 17.5))
    cr.stroke()


def check(cr):
    _poly(cr, (5.5, 12.5), (10, 17), (18.5, 7.5))
    cr.stroke()


ICONS = {f.__name__: f for f in (logo, headphones, bluetooth, usb, jack, settings, back,
                                 volume, restart, power, plus, close, check)}
KIND_ICON = {"bluetooth": "bluetooth", "usb": "usb", "jack": "jack"}


class LineIcon(Gtk.Widget):
    __gtype_name__ = "AurootLineIcon"

    def __init__(self, name, size=20, stroke=1.6):
        super().__init__()
        self.icon, self.size, self.stroke = name, size, stroke
        self.set_size_request(size, size)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_can_target(False)
        self.set_accessible_role(Gtk.AccessibleRole.IMG)

    def set_icon(self, name):
        if name != self.icon:
            self.icon = name
            self.queue_draw()

    def do_snapshot(self, snapshot):
        w, h = self.get_width(), self.get_height()
        cr = snapshot.append_cairo(Graphene.Rect().init(0, 0, w, h))
        c = self.get_color()
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        s = min(w, h) / 24
        cr.translate((w - 24 * s) / 2, (h - 24 * s) / 2)
        cr.scale(s, s)
        cr.set_line_width(self.stroke / s if s else self.stroke)  # same pixel width at any size
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        ICONS.get(self.icon, headphones)(cr)

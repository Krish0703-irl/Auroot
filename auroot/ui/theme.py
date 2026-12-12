"""Design tokens, the stylesheet built from them, and the bundled fonts.

Every colour, size and radius the interface uses is defined once in TOKENS / SCALE and
exposed to the stylesheet as a CSS variable, so light and dark only swap values.
"""
import glob
import os

from gi.repository import Gdk, Gtk, PangoCairo

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "assets")

TOKENS = {
    "light": {
        "bg": "#F5F1E8",            # warm ivory
        "surface": "#FBF9F4",
        "surface-sunk": "#EDE8DD",
        "line": "#E1DACD",          # hairlines
        "line-strong": "#CBC2B3",
        "text": "#1E1C19",          # deep charcoal
        "text-2": "#69645B",        # secondary
        "text-3": "#9C968B",        # tertiary / disabled
        "accent": "#C4663A",        # muted orange
        "accent-hover": "#B05A31",
        "accent-soft": "#F2DFD2",
        "on-accent": "#FFF8F1",
        "positive": "#6C8C6F",      # sage
        "positive-soft": "#E2EADD",
        "shadow": "rgba(40, 30, 20, 0.07)",
    },
    "dark": {
        "bg": "#161513",
        "surface": "#1D1B19",
        "surface-sunk": "#121110",
        "line": "#2D2A26",
        "line-strong": "#403B35",
        "text": "#EDE7DC",
        "text-2": "#A29C91",
        "text-3": "#6E6961",
        "accent": "#D98250",
        "accent-hover": "#E59366",
        "accent-soft": "#3A2A20",
        "on-accent": "#1B1410",
        "positive": "#94B197",
        "positive-soft": "#24302A",
        "shadow": "rgba(0, 0, 0, 0.35)",
    },
}

SCALE = {
    "radius-s": "4px",     # checkboxes, chips
    "radius-m": "7px",     # buttons, inputs
    "radius-l": "10px",    # panels
    "control-h": "36px",
    "primary-h": "50px",
}

SANS = "Manrope, 'Manrope', sans-serif"
MONO = "'DM Mono', monospace"


def load_fonts():
    """Register the bundled fonts for this process only; nothing is installed."""
    fontmap = PangoCairo.FontMap.get_default()
    for path in sorted(glob.glob(os.path.join(ASSETS, "fonts", "*.ttf"))):
        try:
            fontmap.add_font_file(path)
        except Exception:
            pass  # fall back to system fonts


def install_icons():
    """Let the window find the app icon even when Auroot runs uninstalled."""
    Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(
        os.path.join(ASSETS, "icons"))


def _vars(theme):
    return "\n".join(f"  --{k}: {v};" for k, v in {**TOKENS[theme], **SCALE}.items())


STYLESHEET = """
window.auroot {
%(light)s
}
window.auroot.dark {
%(dark)s
}

/* ---- base ---------------------------------------------------------- */
window.auroot, window.auroot.background {
  background-color: var(--bg);
  color: var(--text);
  font-family: %(sans)s;
  font-size: 14px;
}
window.auroot * { outline-color: color-mix(in srgb, var(--accent) 60%%, transparent); }
window.auroot headerbar {
  background: var(--bg);
  box-shadow: none;
  border-bottom: 1px solid transparent;
  min-height: 52px;
  padding: 0 10px;
}
window.auroot headerbar.scrolled { border-bottom-color: var(--line); }
window.auroot headerbar windowcontrols button {
  min-height: 26px; min-width: 26px; padding: 0; margin: 0 2px;
  border: none; border-radius: 26px; background: transparent; color: var(--text-2);
}
window.auroot headerbar windowcontrols button:hover { background: var(--surface-sunk); color: var(--text); }
window.auroot scrolledwindow, window.auroot viewport, window.auroot stack { background: transparent; }
window.auroot scrollbar { background: transparent; border: none; }
window.auroot scrollbar slider { background: var(--line-strong); min-width: 4px; border-radius: 4px; }

/* ---- type ------------------------------------------------------------ */
.brand-mark { color: var(--accent); }
.device-row .dim { color: var(--text-3); }
.brand { font-weight: 800; font-size: 16px; letter-spacing: -0.2px; color: var(--text); }
.eyebrow { font-family: %(mono)s; font-size: 11px; letter-spacing: 1.2px; color: var(--text-2); }
.display { font-weight: 800; font-size: 32px; letter-spacing: -0.9px; color: var(--text); }
.lede { font-size: 15px; color: var(--text-2); }
.section-title { font-weight: 700; font-size: 13px; letter-spacing: 0.2px; color: var(--text); }
.section-meta, .mono { font-family: %(mono)s; font-size: 11.5px; color: var(--text-2); }
.caption { font-size: 12.5px; color: var(--text-2); }
.device-title { font-weight: 650; font-size: 15px; color: var(--text); }
.device-meta { font-family: %(mono)s; font-size: 11px; letter-spacing: 0.6px; color: var(--text-2); }
.empty-title { font-weight: 750; font-size: 18px; }
.settings-title { font-weight: 800; font-size: 24px; letter-spacing: -0.5px; }
.setting-label { font-weight: 600; font-size: 14px; }
.diag { font-family: %(mono)s; font-size: 11px; color: var(--text-2); }

/* ---- status dot ------------------------------------------------------- */
@keyframes breathe { from { opacity: 1; } to { opacity: 0.35; } }
.dot { min-width: 7px; min-height: 7px; border-radius: 7px; background: var(--text-3); }
.dot.ok { background: var(--positive); }
.dot.live { background: var(--positive); animation: breathe 1.4s ease-in-out infinite alternate; }
.dot.warn { background: var(--accent); }

/* ---- device list ------------------------------------------------------ */
.device-list { border-top: 1px solid var(--line); }
.device-row {
  padding: 16px 4px 16px 14px;
  border-bottom: 1px solid var(--line);
  border-left: 2px solid transparent;
  transition: background-color 180ms ease, border-color 180ms ease;
}
.device-row:hover { background: color-mix(in srgb, var(--surface-sunk) 55%%, transparent); }
.device-row.selected { border-left-color: var(--accent); }
.device-row.off .device-title { color: var(--text-2); }
.device-row.offline .device-title { color: var(--text-3); }
.device-row.offline .device-meta { color: var(--text-3); }
.icon-tile {
  min-width: 40px; min-height: 40px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-m);
  background: var(--surface);
  color: var(--text);
}
.device-row.selected .icon-tile { border-color: color-mix(in srgb, var(--accent) 55%%, var(--line-strong)); color: var(--accent); }
.device-row.offline .icon-tile { color: var(--text-3); background: transparent; }

/* chips */
.chip {
  font-family: %(mono)s; font-size: 10.5px; letter-spacing: 0.8px;
  padding: 3px 8px; border-radius: var(--radius-s);
  color: var(--text-2); background: var(--surface-sunk);
}
.chip.ok { color: var(--positive); background: var(--positive-soft); }
.chip.warn { color: var(--accent); background: var(--accent-soft); }

/* ---- controls --------------------------------------------------------- */
window.auroot checkbutton { padding: 0; }
window.auroot checkbutton check {
  min-width: 18px; min-height: 18px;
  border-radius: var(--radius-s);
  border: 1.5px solid var(--line-strong);
  background: var(--surface);
  box-shadow: none;
  transition: background-color 150ms ease, border-color 150ms ease;
}
window.auroot checkbutton check:checked {
  background: var(--accent); border-color: var(--accent); color: var(--on-accent);
}
window.auroot checkbutton check:disabled { opacity: 0.45; }

window.auroot scale { padding: 8px 0; min-height: 20px; }
window.auroot scale trough {
  min-height: 3px; border-radius: 3px; background: var(--line);
  border: none; box-shadow: none;
}
window.auroot scale highlight { background: var(--text); border-radius: 3px; min-height: 3px; }
window.auroot .device-row.selected scale highlight { background: var(--accent); }
window.auroot scale slider {
  min-width: 14px; min-height: 14px; margin: -6px;
  border-radius: 14px; background: var(--surface);
  border: 1.5px solid var(--line-strong);
  box-shadow: 0 1px 2px var(--shadow);
  transition: border-color 150ms ease;
}
window.auroot scale slider:hover { border-color: var(--text-2); }
window.auroot scale:disabled { opacity: 0.4; }

window.auroot button {
  font-family: %(sans)s;
  font-weight: 650; font-size: 13.5px;
  min-height: var(--control-h); padding: 0 14px;
  border-radius: var(--radius-m);
  background: transparent; color: var(--text);
  border: 1px solid var(--line-strong);
  box-shadow: none;
  transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}
window.auroot button:hover { background: var(--surface-sunk); }
window.auroot button:disabled { color: var(--text-3); border-color: var(--line); }
window.auroot button.flat, window.auroot button.icon {
  border-color: transparent; padding: 0 10px; color: var(--text-2);
}
window.auroot button.icon { min-width: 36px; padding: 0; }
window.auroot button.flat:hover, window.auroot button.icon:hover { color: var(--text); background: var(--surface-sunk); }
window.auroot button.link { border: none; padding: 0 6px; min-height: 28px; color: var(--accent); }
window.auroot button.link:hover { background: var(--accent-soft); }

window.auroot button.primary {
  min-height: var(--primary-h); padding: 0 28px;
  font-size: 15px; font-weight: 750; letter-spacing: 0.1px;
  background: var(--accent); color: var(--on-accent); border-color: var(--accent);
  box-shadow: 0 1px 2px var(--shadow), 0 6px 16px -10px var(--accent);
}
window.auroot button.primary:hover { background: var(--accent-hover); border-color: var(--accent-hover); }
window.auroot button.primary:disabled {
  background: var(--surface-sunk); border-color: var(--surface-sunk); color: var(--text-3); box-shadow: none;
}
window.auroot button.stop {
  min-height: var(--primary-h); padding: 0 28px; font-size: 15px; font-weight: 750;
  background: var(--text); color: var(--bg); border-color: var(--text);
}
window.auroot button.stop:hover { background: color-mix(in srgb, var(--text) 86%%, var(--bg)); }

window.auroot switch {
  min-width: 40px; min-height: 22px; border-radius: 22px; padding: 2px;
  background: var(--line-strong); border: none; box-shadow: none;
  transition: background-color 180ms ease;
}
window.auroot switch:checked { background: var(--accent); }
window.auroot switch slider {
  min-width: 18px; min-height: 18px; border-radius: 18px; margin: 0;
  background: var(--surface); box-shadow: 0 1px 2px var(--shadow); border: none;
}

window.auroot switch.small { min-width: 30px; min-height: 16px; border-radius: 16px; padding: 2px; }
window.auroot switch.small slider { min-width: 14px; min-height: 14px; border-radius: 14px; }

/* segmented control */
window.auroot .segmented { border: 1px solid var(--line-strong); border-radius: var(--radius-m); padding: 2px; }
window.auroot .segmented button {
  border: none; min-height: 30px; padding: 0 16px; font-weight: 600; color: var(--text-2);
  border-radius: 5px;
}
window.auroot .segmented button.active { background: var(--text); color: var(--bg); }

/* ---- surfaces ---------------------------------------------------------- */
.footer {
  background: var(--bg);
  border-top: 1px solid var(--line);
  padding: 14px 0 18px 0;
}
.banner {
  border: 1px solid color-mix(in srgb, var(--accent) 40%%, var(--line));
  background: color-mix(in srgb, var(--accent-soft) 60%%, var(--bg));
  border-radius: var(--radius-m);
  padding: 10px 14px;
}
.banner label { color: var(--text); font-size: 13px; }
.panel {
  border: 1px solid var(--line); border-radius: var(--radius-l);
  background: var(--surface);
}
.panel-row { padding: 14px 16px; border-bottom: 1px solid var(--line); }
.panel-row.last { border-bottom: none; }
.empty {
  border: 1px dashed var(--line-strong); border-radius: var(--radius-l);
  padding: 36px 24px;
}
.empty .art { color: var(--text-3); }
.steps label.num { font-family: %(mono)s; font-size: 11px; color: var(--accent); }
.diag-box { background: var(--surface-sunk); border-radius: var(--radius-m); padding: 10px 12px; }
.hairline { background: var(--line); min-height: 1px; }

tooltip { background: var(--text); color: var(--bg); border-radius: var(--radius-s); }
tooltip label { font-size: 12px; }
"""


def stylesheet():
    return STYLESHEET % {"light": _vars("light"), "dark": _vars("dark"), "sans": SANS,
                         "mono": MONO}


def install_css():
    provider = Gtk.CssProvider()
    errors = []
    provider.connect("parsing-error", lambda _p, _s, e: errors.append(e.message))
    provider.load_from_string(stylesheet())
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
    return errors

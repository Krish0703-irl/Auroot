"""Windows engine: VB-CABLE becomes the default output while listening, and its sound is
copied to every selected headphone through a per-headphone delay (see router.py).

Outside a session nothing is changed. If Auroot ever stops without restoring the default
output (a crash, a power cut), the next start puts it back.
"""
import time

from .. import config as cfgmod
from ..core import (CONNECTING, FAILING, FAILING_AFTER, LINK_GRACE_S, PLAYING,
                    RECONNECTING, STANDBY, WAITING, BaseEngine)
from .devices import CABLE_CAPTURE, CABLE_RENDER, WindowsState, is_cable

RESTORE_KEY = "windows_restore_default"   # saved while VB-CABLE is the default output
CABLE_URL = "https://vb-audio.com/Cable/"


def _default_backend():
    from . import wasapi
    return wasapi


def _default_router(log):
    from .router import Router
    return Router(log)


class WindowsEngine(BaseEngine):
    CAN_RESTART = True   # reopen a headphone's stream; works for every kind

    def __init__(self, config=None, save=cfgmod.save, clock=time.monotonic,
                 backend=None, router_factory=None):
        super().__init__(config, save, clock)
        self.backend = backend or _default_backend()
        self.router_factory = router_factory or _default_router
        self.router = None
        self.prev_default = None
        self.input_started = 0.0
        self.last_error = None
        self.state = WindowsState()
        self.cable_id = None
        self.recover_default()

    # --- reading devices -----------------------------------------------------
    def read_state(self):
        try:
            render = self.backend.list_endpoints(0)
            capture = self.backend.list_endpoints(1)
            default_id = self.backend.default_render_id()
        except Exception as e:
            self.log(f"reading audio devices failed: {e}")
            return self.state
        cable = next((ep for ep in render if is_cable(ep)
                      and CABLE_RENDER in (ep.get("name") or "")), None)
        has_capture = any(CABLE_CAPTURE in (ep.get("name") or "") for ep in capture)
        self.cable_id = cable["id"] if cable else None
        return WindowsState(render, default_id, cable_present=bool(cable and has_capture))

    def setup_problem(self):
        if self.state.cable_present:
            return None
        return ("Install VB-CABLE to start",
                "On Windows, Auroot collects your computer's sound through VB-CABLE, a free "
                "virtual audio cable. Install it once, restart your PC, then open Auroot again.",
                "Get VB-CABLE", CABLE_URL)

    def can_start(self):
        return self.setup_problem() is None and super().can_start()

    def recover_default(self):
        saved = self.config.get(RESTORE_KEY)
        if not saved:
            return
        self.state = self.read_state()
        if self.state.default_id and self.state.default_id == self.cable_id:
            try:
                self.backend.set_default_render(saved)
                self.log(f"restored the default output left by an earlier session: {saved}")
            except Exception as e:
                self.log(f"could not restore default output {saved}: {e}")
                return
        self.config.pop(RESTORE_KEY, None)
        self.save()

    # --- device actions ----------------------------------------------------
    def set_volume(self, sink_id, fraction):
        try:
            self.backend.set_volume(sink_id, fraction)
        except Exception as e:
            self.log(f"volume change failed for {sink_id}: {e}")

    def restart_device(self, key, done=None):
        sink = self.connected().get(key)
        if not sink or not self.router or sink["name"] not in self.router.outputs:
            return False
        self.log(f"restart audio: {sink['label']}")
        self.router.remove(sink["name"])
        self.tick()
        if done:
            done()
        return True

    def disconnect_device(self, address):  # not available on Windows
        pass

    def connect_device(self, address):
        pass

    # --- session -------------------------------------------------------------
    def start(self):
        if self.active:
            return True
        self.last_error = None
        self.state = self.read_state()
        if not self.can_start():
            return False
        st = self.state
        self.prev_default = (st.default_id if st.default_id != self.cable_id
                             else self.config.get(RESTORE_KEY))
        self.router = self.router_factory(self.log)
        try:
            self.router.start_input(CABLE_CAPTURE)
        except Exception as e:
            self.log(f"could not open {CABLE_CAPTURE}: {e}")
            self.last_error = "Couldn't open VB-CABLE. Restart your PC after installing it."
            self.router.close()
            self.router = None
            return False
        if self.prev_default:
            self.config[RESTORE_KEY] = self.prev_default
            self.save()
        try:
            self.backend.set_default_render(self.cable_id)
        except Exception as e:
            self.log(f"could not make VB-CABLE the default output: {e}")
        self.input_started = self._clock()
        self.active = True
        self.repairs.clear()
        self.session_keys.clear()
        self.log(f"session started; previous default output {self.prev_default}")
        self.tick()
        return True

    def stop(self):
        if self.router:
            self.router.close()
            self.router = None
        if self.active and self.prev_default:
            try:
                self.backend.set_default_render(self.prev_default)
            except Exception as e:
                self.log(f"could not restore default output: {e}")
        if self.active:
            self.config.pop(RESTORE_KEY, None)
            self.save()
            self.log(f"session stopped; restored default output {self.prev_default}")
        self.active = False

    def tick(self):
        st = self.state = self.read_state()
        self.remember(st)
        if not self.active or not self.router:
            return
        now = self._clock()
        if self.cable_id and st.default_id != self.cable_id:
            try:
                self.backend.set_default_render(self.cable_id)
            except Exception as e:
                self.log(f"could not keep VB-CABLE as default output: {e}")
        if not self.router.input_alive() and now - self.input_started > LINK_GRACE_S:
            self.log("VB-CABLE capture stopped; restarting it")
            try:
                self.router.restart_input()
            except Exception as e:
                self.log(f"capture restart failed: {e}")
            self.input_started = now
        self.session_keys.update(s["key"] for s in self.selected_sinks())
        want = self.delays(st.sinks)
        for name in list(self.router.outputs):
            if name not in want:
                self.router.remove(name)
                self.log(f"{name}: removed or deselected")
        for name, delay in want.items():
            sink = st.sinks[name]
            out = self.router.outputs.get(name)
            if out is not None and not out.alive() and now - out.started > LINK_GRACE_S:
                self.log(f"{sink['label']}: output stopped; reconnecting")
                self.router.remove(name)
                self.repairs.setdefault(sink["key"], []).append(now)
                out = None
            if out is None:
                try:
                    self.router.add(name, sink["device_name"], delay)
                    self.log(f"{sink['label']}: playing, delay {delay} ms")
                except Exception as e:
                    self.log(f"{sink['label']}: could not open output: {e}")
                    self.repairs.setdefault(sink["key"], []).append(now)
            elif out.delay_ms != delay:
                self.router.set_delay(name, delay)

    # --- status ----------------------------------------------------------------
    def status(self, device):
        if not self.active or not self.is_selected(device["key"]):
            return STANDBY
        if not device.get("connected"):
            return WAITING
        out = self.router.outputs.get(device["name"]) if self.router else None
        if out is not None and out.alive() and self.router.input_alive():
            return PLAYING
        repairs = self.recent_repairs(device["key"])
        if repairs >= FAILING_AFTER:
            return FAILING
        return RECONNECTING if repairs else CONNECTING

    def sync_status(self):
        sync = super().sync_status()
        if sync in ("in_sync", "syncing") and any(s.get("latency_estimated")
                                                  for s in self.selected_sinks()):
            return "estimated"  # Windows reports no Bluetooth delay; this is a typical value
        return sync

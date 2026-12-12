# Auroot architecture

Auroot is split into an audio engine and an interface. The engine changes the PipeWire
graph; the interface only displays state and forwards what the user asks for.

## Layers
```
 bin/auroot ──► ui/window.py  (AurootApp, AurootWindow: pages, navigation, refresh)
                     │  uses
                     ├─ ui/widgets.py  (DeviceRow, DelayRow, Banner, Clamp, helpers)
                     ├─ ui/icons.py    (LineIcon: Cairo-drawn icon set)
                     └─ ui/theme.py    (tokens → CSS variables, fonts)
                     │  calls
                     ▼
                  engine.py  (Engine: sessions, routing, sync, repair, statuses)
                     │  reads                      │  runs
                     ▼                             ▼
                  pipewire.py (PipeWireState)    pw-cli, pw-loopback, wpctl, pw-metadata,
                  config.py   (settings file)    pw-link, bluetoothctl
```
The interface never runs audio commands itself; it calls `Engine` methods and renders
`Engine.devices()`, `Engine.status()` and `Engine.sync_status()`.

## The audio graph during a session
```
 apps ──► Auroot (null sink, default output) ──monitor──┬─► pw-loopback (delay A) ─► headphone A
                                                         ├─► pw-loopback (delay B) ─► headphone B
                                                         └─► pw-loopback (delay C) ─► headphone C
```
- **Virtual output**: a `support.null-audio-sink` named `bt_multi_audio` (shown as
  "Auroot"), created through a `pw-cli` child. It disappears when that child exits.
- **Per headphone**: `pw-loopback -n bt-multi-<tag> -d <seconds> -C bt_multi_audio -P <sink>`
  capturing the monitor of the virtual output.
- **Delays**: Auto sync = slowest reported latency − own latency (capped at 500 ms).
  Manual delays are stored per device key.
- **Stray apps**: an app stream linked straight to a headphone is redirected with
  `pw-metadata <id> target.object bt_multi_audio`, and released on stop.
- **Lifetime**: every child gets `PR_SET_PDEATHSIG`, so nothing outlives Auroot even
  if it crashes. Stop/close terminates children, releases moved streams and restores the
  default output saved at Start.

Internal node names (`bt_multi_audio`, `bt-multi-…`) come from early prototypes and are kept so leftovers are still recognised.

## Device detection (`PipeWireState`)
From one `pw-dump`:
- `bluez5` devices → Bluetooth (key: MAC address; latency from the sink's Latency param;
  codec from the internal bluez node)
- `alsa` + `device.bus == usb` → USB / USB-C (key: ALSA card name)
- built-in `alsa` card only while its output is the headphone jack → Wired
  (UCM node/profile name, or the active Route on non-UCM cards)
- everything else (speakers, HDMI) is ignored.

## Engine lifecycle
| State | What runs | Default output |
|---|---|---|
| Idle (window open, not listening) | nothing; `tick()` only reads `pw-dump` every 2 s | unchanged |
| Listening | virtual output + one loopback per selected, connected headphone | Auroot |
| Stopped / closed | nothing | restored |

`tick()` while listening (every 2 s, plus quick re-ticks after actions):
1. restart the virtual output if its process exited; keep it the default output;
2. move stray app streams;
3. for each loopback, restart it if the device was deselected or removed, its delay
   changed, its process exited, the device's node id changed (reconnect / codec change)
   or it is still not linked after 4 s. Repairs are recorded per device;
4. start loopbacks for newly selected or reconnected headphones.

## Statuses
`Engine.status(device)`:
- `playing` only when the loopback process is alive, the virtual output exists and the
  loopback output is linked to that headphone's node;
- `connecting` (new), `reconnecting` (repaired in the last 30 s), `failing` (3+ repairs in
  30 s, still retrying), `waiting` (part of this session but disconnected), `standby`.
`Engine.sync_status()`: `in_sync`, `syncing`, `manual`, `estimated` (a Bluetooth
headphone reported no delay).

## Settings file
`~/.config/auroot.json` (settings files from pre-release names are read if it is missing):
`auto`, `delays` {key: ms}, `deselected` [keys], `known` {key: {label, kind, address}},
`theme`.

## Design system
`ui/theme.py` defines colour tokens for light and dark plus a size scale, emitted as CSS
custom properties on `window.auroot` (`.dark` swaps the values). GTK 4.16+ is needed
for CSS variables. Type: Manrope (interface) and DM Mono (technical details), registered
per process from `assets/fonts` via `PangoCairo.FontMap.add_font_file`. Icons are drawn
with Cairo in the current text colour, so they follow the theme.

## Dependencies
`python3-gi-cairo` (pycairo) for the icon set, and GTK ≥ 4.16 / Pango ≥ 1.56
for CSS variables and bundled fonts. Unchanged: PipeWire, WirePlumber, BlueZ, PyGObject.

## Platforms
`auroot/platform.py` picks the engine: `engine.Engine` (PipeWire) on Linux,
`windows.engine.WindowsEngine` on Windows. Both subclass `core.BaseEngine`, which holds
everything platform-neutral: selection, remembered devices, settings, Auto sync maths,
repair counting and sync status. Each engine declares what it can do (`CAN_CONNECT`,
`CAN_DISCONNECT`, `CAN_RESTART`) and can report a `setup_problem()` the interface shows.

## Windows engine
```
 apps ──► CABLE Input (made default) ──► CABLE Output (capture, 48 kHz, 10 ms blocks)
                                              │
                         ┌────────────────────┼────────────────────┐
                         ▼                    ▼                    ▼
                    DelayLine A          DelayLine B          DelayLine C
                         ▼                    ▼                    ▼
                 WASAPI stream A      WASAPI stream B      WASAPI stream C
```
- **Devices** (`windows/wasapi.py`, `windows/devices.py`): Core Audio endpoints with their
  enumerator (BTHENUM = Bluetooth, USB, HDAUDIO…) and form factor. Bluetooth hands-free
  endpoints, speakers, HDMI/DisplayPort, S/PDIF and VB-CABLE itself are excluded.
- **Default output**: switched to VB-CABLE through `IPolicyConfig` (what Windows' Sound
  panel uses). The previous default is saved in the settings file first, so a crash is
  undone on the next start.
- **Routing** (`windows/router.py`): one `sounddevice` input on *CABLE Output*; its callback
  writes each block into every headphone's `DelayLine`; one output stream per headphone
  reads its line. A newly connected headphone triggers a PortAudio rescan.
- **DelayLine** (`windows/delayline.py`): ring buffer holding delay + 40 ms cushion.
  Delay changes apply instantly; clock drift is corrected by skipping or repeating single
  frames once the fill strays 10 ms; large errors snap back at once.
- **Latency**: Windows reports none for Bluetooth, so Auto sync assumes 180 ms and shows
  "sync estimated".
- **Build**: `.github/workflows/windows.yml` installs GTK 4 + PyGObject from gvsbuild,
  runs the unit tests and a smoke test of the source and the PyInstaller build, and
  uploads `Auroot-windows-x64.zip` (attached to releases for `v*` tags).

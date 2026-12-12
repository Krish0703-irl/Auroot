<p align="center">
  <img src="assets/icons/hicolor/scalable/apps/io.github.krish0703_irl.Auroot.svg" width="96" alt="Auroot logo">
</p>

<h1 align="center">Auroot</h1>

<p align="center">
  <b>Listen together.</b> Play your computer's sound on several headphones at once, perfectly in time.<br>
  Bluetooth, USB-C and wired, in any mix, on Linux and Windows.
</p>

<p align="center">
  <a href="https://github.com/Krish0703-irl/Auroot/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Krish0703-irl/Auroot?color=C4663A&label=release"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-6C8C6F"></a>
  <img alt="Linux with PipeWire" src="https://img.shields.io/badge/linux-PipeWire-1E1C19">
  <img alt="Windows 10 and 11 (preview)" src="https://img.shields.io/badge/windows-preview-69645B">
  <img alt="GTK 4" src="https://img.shields.io/badge/GTK-4-69645B">
</p>

<p align="center">
  <img src="docs/images/hero.png" alt="Auroot choosing headphones in light mode and listening on three headphones in dark mode" width="900">
</p>

---

## Why Auroot?

Your computer plays sound through **one output at a time**. Want to watch a film with a friend, each
on your own headphones? The usual workarounds (combine-sinks, patchbays, config files)
take setup, break whenever a headphone reconnects, and ignore Bluetooth lag, so one pair
always sounds a little behind the other.

Auroot turns that into three steps:

```
Connect headphones   →   Select the ones you want   →   Start Listening
```

Everything else (routing, timing, reconnecting) happens automatically.

## Features

- 🎧 **Any headphones, any mix.** Bluetooth, USB / USB-C and the 3.5 mm jack, any brand.
- ⏱️ **Auto sync.** Bluetooth adds a delay that differs per headphone. Auroot reads each
  one's delay and holds the faster ones back so everyone hears the same moment.
- 🎚️ **Volume per headphone.** Each listener sets their own level, before or during listening.
- 🔁 **Repairs itself.** Headphones that reconnect, switch codec or lose their link are
  re-attached within seconds, without interrupting anyone else.
- ✅ **Honest status.** A headphone shows **Playing** only when audio is really reaching it.
- 🧠 **Remembers your headphones.** Disconnected ones stay listed, with one-click **Connect**.
- 🔇 **Never your speakers.** Laptop speakers and HDMI are never used.
- 🪶 **Nothing in the background.** Auroot only works while its window is open. Stop
  Listening (or closing it) puts your sound back exactly as it was.
- 🌗 **Light and dark themes**, and a layout that works from small windows to full screen.

## Screenshots

| Choose your headphones | Listening |
|---|---|
| <img src="docs/images/home.png" alt="Home screen: two connected headphones selected and a remembered one" width="420"> | <img src="docs/images/listening.png" alt="Listening on three headphones, all playing and in sync" width="420"> |
| **Settings** | **First run** |
| <img src="docs/images/settings.png" alt="Settings: auto sync, delay per headphone, Bluetooth restart and disconnect" width="420"> | <img src="docs/images/empty.png" alt="Empty state explaining how to connect headphones" width="420"> |

## Install

### Linux

**Requirements:** a Linux desktop with **PipeWire** (Ubuntu 22.10+, Fedora 34+ and most
current distributions), **BlueZ** for Bluetooth, and Python 3 with GTK 4:

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0
```

Then:

```bash
git clone https://github.com/Krish0703-irl/Auroot.git
cd Auroot
./install.sh
```

Open **Auroot** from your app menu, or run `auroot`.

- **Update:** `git pull` in the folder; the installed launcher uses it directly.
- **Uninstall:** `./install.sh --uninstall` (your settings in `~/.config/auroot.json` are kept).

Nothing is installed system-wide and no root access is needed; the fonts ship inside the app.

### Windows (preview)

Windows has no built-in way to combine outputs, so Auroot uses
**[VB-CABLE](https://vb-audio.com/Cable/)**, a free virtual audio cable, to collect your
computer's sound.

1. Install VB-CABLE (run `VBCABLE_Setup_x64.exe` as administrator → **Install Driver**),
   then restart your PC.
2. Download **Auroot-windows-x64.zip** from the
   [latest release](https://github.com/Krish0703-irl/Auroot/releases/latest) and extract it.
3. Double-click **Auroot.exe**. If Windows warns about an unknown app, choose
   **More info → Run anyway**.

While you listen, Auroot makes *CABLE Input* the default output and plays it on every
selected headphone; Stop Listening puts your previous output back (even after a crash,
the next start restores it). Settings live in `%APPDATA%\Auroot\auroot.json`.

Windows differences: Bluetooth delay isn't reported by Windows, so Auto sync uses a
typical value (fine-tune it in Settings), and Bluetooth connect/disconnect stays in
Windows Settings.

## How to use

1. **Connect** your headphones the usual way: Bluetooth settings, a USB-C port or the
   headphone jack. They appear in Auroot on their own.
2. **Select** the ones that should play. Click a row or its box, and set each volume.
3. Press **Start Listening**. Everything your computer plays now comes out of every
   selected headphone, in sync.
4. While listening you can change volumes, add or remove headphones, and watch each one's
   status. Press **Stop Listening** to return sound to your computer.

Leave **Auto sync** on (the switch next to Start Listening). If one headphone still sounds
slightly early, open **Settings** (the fader icon, top right) and nudge its delay.

## Troubleshooting

| Problem | What to do |
|---|---|
| A Bluetooth headphone shows *Playing* but is silent | **Settings → Bluetooth → Restart audio** |
| Sound breaks up on Bluetooth | Several headphones share one Bluetooth radio with Wi-Fi. Keep the laptop close, use 5 GHz Wi-Fi, or add a USB Bluetooth adapter |
| One headphone is early or late | Keep Auto sync on, or set that headphone's delay in **Settings → Timing** |
| A headphone is too quiet | Turn up the volume on the headphones themselves; reconnecting can reset their own level |
| My headphones don't appear | Make sure they're connected in your system settings first; Auroot lists only headphones, never speakers or HDMI |
| Something else | **Settings → Diagnostics → Show technical details → Copy**, and include it in an issue |

## How it works

```
 apps (browser, music, video)
            │
            ▼
   ┌──────────────────┐   a virtual output, made the system default while listening
   │      Auroot      │
   └────────┬─────────┘
            │ a copy of the sound
     ┌──────┼──────────────────┐
     ▼      ▼                  ▼
   delay   delay             delay      one PipeWire loopback per headphone:
     │      │                  │        delay = slowest headphone's latency − its own
     ▼      ▼                  ▼
 Bluetooth  USB-C            Wired
```

On Linux the virtual output is a PipeWire null sink with one loopback per headphone. On
Windows it is VB-CABLE, captured once and played to each headphone through its own
WASAPI stream and delay buffer. Every two seconds Auroot re-reads the devices and repairs
anything missing.
All helper processes are tied to the app, so nothing outlives it. Full details are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Project layout

```
bin/auroot             launcher (Linux); python -m auroot works everywhere
auroot/core.py         shared engine logic: selection, settings, sync maths, status
auroot/engine.py       Linux engine: PipeWire virtual output + loopbacks
auroot/pipewire.py     read-only view of the PipeWire graph
auroot/windows/        Windows engine: VB-CABLE capture, WASAPI outputs, delay buffers
auroot/config.py       settings (~/.config/auroot.json)
auroot/ui/             GTK 4 interface: window, components, icons, theme
assets/                app icons (hicolor theme, .ico) and bundled fonts
packaging/windows/     Windows build (PyInstaller) and its readme
docs/                  architecture notes and screenshots
tests/                 unit tests (no audio hardware needed)
```

Run the tests:

```bash
python3 -m unittest discover -s tests
```

## Roadmap

Next up: microphone-based sync calibration, automatic detection of silent Bluetooth links,
and a codec picker with a dropout-proof safe mode. See [ROADMAP.md](ROADMAP.md) and
[CHANGELOG.md](CHANGELOG.md).

## Known limits

- Linux with PipeWire, and Windows 10/11 with VB-CABLE (preview). No macOS yet.
- Sync uses the delay each headphone reports. It is close, and the delay slider covers the rest.
- Many Bluetooth headphones on one radio plus busy Wi-Fi can still cause dropouts.
- A Bluetooth link that is "connected but silent" looks normal to the computer, so it
  can't be detected automatically yet; **Restart audio** fixes it.

## License

Auroot is released under the [MIT License](LICENSE). The bundled Manrope and DM Mono fonts
are under the SIL Open Font License (see `assets/fonts/`).

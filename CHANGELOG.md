# Changelog

## 1.1.1 — Bluetooth and default-output fixes

### Fixed (Linux)
- **Bluetooth headphones going silent after a while.** When nothing played, the audio chain
  went idle and Bluetooth headphones released their audio link; some didn't play again when
  it was re-opened. While listening, Auroot now keeps the chain running so the link stays up.
- **Normal audio after closing Auroot.** Stopping used to pin the system's default output to
  whatever played before (often the laptop speakers), so headphones connected later no
  longer took over. Auroot now restores the exact choice that existed before (or none), and
  clears a pin left behind by an earlier session that didn't end cleanly.

## 1.1.0 — Auroot on Windows

- **Windows version**: Auroot runs on Windows 10/11. It uses the free VB-CABLE
  virtual cable to collect your computer's sound and plays it to each headphone through
  its own WASAPI stream and delay buffer (with clock-drift correction). Your previous
  default output is restored on stop, and on the next start after a crash. Built and
  smoke-tested automatically on Windows by GitHub Actions; download
  `Auroot-windows-x64.zip`.
- Shared engine logic moved to `auroot/core.py`; the interface hides actions a platform
  can't do (Bluetooth connect/disconnect on Windows) and explains missing VB-CABLE.

- **App icon everywhere**: a full icon set (16–512 px and SVG) is installed into your icon
  theme, and the app now uses the ID `io.github.krish0703_irl.Auroot`, so the menu, dock,
  app switcher and window all show Auroot's icon instead of a generic one.
- `install.sh` names the launcher after the app ID, adds search keywords, and cleans up
  launchers and icons from older installs; `--uninstall` removes all installed icons.

## 1.0.0 — First release

Auroot plays your computer's sound on several headphones at once, in sync.

### Features
- **Any headphones**: Bluetooth, USB / USB-C and the 3.5 mm jack, in any combination.
  Laptop speakers and HDMI are never used.
- **Three-step flow**: Connect → Select → Start Listening. Nothing changes your audio until
  you press Start Listening, and Stop Listening (or closing the window) restores your
  previous output.
- **Auto sync**: reads each headphone's reported delay and holds faster ones back to match
  the slowest. Switch it on or off right on the home screen; fine-tune each headphone's
  delay (0–500 ms) in Settings.
- **Per-headphone volume**, before and during listening.
- **Live listening screen**: elapsed time, sync state, honest per-headphone status
  (Playing / Connecting / Reconnecting / Trying again / Disconnected), add or remove
  headphones mid-session.
- **Self-repair**: reconnects, codec changes and broken links are repaired within seconds
  without interrupting the other headphones; apps stuck on one headphone are moved to all.
- **Plain-language notices** when a headphone drops out or keeps failing.
- **Remembered headphones** with Connect (Bluetooth) and Forget.
- **Settings**: Auto sync, delays, Restart audio and Disconnect for Bluetooth, Light/Dark
  theme, diagnostics log with Copy.
- **Design**: warm ivory / charcoal / muted orange / sage palette, bundled Manrope and DM Mono,
  custom line icons, light and dark themes, responsive from 360 px.
- **No background process**: nothing runs unless the window is open; child processes are
  tied to the app so nothing is left behind.
- `install.sh` / `install.sh --uninstall` for a per-user install; unit tests in `tests/`.

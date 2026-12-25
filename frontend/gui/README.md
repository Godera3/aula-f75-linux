# AULA F75 Control Center — GUI

Single-window PyQt6 control center for the AULA F75 keyboard: live 75%
keyboard preview, all 17 decoded lighting effects, colour, brightness,
colourful mode, wireless sleep, connection badge and battery. Built directly
on the repo's `aula_f75` library — no subprocesses, no CLI parsing.

More detail (control-by-control behaviour, live-data sources, known limits)
lives in [`frontend/README.md`](../README.md). This file covers running the
GUI.

## Requirements

- Python 3.10+ and PyQt6 — `pip install -r requirements.txt`
- `pyusb` for any real hardware access (also in `requirements.txt`)
- The udev rule `99-aula-f75.rules` installed (see below)

## Run

```bash
cd frontend/gui
./run.sh                      # normal run
./run.sh --demo wireless      # no hardware, fake 2.4G connection
```

`run.sh` picks the interpreter from `$AULA_PYTHON`, then a `.venv` / `venv`
next to it or in `../`, otherwise `python3`. Equivalent without the script:

```bash
python3 -m aula_f75_gui       # from frontend/gui/
```

The package inserts the repo root on `sys.path` itself, so it runs from a
checkout without installing anything.

## USB permission (udev rule)

The app runs unprivileged but needs write access to the keyboard's USB nodes
(`258a:010c` wired, `3554:fa09` dongle). Install the rule once:

```bash
sudo cp 99-aula-f75.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

A replug is not required. If the rule is missing, the keyboard is still
detected and the badge turns amber (**NO USB ACCESS**) with a toast pointing
back here. The GUI has no in-app install button — installing the rule is the
only privileged step, and it is done by hand.

## Demo mode (no hardware)

```bash
./run.sh --demo wired --battery 78
./run.sh --demo none                       # start disconnected
QT_QPA_PLATFORM=offscreen python3 -m aula_f75_gui \
    --screenshot out.png --state rainbow --demo wireless --battery 78
```

| Flag | Effect |
|---|---|
| `--demo wired\|wireless\|none` | fake a connection, nothing is ever sent to hardware |
| `--battery N`, `--charging` | demo battery level / charging state |
| `--screenshot out.png` | render the window to PNG and exit (needs `QT_QPA_PLATFORM=offscreen` headless) |
| `--state fixed-green\|rainbow\|colorful` | preset UI state (for screenshots) |
| `--press 0x07,0xE1` | ripple these HID usages before the shot |
| `--toast "text"` | show a toast in the screenshot |

`screenshots.sh` re-renders the four committed screenshots in `screenshots/`
offscreen.

## Battery

- **Wired**: feature report 0x06 — `SET [06 87 02 00 01 00 02 00]` (520 B),
  then poll `GET` until the board answers; level is `resp[8]`, status
  `resp[9]`. Polled every 5 minutes and on connect.
- **Dongle**: the cached level in feature 0x06 `byte[3]`, read over hidraw
  first (so usbhid stays bound and the knob keeps working) with a libusb
  fallback. Polled every 2 minutes.
- **Live**: unsolicited input reports `13 0a .. .. .. 05 <level>` on the
  vendor interface update the header the moment the board reports
  (`0xFF` = charging). Click the battery indicator to re-read it now.

## Wireless-only settings

Colour, brightness and sleep go through the 2.4G dongle's parameter
sequence; on a wired connection the preview still updates and a toast
explains nothing was sent. Colourful mode works on both (the wired path
patches the fixed-on fragment). Self Define (0x15) is wired-only and is
locked while on the dongle.

## Tests

```bash
cd frontend/gui && QT_QPA_PLATFORM=offscreen python3 -m pytest -q tests
```

No hardware or display needed.

## Code layout (`aula_f75_gui/`)

| File | Role |
|---|---|
| `app.py` | main window, state, debouncing, toasts, CLI flags |
| `backend.py` | the only hardware module: library calls, battery reads, sysfs scan, hidraw reader |
| `workers.py` | `DeviceWorker` (serial, coalescing job queue) and `MonitorWorker` (connection + live input), both `QThread` |
| `keyboard_preview.py` | QPainter 75% board with bloom, legends, ripples |
| `fx.py` | stateless per-key effect renderers |
| `widgets.py` | hand-painted widget kit |
| `theme.py` | colours, type and motion tokens |

`_legacy/` holds the retired pre-`aula_f75_gui` implementation for reference
only — see `_legacy/README.md`.

## License

GPLv3 — see `LICENSE`.

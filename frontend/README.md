# AULA F75 Control Center (PyQt6)

A single-window Linux control center for the AULA F75: live 75% keyboard
preview, all 17 decoded lighting effects, colour, brightness, colourful mode,
wireless sleep, connection badge and battery. Pure Python 3 + PyQt6, built on
the repo's `aula_f75` library. No web stack, no CLI subprocesses.

![Fixed On, green](gui/screenshots/01-fixed-on-green.png)

| Rainbow | Colorful | No keyboard |
|---|---|---|
| ![](gui/screenshots/02-rainbow.png) | ![](gui/screenshots/03-colorful.png) | ![](gui/screenshots/04-no-keyboard.png) |

## Run

```bash
cd frontend/gui
pip install -r requirements.txt      # PyQt6 + pyusb (or use a venv)
python3 -m aula_f75_gui              # or: ./run.sh
```

`run.sh` uses `$AULA_PYTHON` if set, otherwise a `venv` / `.venv` next to it
or in `frontend/venv`, otherwise `python3`. Python 3.10+.

Fonts: Inter is used if installed (`sudo apt install fonts-inter`), Barlow
Semi Condensed for headings if present; otherwise the system sans.

The app runs unprivileged. It relies on the udev rule `99-aula-f75.rules`
already being installed. If the keyboard is present but not writable, the
badge turns amber (**NO USB ACCESS**).

### Without hardware

```bash
./run.sh --demo wireless --battery 78     # fake 2.4G connection, nothing is sent
./screenshots.sh                          # re-render gui/screenshots/ offscreen
QT_QPA_PLATFORM=offscreen python3 -m aula_f75_gui --screenshot out.png \
    --state rainbow --demo wireless --battery 78
```

With no keyboard plugged in, the app starts normally, shows **NOT CONNECTED**
and tags the preview **PREVIEW ONLY**: every control still drives the preview,
but nothing is sent.

### Menu launcher (optional, nothing is installed for you)

```bash
cd frontend/gui
sed "s|@GUI_DIR@|$PWD|g" aula-f75-control.desktop.in \
    > ~/.local/share/applications/aula-f75-control.desktop
```

## What each control does

| Control | Hardware call | Notes |
|---|---|---|
| Effect cards | `aula_f75.set_effect(alias)` | Self Define is wired-only and is locked while on the dongle |
| Colour wheel / swatches / hex | `set_color(hex)` | Live preview while dragging; sent on release (debounced). Switches to Fixed On and clears Colorful, the same as the OEM app |
| Brightness 0–9 | `set_brightness(n)` | Sent on release. The library sends it through the dongle |
| Speed | none | **Preview only.** Effect speed isn't decoded in the protocol yet; the pill says so |
| Colorful | `set_colorful(on)` | Wired and dongle. It's a Fixed On variant, so the preview switches to Fixed On |
| Wireless sleep | `set_sleep(0x00 / 0x03 / minutes)` | Off / Default / Custom (1–255 min, debounced) |

The library implements colour, brightness and sleep for the 2.4G dongle only.
On a wired connection the preview still updates, and a toast explains why
nothing was sent.

Settings are remembered in `~/.config/aula-f75-linux/control-center.conf`
and restored at launch, because the keyboard can't report its current effect.

## Live data

* **Connection**: `/sys/bus/usb/devices` is polled every second (wired
  `258a:010c` takes priority over the dongle `3554:fa09`). The device is never
  opened for this.
* **Battery**:
  * Wired: feature report 0x06 (`06 87 02 00 01 00 02 00`); level is
    `resp[8]`, status `resp[9]`. Polled every 5 minutes and on connect.
  * Dongle: the cached level in feature 0x06 `byte[3]`. This is read through
    hidraw first, so usbhid stays bound, with a libusb fallback. Polled every
    2 minutes.
  * Live: unsolicited input report `13 0a .. .. .. 05 <level>` on the vendor
    interface (`0xff` = charging) updates the header immediately.
  * Click the battery to re-read it now.
* **Key mirroring**: when the toggle is on, key reports read from the
  keyboard's hidraw nodes flash and ripple the matching key in the preview.
  Boot-protocol reports are decoded exactly. The NKRO report 0x04 decoding is
  best-effort. Nothing is logged or stored.

Live listening uses hidraw on purpose. Claiming the interface with libusb
would detach usbhid and kill the knob and media keys. Writes and battery reads
go through the library's `device.Session`, which detaches briefly and then
restores usbhid. The hidraw reader reopens its nodes after each write.

## Code layout (`frontend/gui/aula_f75_gui/`)

| File | Role |
|---|---|
| `app.py` | Main window, state, debouncing, toasts, CLI flags (`--demo`, `--screenshot`) |
| `backend.py` | The only hardware module: library calls, battery reads, sysfs scan, hidraw reader + report decoding |
| `workers.py` | `DeviceWorker` (serial, coalescing job queue for all USB sessions) and `MonitorWorker` (connection + live input), both `QThread` |
| `keyboard_preview.py` | QPainter 75% board: bloom, rim light, shine-through legends, cross-fades, ripples |
| `fx.py` | Stateless per-key renderers for every effect (shared by the preview and the effect cards) |
| `widgets.py` | Hand-painted widget kit: cards, sliders, toggle, colour wheel, segmented control, stepper, battery, badge, toasts |
| `theme.py` | Colours, type and motion tokens |

Tests (no hardware needed):

```bash
cd frontend/gui && QT_QPA_PLATFORM=offscreen python3 -m pytest -q tests
```

## Known limits (from the protocol / library, not the GUI)

* Colour, brightness and sleep are dongle-only in `aula_f75`.
* Each parameter write sends the full captured 48-frame sequence with only its
  own field patched. A brightness write therefore also re-sends the colour
  stored in the capture, and a colour write re-sends the captured brightness.
  If one setting appears to reset the other on hardware, this is the cause.
  It is a library-level fix.
* The dongle's cached battery value only refreshes while the keyboard is
  awake and paired.

# aula-f75-linux

Linux driver and control tools for the AULA F75 mechanical keyboard (wired USB 258a:010c, wireless dongle 3554:fa09).

Reverse-engineered from the Windows OEM software via USB captures — protocol documentation lives in `PROTOCOL.md`.

## Features

- **16 lighting effects** — fixed, respire, rainbow, ripples, windmill, waterfall, etc.
- **Brightness** — levels 0-9 (wireless)
- **Color control** — fixed-on RGB (wireless)
- **Colourful mode** — toggle color-cycling variants
- **Sleep mode** — off / on with timeout (wireless)
- **Wired + wireless** — same commands, different transport (USB HID fragments vs 3-byte report sequences)

## Layout

```
aula_f75/           # Core package: device, protocol, effects, core logic
  fragments/        # Captured USB fragments (wired boot payloads, wireless sequences)
  cli_main.py      # `aula-f75` command-line entry point
cli/                # Legacy CLI (kept for reference)
frontend/gui/       # PyQt6 GUI
wired/ wireless/    # Original USB packet captures (.pcapng)
```

## Install

```bash
pip install --user -e .
```

Requires `pyusb` and udev permissions for the keyboard interfaces (see `frontend/gui/99-aula-f75.rules`). For reliable wireless control the included capture-based sequences assume the keyboard is already paired to the dongle.

## Usage

```bash
aula-f75 list                  # show all effects and sleep modes
aula-f75 rainbow               # set effect
aula-f75 color ff8800          # fixed color, hex RGB (wireless)
aula-f75 brightness 5          # 0-9 (wireless)
aula-f75 colorful on           # enable colorful mode (wireless)
aula-f75 sleep on 30           # sleep after 30 minutes (wireless)
aula-f75 sleep off             # disable sleep
```

## License

MIT

## Notes

- Wired mode sends the 52-fragment init sequence captured from the OEM software.
- Wireless mode replays patched 52-fragment sequences (`wireless_sequence.bin`).
- The kernel driver `usbhid` must be detached/reattached around transfers; the CLI handles this, with a root helper (`frontend/gui/99-aula-f75.rules`, `cli/restore-driver.sh`) as fallback.

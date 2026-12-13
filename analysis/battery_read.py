#!/usr/bin/env python3
"""Read the AULA F75 battery level over HID (wired or 2.4G dongle).

Protocol recovered from OemDrv.exe (AULA F75 Setup v2.0 20260514):
  CDevG5KB::ReadPower = FUN_0049a5c0 @ 0x49a5c0
  - SET_REPORT Feature, 520 bytes: [rid 87 02 00 01 00 02 00 ...zeros]
  - GET_REPORT Feature -> device echoes the 8-byte header, then:
        resp[8] = battery level (0-100), resp[9] = status byte
  - report id: 0x06 on the wired interface (258a:010c), 0x09 on the
    2.4G dongle (3554:fa09) - the OEM picks it from a caps field
    (0x18 -> 0x06, else 0x09).
  OEM charging decode (same function): charging = (b & 0xF0) != 0 and
  (b & 0x0F) == 0 for b = resp[9].

Usage:  python3 analysis/battery_read.py [wired|wireless|auto]
Requires the repo root on sys.path for aula_f75.device (or run from repo
root). No sudo needed (udev rule 99-aula-f75.rules).
"""
import sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import usb.core
from aula_f75 import device

READ_POWER = 0x87
REPORT_LEN = 520

def hx(b): return " ".join(f"{x:02x}" for x in b)

def set_feature(dev, rid, cmd, nread):
    buf = bytearray(REPORT_LEN)
    buf[0] = rid
    buf[1:8] = bytes([cmd, nread, 0, 1, 0, nread, 0])
    sent = dev.ctrl_transfer(0x21, 0x09, (0x03 << 8) | rid, device.VENDOR_IFACE, bytes(buf), 5000)
    if sent != REPORT_LEN:
        raise IOError(f"short SET_REPORT: {sent}/{REPORT_LEN}")

def get_feature(dev, rid):
    # wLength as int: pyusb returns the received bytes as an array. Passing a
    # preallocated buffer instead returns the byte count and leaves the buffer
    # untouched on some pyusb builds - which is how a zeroed response sneaks in.
    ret = dev.ctrl_transfer(0xA1, 0x01, (0x03 << 8) | rid, device.VENDOR_IFACE, REPORT_LEN, 5000)
    return bytes(ret)

def read_battery(dev, rid):
    """SET the query, then poll GET until the device has answered.

    The response is sticky per report id, but a GET issued too soon after
    the SET (~50 ms) still returns the previous (zeroed) buffer. Polling
    every 50 ms for up to 1 s sidesteps that race (observed live 2026-12-14).
    """
    set_feature(dev, rid, READ_POWER, 2)
    for _ in range(20):
        time.sleep(0.05)
        r = get_feature(dev, rid)
        if len(r) >= 10 and r[1] == READ_POWER and (r[8] or r[9]):
            return r
    return r

def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else None
    if kind == "auto":
        kind = None
    dev, found = device.find(kind)
    rid = 0x06 if found == "wired" else 0x09
    print(f"device: {found} {dev.idVendor:04x}:{dev.idProduct:04x} -> feature report 0x{rid:02x}")
    with device.Session(dev, found) as d:
        for i in range(3):
            r = read_battery(d, rid)
            print(f"resp[{len(r)}B]: {hx(r[:16])}")
            if len(r) >= 10:
                power, status = r[8], r[9]
                charging = (status & 0xF0) != 0 and (status & 0x0F) == 0
                print(f"  battery = {power}% (0x{power:02x})  status=0x{status:02x}  OEM-charging={charging}")
            time.sleep(0.2)

if __name__ == "__main__":
    main()

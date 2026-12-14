#!/usr/bin/env python3
"""Read the AULA F75 battery level over HID (wired or 2.4G dongle).

Protocol recovered from OemDrv.exe (AULA F75 Setup v2.0 20260514), see
analysis/BATTERY-RE-FINDINGS.md for the full evidence trail.

WIRED (258a:010c), verified live 2026-12-14:
  CDevG5KB::ReadPower = FUN_0049a5c0 @ 0x49a5c0
  - SET_REPORT Feature 0x06, 520 bytes: [06 87 02 00 01 00 02 00 ...zeros]
  - GET_REPORT Feature 0x06 -> echo header + resp[8] = level 0-100,
    resp[9] = status byte; OEM charging = (b&0xF0)!=0 and (b&0x0F)==0.

WIRELESS dongle (3554:fa09, Compx 2.4G), verified live 2026-12-14:
  - The OEM's report-id rule picks 0x09 for the dongle (caps != 0x18), but
    the dongle's interface-1 HID descriptor declares ONLY feature report
    0x06 (8 bytes) -> GET/SET feature 0x09 returns EPIPE. The 520-byte
    feature path does not exist on the dongle.
  - Feature report 0x06 (8 B) is a small command register: SET
    [06 87 02 00 01 00 02 00] then GET returns
    [06 87 02 64 64 64 59 35] - byte[1] echoes the last command, byte[3]
    holds the last cached level (0x64 = 100 % observed).
  - The live battery arrives as an UNSOLICITED input report 0x13 (20 B,
    interrupt IN ep 0x82 on interface 1) with layout
    [13 0a <slot> <??> <??> 05 <level> ... <cksum>]
    i.e. r[1]==0x0a, r[5]==0x05 (event "power"), r[6]=level, and
    r[6]==0xff means charging. Parsed by OemDrv.exe OnDeviceBehavior
    (FUN_0045b880 @ 0x45b880: event 5 -> nPower = wParam>>8, bCharging =
    (nPower==0xff), then FUN_0045bba0 "SetBattery"). Observed in pcaps:
    the sibling status event is 13 0a 01 00 04 02 <online> (event 2).

Usage:  python3 analysis/battery_read.py [wired|wireless|auto] [listen_seconds]
Requires the repo root on sys.path for aula_f75.device (or run from repo
root). No sudo needed (udev rule 99-aula-f75.rules).
"""
import sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import usb.core
import usb.util
from aula_f75 import device

READ_POWER = 0x87
REPORT_LEN = 520

def hx(b): return " ".join(f"{x:02x}" for x in b)

# ---------------------------------------------------------------- wired ----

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

def read_battery_wired(dev, rid=0x06):
    """SET the query, then poll GET until the device has answered.

    The response is sticky per report id, but a GET issued too soon after
    the SET (~50 ms) still returns the previous (zeroed) buffer. Polling
    every 50 ms for up to 1 s sidesteps that race (observed live 2026-12-14).
    """
    set_feature(dev, rid, READ_POWER, 2)
    r = b""
    for _ in range(20):
        time.sleep(0.05)
        r = get_feature(dev, rid)
        if len(r) >= 10 and r[1] == READ_POWER and (r[8] or r[9]):
            return r
    return r

# ------------------------------------------------------------- wireless ----

def find_interrupt_in(dev, iface):
    for cfg in dev:
        for intf in cfg:
            if intf.bInterfaceNumber != iface:
                continue
            for ep in intf:
                if (usb.util.endpoint_direction(ep.bEndpointAddress) == usb.util.ENDPOINT_IN
                        and (ep.bmAttributes & 0x03) == 0x03):
                    return ep.bEndpointAddress, ep.wMaxPacketSize
    return None, None

def read_battery_wireless(dev, listen_s):
    """Dongle 3554:fa09 path. Returns (level, charging, source) or raises."""
    iface = device.VENDOR_IFACE

    # 0) show why the OEM's rid-0x09 branch cannot work on this dongle
    try:
        dev.ctrl_transfer(0xA1, 0x01, (0x03 << 8) | 0x09, iface, 8, 1000)
        print("GET feature 0x09: unexpectedly OK (descriptor changed?)")
    except usb.core.USBError as e:
        print(f"GET feature 0x09 (OEM dongle rid): errno {e.errno} EPIPE - "
              "the dongle declares no feature report 0x09")

    # 1) feature report 0x06 (8 B): SET cmd 0x87, poll GET -> cached answer.
    #    byte[1] echoes the cmd, byte[3] = last cached level.
    buf = bytes([0x06, READ_POWER, 0x02, 0x00, 0x01, 0x00, 0x02, 0x00])
    dev.ctrl_transfer(0x21, 0x09, (0x03 << 8) | 0x06, iface, buf, 5000)
    cached = b""
    for _ in range(20):
        time.sleep(0.05)
        cached = bytes(dev.ctrl_transfer(0xA1, 0x01, (0x03 << 8) | 0x06, iface, 8, 1000))
        if len(cached) >= 8 and cached[1] == READ_POWER:
            break
    print(f"feature 0x06 GET (8B): {hx(cached)}  (byte[3] = cached level)")

    # 2) listen on the interrupt IN endpoint for the unsolicited battery
    #    report: 13 0a .. 05 <level> ..   (event 5 = power, per OEM)
    ep, maxpkt = find_interrupt_in(dev, iface)
    if ep is None:
        raise IOError(f"no interrupt IN endpoint on dongle interface {iface}")
    print(f"listening {listen_s:.0f}s on ep 0x{ep:02x} for input report 0x13 event 0x05 ...")
    usb.util.claim_interface(dev, iface)
    try:
        end = time.time() + listen_s
        saw_any = False
        while time.time() < end:
            try:
                r = bytes(dev.read(ep, maxpkt, timeout=500))
            except usb.core.USBError as e:
                if e.errno == 110:
                    continue
                raise
            saw_any = True
            if r and r[0] == 0x13:
                print(f"  IN 0x{ep:02x}: {hx(r)}")
                if len(r) > 6 and r[1] == 0x0A and r[5] == 0x05:
                    level = r[6]
                    charging = level == 0xFF
                    return level, charging, "input report 0x13 event 0x05 (live)"
    finally:
        usb.util.release_interface(dev, iface)

    if cached and len(cached) >= 4 and cached[3]:
        return cached[3], False, "feature 0x06 byte[3] (cached, keyboard may be asleep)"
    if not saw_any:
        raise IOError("no input reports at all on the dongle IN endpoint - "
                      "the keyboard is not communicating with the dongle "
                      "(asleep / unpaired / off). Press a key on the F75 and retry.")
    raise IOError("input traffic seen but no battery event 0x05 within the listen window")

# ----------------------------------------------------------------- main ----

def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else None
    if kind == "auto":
        kind = None
    listen_s = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    dev, found = device.find(kind)
    print(f"device: {found} {dev.idVendor:04x}:{dev.idProduct:04x}")
    with device.Session(dev, found) as d:
        if found == "wired":
            for i in range(3):
                r = read_battery_wired(d, 0x06)
                print(f"resp[{len(r)}B]: {hx(r[:16])}")
                if len(r) >= 10:
                    power, status = r[8], r[9]
                    charging = (status & 0xF0) != 0 and (status & 0x0F) == 0
                    print(f"  battery = {power}% (0x{power:02x})  status=0x{status:02x}  OEM-charging={charging}")
                time.sleep(0.2)
        else:
            try:
                level, charging, source = read_battery_wireless(d, listen_s)
            except IOError as e:
                print(f"WIRELESS READ FAILED: {e}")
                sys.exit(2)
            pct = "charging" if charging else f"{level}%"
            print(f"  battery = {pct}  (source: {source})")

if __name__ == "__main__":
    main()

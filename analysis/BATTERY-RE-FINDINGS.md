# AULA F75 — Battery read: reverse-engineering findings (2026-12-14)

Subagent hand-off for the battery goal of the AULA F75 project. All claims below
are either **observed** (live device or capture bytes, command given) or
**inferred** (static analysis of `OemDrv.exe`, function/address given). The two
are labelled per section.

## Verdict

- **Wired (`258a:010c`): battery read WORKS.** PASS evidence in §4.
  `06 87 02 00 01 00 02 00` (520-byte Feature report 0x06, SET then GET) →
  response `06 87 02 00 01 00 02 00 64 11` → **level = resp[8] = 0x64 = 100 %**,
  status byte = resp[9] = 0x11.
- **2.4G dongle (`3554:fa09`): the OEM code has an explicit dongle path for the
  same query — Feature report ID 0x09 instead of 0x06** (inferred, §3). Live
  verification is pending: the dongle was not plugged in during this session.
  Exact command to run when it is: `python3 analysis/battery_read.py wireless`.

## 1. Where the logic lives in the OEM binary (static, observed in Ghidra dump)

Target: `analysis/unpacked/app/OemDrv.exe`
(SHA-256 `1dfe4803efdbe14f66680f970a6d6f26108342fd49754234fa448dd0ebae44a7`).
Full decompile: `analysis/findings/decompiled-all.txt`.

| Function | Address | Role |
|---|---|---|
| `FUN_0049a5c0` (`CDevG5KB::ReadPower`) | `0x49a5c0` | **The F75 battery read.** decompiled-all.txt line 104358 |
| sibling above it (`CDevG5KB::AccessData`) | `~0x49a5a0` | generic read, cmd `0x82`, 6 bytes, line ~104300 |
| `FUN_00494820` (`CDev3632::ReadPower`) | `0x494820` | older device class, cmd `0x4a` via `FUN_004940f0`, line 99663 |
| `FUN_0049f1d0` (`CDevG5MS::ReadPower`) | `0x49f1d0` | mouse class: report 0x09, cmd 9, 1 byte, `0xff` = charging, line 108031 |
| `FUN_0045bba0` | `0x45bba0` | UI sink: `SetBattery: nPower=%x, bCharging=%d`, line ~61140 |
| `FUN_00498fb0` (`CDevG5KB::FindHIDDevice`) | `0x498fb0` | opens wired (usage page 0xff00, feature report 0x208) or dongle (0xff02, report 0x13, feature 0x208) interface |
| vftable selection | ~line 8787 (addr ~`0x40be67`) | device type `0x18` or `0x1a` → `CDevG5KB::vftable` |

`Dev/kb/fr/KB.ini` for the F75: `VID=0x258a PID=0x010C`,
`VID_Wireless=0x3554 PID_Wireless=0xfa09`, **`ShowPower=0`** — the OEM UI never
polls/displays battery for this model, which is why the June 2026 pcaps contain
zero battery traffic (verified: every data frame in all wired/wireless pcaps is
host→device, first byte `0x06` or `0x13`; no GET_REPORT responses captured).
The firmware still answers the query — proven live below.

## 2. Protocol (inferred from `FUN_0049a5c0`, then confirmed live)

Request — SET_REPORT, Feature type, 520 bytes (0x208), interface 1:

```
bmRequestType=0x21  bRequest=0x09 (SET_REPORT)  wValue=(0x03<<8)|rid  wIndex=1
buf[0]=rid  buf[1]=0x87 (ReadPower)  buf[2]=2  buf[3]=0  buf[4]=1  buf[5]=seq(0)  buf[6]=2  buf[7]=0  rest 0
```

Response — GET_REPORT Feature, same `wValue`/`wIndex` (`bmRequestType=0xA1`,
`bRequest=0x01`): the device echoes the 8-byte header and appends the data
(short packet, 10 bytes observed):

```
resp[0:8] = 06 87 02 00 01 00 02 00        (echo)
resp[8]   = battery level 0-100           (OEM: *param_2 = resp[8])
resp[9]   = status byte                   (OEM charging rule below)
```

Report-ID selection, straight from the decompile
(`buf[0] = ((*(caps+0x18) != 0x18) - 1U & 0xfd) + 9`):

- field == 0x18 (wired interface) → **report 0x06**
- otherwise (0x1a, the dongle interface — same field checked `== 0x1a` at
  decompiled-all.txt line 105729) → **report 0x09**

OEM charging decode from `FUN_0049a5c0`:
`charging = (b & 0xF0) != 0 and (b & 0x0F) == 0` with `b = resp[9]`.
Observed on wired: `b = 0x11` → OEM rule says not-charging (battery full on USB
power — plausible). The same rule in `CDev3632::ReadPower` uses bits 0xF000/0xF00
of the 2-byte response. Wireless reads (discharging, level < 100) are needed to
pin the semantics of the low nibble — next probe.

Sibling command `0x82` (AccessData, 6 bytes) returns
`06 82 06 00 01 00 06 00 | 00 10 00 00 00 00` — data at offset 8, not battery
(identity/FW-ish; unidentified).

## 3. Live evidence — wired PASS

Device present: `Bus 001 ... 258a:010c BY Tech Gaming Keyboard` (interface 1 =
`hidraw5`, Feature report 0x06 = 520 bytes per its HID descriptor).

Command:

```
cd /home/gabriel/github-repos/aula-f75-linux && python3 analysis/battery_read.py wired
```

Output (2026-12-14, run twice, identical):

```
device: wired 258a:010c -> feature report 0x06
resp[10B]: 06 87 02 00 01 00 02 00 64 11
  battery = 100% (0x64)  status=0x11  OEM-charging=False
resp[10B]: 06 87 02 00 01 00 02 00 64 11
  battery = 100% (0x64)  status=0x11  OEM-charging=False
resp[10B]: 06 87 02 00 01 00 02 00 64 11
  battery = 100% (0x64)  status=0x11  OEM-charging=False
```

PASS: level 100 % (0x64) at resp[8], status 0x11 at resp[9], stable across reads
and across processes. Post-run health check: device still at the same address,
`usbhid` bound to `1-1:1.0/1.1/1.2`, `hidraw4`/`hidraw5` present — no driver
damage, no re-enumeration.

Observed transport quirks (all live):

- Report **0x09 on wired STALLs** (EPIPE) — the 0x09 branch is the dongle's.
- GET_REPORT Input 0x06 (7 B) / 0x03 (3 B) STALL — no async input channel answers.
- GET Feature without a preceding SET returns the **sticky cached** response of
  the last SET (observed returning the previous `0x82` response).
- A GET issued ~50 ms after the SET can still return the zeroed buffer; poll the
  GET (the PoC does) or sleep ≥ 200 ms.
- `hidraw` `HIDIOCSFEATURE` fails EINVAL at every length on this kernel — use
  **libusb control transfers** (as the existing `aula_f75` tool does), not hidraw
  ioctls.
- pyusb gotcha: for GET, pass `wLength` as an **int** and use the returned
  array. Passing a preallocated buffer returns the byte count on this pyusb
  build and leaves the buffer untouched → reads as all zeros.
- Caution: a SET with `wLength` larger than the report size (sent 8 B to the 5 B
  report 0x05 during probing) made the device re-enumerate (USB reset). It
  recovered by itself with `usbhid` rebound, but do not probe wrong lengths.

## 4. Wireless (dongle) answer

**Inferred (static):** yes, the dongle supports the battery query —
`CDevG5KB::ReadPower` selects report **0x09** when the opened interface is the
dongle one (caps field 0x1a), with the identical 520-byte `87 02 00 01 00 02 00`
payload and the same resp[8]/resp[9] layout. `KB.ini` lists the dongle VID/PID
for this model and `FindHIDDevice` has a wireless match (usage page 0xff02,
report 0x13, feature report 0x208).

**Not yet observed live** — the dongle (`3554:fa09`) was not connected during
this session. When it is plugged in:

```
cd /home/gabriel/github-repos/aula-f75-linux && python3 analysis/battery_read.py wireless
# expected request:  09 87 02 00 01 00 02 00 ... (520 B, wValue=(0x03<<8)|0x09)
# expected response: 09 87 02 00 01 00 02 00 <level> <status>   (level at [8])
# also: cat /sys/class/hidraw/hidraw*/device/report_descriptor for the 3554:fa09
#       interface to confirm a 0x09 feature report of 0x208 bytes exists
```

## 5. Scope items 2 and 3

- **Color / colorful on the 2.4G dongle:** already implemented in the tool
  (`protocol.patch_color` = wireless frame 1 bytes 12–14;
  `patch_colorful` = frame 42 byte 8, 0x47/0x40) and decoded from the
  2026-06-30 `color_change` / `colorful_on/off` pcaps. Live UX validation on
  `3554:fa09` is blocked on hardware — the dongle was not plugged in.
  Nothing new to reverse here.
- **Wired fixed/static color as a live param:** **not present in the captures.**
  Observed: all 16 standard-effect wired `*_frag0.bin` are byte-identical
  (md5 `732dbcc7`) — frag0 is a stock image/palette, not a per-effect color
  carrier. Only `17_self_define_frag0.bin` differs (sub-type `0x06`, sparse
  per-key data, largely zeros — layout not decoded). Known wired live-param
  that does exist: frag2 byte `0x43` = 0x47/0x40 colorful toggle (already in
  the tool). A real wired color change would need either a fresh OEM capture
  (Windows VM, currently removed) or visual-guided frag0/self-define probing.
  Left as-is; no evidence it is a simple live param.

## 6. PoC

`analysis/battery_read.py` (added in this commit) — self-contained, uses the
repo's `aula_f75.device` Session (detaches/reattaches usbhid on interface 1,
typing unaffected), no sudo (udev rule `99-aula-f75.rules`). Run from the repo
root: `python3 analysis/battery_read.py [wired|wireless|auto]`.

## 7. Next probes

1. Plug in the 2.4G dongle → `python3 analysis/battery_read.py wireless`;
   compare level/status while discharging vs charging; dump the dongle
   interface-1 report descriptor to confirm report 0x09 / 0x208.
2. Decode status byte semantics: expect e.g. 0x10 = charging, 0x00/low values
   = discharging at level < 100 (OEM rule: charging ⟺ high nibble set, low
   nibble clear).
3. Identify the 6-byte `0x82` AccessData payload (`00 10 00 00 00 00` wired).
4. Optional: `CDev3632` cmd `0x4a` path for older AULA keyboards.

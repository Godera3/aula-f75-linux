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
- **2.4G dongle (`3554:fa09`): the feature-report path does NOT exist on the
  dongle — verified live (§4). The OEM's rid rule picks 0x09 for the dongle, but
  the dongle's interface-1 descriptor declares only feature report **0x06
  (8 bytes)**, so rid 0x09 returns EPIPE. Battery over 2.4G arrives as an
  **unsolicited input report `13 0a .. 05 <level> ..`** (event 5 = power,
  level at byte 6, `0xff` = charging) on interrupt IN ep 0x82 — parsed by
  OemDrv.exe `OnDeviceBehavior` `FUN_0045b880`. The dongle's feature 0x06
  caches the last level at byte[3] (`06 87 02 64 64 64 59 35`, 0x64 = 100 %).
  Command: `python3 analysis/battery_read.py wireless [listen_seconds]`.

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

## 4. Wireless (dongle 3554:fa09) — live verified 2026-12-14

Dongle present as `Bus 001 Device 008: ID 3554:fa09 Compx 2.4G Wireless Receiver`
(`/sys/bus/usb/devices/1-5`). Two interfaces, neither usbhid-bound at probe time:

- iface 0: boot-keyboard-like, ep 0x81 IN 8 B, 77-byte descriptor (no report IDs)
- iface 1: vendor, ep 0x82 IN 25 B, 218-byte descriptor (dumped live via
  `ctrl_transfer(0x81, 0x06, 0x2200, iface, 255)`):

```
06 02 ff 09 02 a1 01 85 13 ... 81 00 09 02 91 00 c0   <- input 0x13 (19 B) + output 0x13 (19 B)
05 0c 09 01 a1 01 85 05 ...                            <- consumer input 0x05 (2 B)
05 01 09 80 a1 01 85 03 ...                            <- 1-byte input 0x03
05 01 09 06 a1 01 85 04 ... 81 02 ...                 <- keyboard input 0x04 (0xa0 bits)
05 01 09 02 ... 85 07 ... 81 06 ...                   <- mouse input 0x07 (6 B)
06 04 ff 09 02 a1 01 85 06 09 02 15 00 26 ff 00 75 08 95 07 b1 02 c0
                                                    <- FEATURE 0x06, 7 data bytes (8 B total) — the ONLY feature report
```

**Observed live (all commands are libusb control transfers on iface 1,
wIndex=1, run 2026-12-14, dongle at bus 1 addr 8):**

| probe | result |
|---|---|
| GET feature rid 0x09 (OEM dongle rid), any length | **EPIPE (errno 32)** on iface 0 and 1 — report does not exist |
| GET feature rid 0x06, wLength 8/16/20/25/64/520 | `06 87 02 64 64 64 59 35` (+ `f3` beyond byte 8) — stable over 240 s |
| SET feature 0x06, 8 B, cmd sweep 0x00–0x12 | all OK; GET then echoes the cmd at byte[1]: `06 <cmd> 02 64 64 64 59 35` |
| SET feature 0x06, 520 B (OEM length) | **Errno 110 timeout** — wrong length for this 8 B report (do not retry) |
| GET feature rid 0x03 / 0x05 | `03 00` / `05 00 00` OK |
| GET feature rids 0x01,0x02,0x04,0x07,0x08,0x0a–0x0c | EPIPE |
| idle IN 0x82 | sparse status frames `13 0a 01 00 04 02 01 00...00 25` (checksum = sum of bytes 0..18 & 0xff; 0x13+0x0a+01+00+04+02+01 = 0x25 ✓) and once `... 04 02 00 ... 24` |
| output report 0x13 (SET_REPORT wValue=0x0213, 20 B, e.g. `13 0a 01 00 04 05 00 ...` / light-effect `13 09 25 ...`) | ACKed (20 B), no IN response while the keyboard is asleep |
| 150 s capture on ep 0x81+0x82 while keys were pressed on the F75 | **zero frames** — the keyboard was not communicating with this dongle at that time |

Interpretation of feature 0x06: byte[1] = echo of the last SET command,
byte[2] = 0x02 constant, bytes[3..7] = `64 64 64 59 35` constant across all
commands and over minutes — byte[3] = 0x64 = 100 % matches the keyboard's
full charge seen wired, so this is the dongle's **cached last battery level**,
but it is not refreshed while no keyboard answers, so treat it as "last known".

**Where the live wireless battery actually comes from (inferred, static):**
`OemDrv.exe` reads 20-byte input reports on the dongle interface
(`ServiceThread_Combo` `FUN_00497750` → parser `FUN_00497630`,
decompiled-all.txt line ~101850): frames with byte[1] == 0x0a are status
events posted as message 0x7eb with wParam = byte[5] | byte[6]<<8. The handler
`OnDeviceBehavior` `FUN_0045b880` @ 0x45b880 (line ~61001) decodes:

- event **2** → online flag = byte[6] (observed live: `13 0a 01 00 04 02 01 ...`)
- event **5** → `nPower = byte[6]`, `bCharging = (byte[6] == 0xff)`, then
  `FUN_0045bba0` logs `SetBattery: nPower=%x, bCharging=%d` and repaints the
  tray icon. So the battery frame is **`13 0a <slot> .. 05 <level> .. <cksum>`**.

No event-05 frame appears in any pcap (all wireless pcaps contain only
`13 0a 01 00 04 07 ..` status + `13 04/44 0a ..` key data + `13 09 25 ..`
light-effect frames — because `KB.ini` has `ShowPower=0`), and none was seen
live because the keyboard was asleep/unpaired during the captures. Capturing
one needs the F75 awake on 2.4G — see the verification card in §8.

Command and output (2026-12-14, keyboard asleep, dongle live):

```
$ python3 analysis/battery_read.py wireless 8
device: wireless 3554:fa09
GET feature 0x09 (OEM dongle rid): errno 32 EPIPE - the dongle declares no feature report 0x09
feature 0x06 GET (8B): 06 87 02 64 64 64 59 35  (byte[3] = cached level)
listening 8s on ep 0x82 for input report 0x13 event 0x05 ...
  IN 0x82: 13 0a 01 00 04 02 01 00 00 00 00 00 00 00 00 00 00 00 00 25
  battery = 100%  (source: feature 0x06 byte[3] (cached, keyboard may be asleep))
exit=0
```

With the keyboard awake the same command should additionally print the live
event-05 frame and prefer it over the cached value.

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

1. Wake the F75 on 2.4G (power switch on, 2.4G mode, keypress produces
   `13 44/13 04` frames on ep 0x82) → `python3 analysis/battery_read.py wireless 60`
   → expect an `13 0a .. 05 <level> ..` frame; compare level with feature-0x06
   byte[3] cache and with the wired read while discharging vs charging.
2. Decode status byte semantics on wired: expect e.g. 0x10 = charging
   (OEM rule: charging ⟺ high nibble set, low nibble clear); observed 0x11 at 100 %.
3. Identify the 6-byte `0x82` AccessData payload (`00 10 00 00 00 00` wired).
4. Event 7 status frame (`13 0a 01 00 04 07 00 ..`, seen in sleep pcaps) —
   unhandled by OnDeviceBehavior; probably sleep/offline notification.
5. Optional: `CDev3632` cmd `0x4a` path for older AULA keyboards.

## 8. Verification card (wireless live battery frame)

- `WAIT FOR:` F75 awake and paired to the dongle — a keypress must produce
  `13 44/13 04 ...` frames on ep 0x82 (currently it does not: keyboard asleep/off).
- `DO:` `cd /home/gabriel/github-repos/aula-f75-linux && python3 analysis/battery_read.py wireless 60`
- `PASS:` output contains `IN 0x82: 13 0a .. 05 <level> ..` and
  `battery = <level>% (source: input report 0x13 event 0x05 (live))`, and the
  level matches feature-0x06 byte[3].
- `UNDO:` none — read-only (control transfers + interrupt reads only; the
  PoC releases the interface and Session restores usbhid).

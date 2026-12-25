"""
backend.py
==========
The only module in the GUI that touches the keyboard.

* Writes go through the shared ``aula_f75`` library's public functions
  (``set_effect``, ``set_color``, ``set_brightness``, ``set_colorful``,
  ``set_sleep``). No subprocesses, no CLI.
* Read-only queries that the library does not offer yet live here, built on
  the library's own ``device.find`` / ``device.Session``:
    - battery level (wired feature report 0x06 / dongle cached byte[3])
    - connection detection from sysfs (never opens the device)
    - hidraw discovery + decoding of unsolicited input reports
      (battery event 0x13/0x0a/0x05 and key presses) for live updates.
  Byte layouts follow analysis/BATTERY-RE-FINDINGS.md.

Everything here is blocking and must be called from a worker thread.
"""
from __future__ import annotations

import fcntl
import glob
import importlib.util
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# ------------------------------------------------------------ library load --
def _find_repo_root() -> Path | None:
    env = os.environ.get("AULA_F75_ROOT")
    if env and (Path(env) / "aula_f75" / "__init__.py").exists():
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "aula_f75" / "__init__.py").exists() and (parent / "aula_f75" / "effects.py").exists():
            return parent
    return None


REPO_ROOT = _find_repo_root()
if REPO_ROOT is not None and str(REPO_ROOT) not in sys.path:
    # The GUI lives in frontend/gui/ but the library lives at the repo root;
    # put the root on the path so `aula_f75` resolves however the app is
    # launched (run.sh, -m, or a desktop file).
    sys.path.insert(0, str(REPO_ROOT))
_stale = sys.modules.get("aula_f75")
if _stale is not None and not hasattr(_stale, "__path__"):
    del sys.modules["aula_f75"]

lib = None
LIB_ERROR: str | None = None
try:
    import aula_f75 as lib  # type: ignore[no-redef]
    from aula_f75 import device as _device
except Exception as exc:  # pyusb missing, repo not found, ...
    if isinstance(exc, ImportError) and "usb" in str(exc):
        LIB_ERROR = "pyusb is not installed (pip install pyusb)"
    elif REPO_ROOT is None:
        LIB_ERROR = "aula_f75 package not found (set AULA_F75_ROOT to the repo root)"
    else:
        LIB_ERROR = f"{type(exc).__name__}: {exc}"
    _device = None


def _load_effects_module():
    """The effect table is pure data; load it even if pyusb is missing."""
    if lib is not None:
        return lib.effects
    if REPO_ROOT is None:
        return None
    spec = importlib.util.spec_from_file_location("_aula_effects", REPO_ROOT / "aula_f75" / "effects.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_aula_effects"] = mod
    spec.loader.exec_module(mod)
    return mod


_effects = _load_effects_module()


@dataclass(frozen=True)
class EffectInfo:
    code: int
    name: str
    alias: str
    wired_only: bool


if _effects is not None:
    EFFECTS = [EffectInfo(e.code, e.name, e.cli_alias, e.code not in _effects.WIRELESS_CAPABLE)
               for e in _effects.EFFECTS]
else:  # last-resort fallback so the UI can still render
    EFFECTS = [EffectInfo(0x01, "Fixed On", "fixed-on", False)]

EFFECT_BY_CODE = {e.code: e for e in EFFECTS}

WIRED = ("258a", "010c")
WIRELESS = ("3554", "fa09")

# ------------------------------------------------------------------ errors --
class BackendError(Exception):
    pass


def friendly_error(exc: Exception) -> str:
    name = type(exc).__name__
    msg = str(exc) or name
    if name == "WirelessNotFound":
        return "Needs the 2.4G dongle — this setting is only decoded for wireless"
    if name in ("WiredNotFound", "DeviceNotFound"):
        return "Keyboard not found — plug in the cable or the 2.4G dongle"
    if name == "DeviceBusy":
        return "Keyboard busy — another program holds the interface"
    if "Access denied" in msg or "Errno 13" in msg:
        return "No USB permission — check the 99-aula-f75.rules udev rule"
    if "timed out" in msg.lower() or "Errno 110" in msg:
        return "Keyboard did not answer (timeout) — is it asleep?"
    return msg


def _require_lib():
    if lib is None:
        raise BackendError(f"aula_f75 library unavailable ({LIB_ERROR})")


# ------------------------------------------------------------------ writes --
def apply_effect(alias: str) -> None:
    _require_lib()
    lib.set_effect(alias)


def apply_color(hex_color: str) -> None:
    _require_lib()
    lib.set_color(hex_color.lstrip("#"))


def apply_brightness(level: int) -> None:
    _require_lib()
    lib.set_brightness(int(level))


def apply_colorful(on: bool) -> None:
    _require_lib()
    lib.set_colorful(bool(on))


def apply_sleep(value: int) -> None:
    """0x00 = off, 0x03 = default timeout, otherwise minutes (1-255)."""
    _require_lib()
    lib.set_sleep(int(value))


# --------------------------------------------------------- connection scan --
@dataclass(frozen=True)
class Connection:
    kind: str            # "wired" | "wireless" | "none" | "no_permission"
    sysfs: str = ""      # e.g. /sys/bus/usb/devices/1-5
    detail: str = ""


def _read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def scan_connection() -> Connection:
    """sysfs-only detection: never opens the device, cheap enough to poll."""
    found: dict[str, Path] = {}
    for d in glob.glob("/sys/bus/usb/devices/*"):
        p = Path(d)
        vid, pid = _read(p / "idVendor"), _read(p / "idProduct")
        if (vid, pid) == WIRED:
            found.setdefault("wired", p)
        elif (vid, pid) == WIRELESS:
            found.setdefault("wireless", p)
    for kind in ("wired", "wireless"):  # wired preferred, like device.find()
        p = found.get(kind)
        if p is None:
            continue
        try:
            node = Path(f"/dev/bus/usb/{int(_read(p / 'busnum')):03d}/{int(_read(p / 'devnum')):03d}")
        except ValueError:
            return Connection(kind, str(p))
        if node.exists() and not os.access(node, os.R_OK | os.W_OK):
            return Connection("no_permission", str(p), f"{kind}: {node} not writable")
        return Connection(kind, str(p), str(node))
    return Connection("none")


# --------------------------------------------------------------- hidraw io --
@dataclass(frozen=True)
class HidrawNode:
    path: str
    interface: int
    kind: str


def find_hidraw_nodes(kind: str) -> list[HidrawNode]:
    """hidraw nodes belonging to the keyboard, with their USB interface number."""
    vid, pid = WIRED if kind == "wired" else WIRELESS
    tag = f"0003:{vid.upper()}:{pid.upper()}"
    out = []
    for d in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            real = Path(os.path.realpath(Path(d) / "device"))
        except OSError:
            continue
        if not real.name.upper().startswith(tag):
            continue
        intf = real.parent.name            # e.g. "1-5:1.1"
        try:
            iface = int(intf.rsplit(".", 1)[1])
        except (IndexError, ValueError):
            iface = -1
        out.append(HidrawNode(f"/dev/{Path(d).name}", iface, kind))
    return out


def _ioc(direction: int, typ: int, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (typ << 8) | nr


def hidraw_get_feature(path: str, report_id: int, length: int) -> bytes:
    """HIDIOCGFEATURE on a hidraw node (no driver detach needed)."""
    buf = bytearray(length)
    buf[0] = report_id
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        n = fcntl.ioctl(fd, _ioc(3, ord("H"), 0x07, length), buf, True)
    finally:
        os.close(fd)
    return bytes(buf[: n if isinstance(n, int) and n > 0 else length])


# ----------------------------------------------------------------- battery --
@dataclass(frozen=True)
class Battery:
    level: int | None          # 0-100, None if unknown
    charging: bool
    source: str


READ_POWER = 0x87


def _battery_wired(dev) -> Battery:
    # SET feature 0x06 (520 B): 06 87 02 00 01 00 02 00, then poll GET.
    buf = bytearray(520)
    buf[0:8] = bytes([0x06, READ_POWER, 0x02, 0x00, 0x01, 0x00, 0x02, 0x00])
    sent = dev.ctrl_transfer(0x21, 0x09, 0x0306, _device.VENDOR_IFACE, bytes(buf), 5000)
    if sent != len(buf):
        raise BackendError(f"short SET_REPORT: {sent}/{len(buf)}")
    r = b""
    for _ in range(20):
        time.sleep(0.05)
        # 5000 ms, same as analysis/battery_read.py:get_feature — a 1000 ms
        # timeout on a slow GET would abort the whole 20-poll with a USBError.
        r = bytes(dev.ctrl_transfer(0xA1, 0x01, 0x0306, _device.VENDOR_IFACE, 520, 5000))
        if len(r) >= 10 and r[1] == READ_POWER and (r[8] or r[9]):
            break
    if len(r) < 10 or r[1] != READ_POWER:
        raise BackendError("battery query got no answer")
    level, status = r[8], r[9]
    charging = (status & 0xF0) != 0 and (status & 0x0F) == 0
    return Battery(min(100, level), charging, f"wired query · status 0x{status:02x}")


def _battery_dongle_cached_libusb(dev) -> Battery:
    buf = bytes([0x06, READ_POWER, 0x02, 0x00, 0x01, 0x00, 0x02, 0x00])
    dev.ctrl_transfer(0x21, 0x09, 0x0306, _device.VENDOR_IFACE, buf, 5000)
    r = b""
    for _ in range(20):
        time.sleep(0.05)
        r = bytes(dev.ctrl_transfer(0xA1, 0x01, 0x0306, _device.VENDOR_IFACE, 8, 1000))
        if len(r) >= 8 and r[1] == READ_POWER:
            break
    return _cached_from_feature(r)


def _cached_from_feature(r: bytes) -> Battery:
    if len(r) >= 4 and r[0] == 0x06 and 0 < r[3] <= 100:
        return Battery(r[3], False, "dongle cache (feature 0x06) · updates live when the board reports")
    raise BackendError("dongle has no cached battery level")


def read_battery(kind: str) -> Battery:
    """Blocking battery read for the given connection kind."""
    _require_lib()
    if kind == "wireless":
        # Prefer a hidraw GET (no usbhid detach, knob keeps working).
        for node in find_hidraw_nodes("wireless"):
            if node.interface != _device.VENDOR_IFACE:
                continue
            try:
                return _cached_from_feature(hidraw_get_feature(node.path, 0x06, 8))
            except (OSError, BackendError):
                break
        dev, k = _device.find("wireless")
        with _device.Session(dev, k) as d:
            return _battery_dongle_cached_libusb(d)
    dev, k = _device.find("wired")
    with _device.Session(dev, k) as d:
        return _battery_wired(d)


# ------------------------------------------------------- input report parse --
MODIFIER_USAGES = [0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7]


def parse_battery_event(r: bytes) -> Battery | None:
    """Dongle unsolicited report ``13 0a <slot> .. .. 05 <level> .. <cksum>``."""
    if len(r) < 7 or r[0] != 0x13 or r[1] != 0x0A or r[5] != 0x05:
        return None
    if len(r) >= 20 and (sum(r[:19]) & 0xFF) != r[19]:
        return None
    level = r[6]
    if level == 0xFF:
        return Battery(None, True, "live report (event 0x05)")
    return Battery(min(100, level), False, "live report (event 0x05)")


def parse_keys(r: bytes, interface: int) -> set[int] | None:
    """Pressed HID usages from a keyboard input report, or None if not one.

    * Boot keyboard (interface 0, no report id, 8 bytes): mods, 0, 6 keys.
    * NKRO report 0x04 on the vendor interface: bitmap of usages
      (best-effort layout; the descriptor declares 0xa0 bits).
    """
    if interface == 0 and len(r) == 8:
        keys = {k for k in r[2:8] if k > 3}
        keys |= {MODIFIER_USAGES[i] for i in range(8) if r[0] & (1 << i)}
        return keys
    if len(r) >= 17 and r[0] == 0x04:
        bitmap = r[1:]
        mods: set[int] = set()
        if len(bitmap) > 20:   # leading modifier byte + 160-bit bitmap
            mods = {MODIFIER_USAGES[i] for i in range(8) if bitmap[0] & (1 << i)}
            bitmap = bitmap[1:]
        keys = {byte_i * 8 + bit for byte_i, b in enumerate(bitmap) for bit in range(8) if b & (1 << bit)}
        return {k for k in keys if k > 3} | mods
    return None


class InputReader:
    """Non-blocking reader over the keyboard's hidraw nodes.

    Uses hidraw so usbhid stays bound (typing, media keys and the knob keep
    working). Nodes vanish while a write session has the interface detached;
    `poll()` reopens them on the next call.
    """

    def __init__(self):
        self.kind: str | None = None
        self.fds: dict[int, HidrawNode] = {}
        self.prev: dict[int, set[int]] = {}
        self.denied = False
        self._last_open = 0.0

    def close(self):
        for fd in list(self.fds):
            try:
                os.close(fd)
            except OSError:
                pass
        self.fds.clear()
        self.prev.clear()

    def set_kind(self, kind: str | None):
        if kind != self.kind:
            self.close()
            self.kind = kind if kind in ("wired", "wireless") else None

    def _ensure_open(self):
        if self.kind is None or time.monotonic() - self._last_open < 1.0:
            return
        want = find_hidraw_nodes(self.kind)
        have = {n.path for n in self.fds.values()}
        if self.fds and have == {n.path for n in want}:
            return
        self._last_open = time.monotonic()
        self.close()
        self.denied = False
        for n in want:
            try:
                fd = os.open(n.path, os.O_RDONLY | os.O_NONBLOCK)
            except PermissionError:
                self.denied = True
                continue
            except OSError:
                continue
            self.fds[fd] = n

    def poll(self, timeout: float) -> list[tuple[str, object]]:
        """Wait up to `timeout` s; returns [("battery", Battery) | ("key", usage)]."""
        import select

        self._ensure_open()
        if not self.fds:
            time.sleep(timeout)
            return []
        try:
            ready, _, _ = select.select(list(self.fds), [], [], timeout)
        except (OSError, ValueError):
            self.close()
            return []
        events: list[tuple[str, object]] = []
        for fd in ready:
            node = self.fds.get(fd)
            if node is None:
                continue
            for _ in range(32):
                try:
                    r = os.read(fd, 64)
                except BlockingIOError:
                    break
                except OSError:   # node went away (write session / unplug)
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                    self.fds.pop(fd, None)
                    self.prev.pop(fd, None)
                    break
                if not r:
                    break
                bat = parse_battery_event(r)
                if bat is not None:
                    events.append(("battery", bat))
                    continue
                keys = parse_keys(r, node.interface)
                if keys is not None:
                    new = keys - self.prev.get(fd, set())
                    self.prev[fd] = keys
                    events.extend(("key", k) for k in sorted(new))
        return events

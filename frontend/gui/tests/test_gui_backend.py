"""Hardware-free tests for the GUI adapter and workers.

    cd frontend/gui && QT_QPA_PLATFORM=offscreen python3 -m pytest -q tests
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from aula_f75_gui import backend, fx, theme  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    theme.init_fonts()
    return a


def _frame(*head):
    b = bytearray(20)
    b[: len(head)] = bytes(head)
    b[19] = sum(b[:19]) & 0xFF
    return bytes(b)


# ------------------------------------------------------------------ parsing --
def test_battery_event_level():
    r = _frame(0x13, 0x0A, 0x01, 0x00, 0x04, 0x05, 57)
    b = backend.parse_battery_event(r)
    assert b.level == 57 and not b.charging


def test_battery_event_charging():
    b = backend.parse_battery_event(_frame(0x13, 0x0A, 0x01, 0x00, 0x04, 0x05, 0xFF))
    assert b.level is None and b.charging


def test_battery_event_rejects_bad_checksum_and_other_events():
    bad = bytearray(_frame(0x13, 0x0A, 0x01, 0x00, 0x04, 0x05, 40))
    bad[19] ^= 0xFF
    assert backend.parse_battery_event(bytes(bad)) is None
    # event 2 (online status) seen live in BATTERY-RE-FINDINGS.md
    assert backend.parse_battery_event(_frame(0x13, 0x0A, 0x01, 0x00, 0x04, 0x02, 0x01)) is None


def test_boot_keyboard_report():
    r = bytes([0x02, 0, 0x04, 0x16, 0, 0, 0, 0])  # LShift + A + S
    assert backend.parse_keys(r, 0) == {0x04, 0x16, 0xE1}


def test_nkro_bitmap_report():
    bitmap = bytearray(20)
    bitmap[0x07 // 8] |= 1 << (0x07 % 8)   # D
    assert backend.parse_keys(bytes([0x04]) + bytes(bitmap), 1) == {0x07}


def test_vendor_frames_are_not_keys():
    assert backend.parse_keys(_frame(0x13, 0x0A, 0x01), 1) is None


def test_effect_table_matches_library():
    codes = [e.code for e in backend.EFFECTS]
    assert len(codes) == 17 and 0x15 in codes
    assert set(codes) <= set(fx.RENDERERS)
    assert backend.EFFECT_BY_CODE[0x15].wired_only


def test_scan_connection_without_device():
    assert backend.scan_connection().kind in ("none", "wired", "wireless", "no_permission")


def test_every_renderer_returns_valid_colours():
    px = fx.grid(12, 4)
    for code in fx.RENDERERS:
        for t in (0.0, 1.3, 7.9):
            cols = fx.render(code, px, t, fx.Params())
            assert len(cols) == len(px)
            assert all(0.0 <= v <= 1.0 for c in cols for v in c), hex(code)


# ------------------------------------------------------------------ workers --
def test_worker_coalesces_and_reports(app):
    from aula_f75_gui.workers import DeviceWorker, Job

    calls, done = [], []
    w = DeviceWorker()
    w.finished_job.connect(lambda label, ok, msg, meta: done.append((label, ok, msg)))

    def slow(v):
        time.sleep(0.15)
        calls.append(v)

    def boom():
        raise backend.BackendError("nope")

    w.submit(Job("brightness", "b1", slow, (1,)))
    w.start()
    time.sleep(0.03)            # b1 is now running
    for v in (2, 3, 4):         # these coalesce into one job
        w.submit(Job("brightness", f"b{v}", slow, (v,)))
    w.submit(Job("x", "err", boom))
    deadline = time.time() + 3
    while len(done) < 3 and time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)
    w.stop()
    w.wait(2000)
    assert calls == [1, 4]
    assert done[-1] == ("err", False, "nope")


def test_window_routes_writes(app, monkeypatch):
    from aula_f75_gui import app as appmod

    sent = []
    monkeypatch.setattr(backend, "apply_effect", lambda a: sent.append(("effect", a)))
    monkeypatch.setattr(backend, "apply_color", lambda h: sent.append(("color", h)))
    monkeypatch.setattr(backend, "apply_brightness", lambda v: sent.append(("brightness", v)))
    win = appmod.MainWindow(demo=None, use_settings=False)
    win.monitor.stop()
    win.monitor.wait(2000)

    def settle():
        end = time.time() + 2
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)
            if win.worker.pending() == 0 and len(sent) >= expected:
                break

    win._on_connection(backend.Connection("wireless"))
    expected = 1
    win.effect_cards[0x03].clicked.emit(0x03)
    settle()
    assert ("effect", "rainbow") in sent

    # wired: colour/brightness are wireless-only in the library -> not sent
    win._on_connection(backend.Connection("wired"))
    sent.clear()
    expected = 0
    win._on_brightness_commit(4)
    settle()
    assert sent == []

    # disconnected: nothing is sent, preview still follows
    win._on_connection(backend.Connection("none"))
    win.effect_cards[0x0B].clicked.emit(0x0B)
    settle()
    assert sent == [] and win.preview.effect == 0x0B
    win.close()

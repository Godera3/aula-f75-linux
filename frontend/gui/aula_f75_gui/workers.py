"""
workers.py
==========
All hardware I/O runs here, off the UI thread.

* `DeviceWorker`  — one serial queue for everything that opens a USB
  session (library writes + battery queries). Jobs carry a coalescing key:
  a newer brightness job replaces an older one still waiting, so dragging
  a slider never builds a backlog.
* `MonitorWorker` — polls sysfs for wired/dongle presence and reads hidraw
  input reports for live battery events and key presses.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from PyQt6.QtCore import QThread, pyqtSignal

from . import backend


@dataclass
class Job:
    key: str                       # coalescing key
    label: str                     # human label for the UI ("Rainbow")
    fn: Callable[..., Any]
    args: tuple = ()
    quiet: bool = False            # no busy indicator / success toast
    meta: dict = field(default_factory=dict)


class DeviceWorker(QThread):
    started_job = pyqtSignal(str, bool)            # label, quiet
    finished_job = pyqtSignal(str, bool, str, dict)  # label, ok, message, meta
    battery = pyqtSignal(object)                   # backend.Battery
    idle = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cv = threading.Condition()
        self._order: list[str] = []
        self._jobs: dict[str, Job] = {}
        self._stop = False

    def submit(self, job: Job) -> None:
        with self._cv:
            if job.key not in self._jobs:
                self._order.append(job.key)
            self._jobs[job.key] = job       # latest wins
            self._cv.notify()

    def pending(self) -> int:
        with self._cv:
            return len(self._order)

    def stop(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify()

    def run(self) -> None:
        while True:
            with self._cv:
                while not self._order and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                key = self._order.pop(0)
                job = self._jobs.pop(key)
            self.started_job.emit(job.label, job.quiet)
            try:
                result = job.fn(*job.args)
            except Exception as exc:  # noqa: BLE001 - surface everything
                self.finished_job.emit(job.label, False, backend.friendly_error(exc), job.meta)
            else:
                if isinstance(result, backend.Battery):
                    self.battery.emit(result)
                self.finished_job.emit(job.label, True, "", job.meta)
            with self._cv:
                empty = not self._order
            if empty:
                self.idle.emit()


class MonitorWorker(QThread):
    connection = pyqtSignal(object)    # backend.Connection
    battery_event = pyqtSignal(object)  # backend.Battery
    key_pressed = pyqtSignal(int)       # HID usage
    listening = pyqtSignal(bool)        # hidraw nodes open?

    SCAN_EVERY = 1.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop = False
        self._reader = backend.InputReader()
        self.mirror_keys = True

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        last = None
        last_scan = 0.0
        was_listening = None
        try:
            while not self._stop:
                now = time.monotonic()
                if now - last_scan >= self.SCAN_EVERY:
                    last_scan = now
                    conn = backend.scan_connection()
                    if last is None or (conn.kind, conn.sysfs) != (last.kind, last.sysfs):
                        last = conn
                        self._reader.set_kind(conn.kind)
                        self.connection.emit(conn)
                for kind, value in self._reader.poll(0.15):
                    if kind == "battery":
                        self.battery_event.emit(value)
                    elif kind == "key" and self.mirror_keys:
                        self.key_pressed.emit(int(value))
                listening = bool(self._reader.fds)
                if listening != was_listening:
                    was_listening = listening
                    self.listening.emit(listening)
        finally:
            self._reader.close()

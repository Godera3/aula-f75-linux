"""
app.py
======
Main window of the AULA F75 control centre and the `main()` entry point.

    python3 -m aula_f75_gui                 # normal run
    python3 -m aula_f75_gui --demo wireless # no hardware, fake connection
    QT_QPA_PLATFORM=offscreen python3 -m aula_f75_gui \
        --screenshot out.png --state rainbow --demo wireless --battery 78
"""
from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSettings, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PyQt6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from . import backend, fx, theme
from .keyboard_preview import KeyboardPreview
from .widgets import (
    ActivityIndicator,
    BatteryIndicator,
    Card,
    ColorChip,
    ColorfulStrip,
    ColorWheel,
    ConnectionBadge,
    EffectCard,
    GlowSlider,
    HexInput,
    Hint,
    LogoMark,
    Pill,
    SegmentedControl,
    SectionLabel,
    SpeedIcon,
    Stepper,
    SunIcon,
    Swatch,
    TipTile,
    ToastHost,
    ToggleSwitch,
    ValueLabel,
)
from .workers import DeviceWorker, Job, MonitorWorker

W = QFont.Weight
ASSETS = Path(__file__).resolve().parent / "assets"
FIXED_ON = 0x01
SLEEP_OFF, SLEEP_DEFAULT = 0x00, 0x03
SHORT_NAMES = {0x07: "Ripples", 0x0f: "Windmill", 0x10: "Waterfall"}
WIRELESS_ONLY = {"color": "Color", "brightness": "Brightness", "sleep": "Sleep"}


def _rgbf(c: QColor) -> tuple[float, float, float]:
    return (c.redF(), c.greenF(), c.blueF())


class Backdrop(QWidget):
    """Near-black window background with faint light pools (cached)."""

    _cache = None

    def paintEvent(self, e):
        if self._cache is None or self._cache.size() != self.size() * self.devicePixelRatioF():
            dpr = self.devicePixelRatioF()
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            self._paint_into(pm)
            self._cache = pm
        p = QPainter(self)   # already clipped to the update region
        p.drawPixmap(0, 0, self._cache)

    def _paint_into(self, pm):
        p = QPainter(pm)
        p.fillRect(self.rect(), theme.BG)
        w, h = self.width(), self.height()
        for (x, y, r, col, a) in ((w * 0.28, h * 0.30, w * 0.55, theme.ACCENT, 0.050),
                                  (w * 0.95, h * 0.05, w * 0.45, theme.VIOLET, 0.045),
                                  (w * 0.60, h * 1.05, w * 0.50, theme.ACCENT, 0.025)):
            g = QRadialGradient(QPointF(x, y), r)
            g.setColorAt(0.0, theme.alpha(col, a))
            g.setColorAt(1.0, theme.alpha(col, 0.0))
            p.fillRect(self.rect(), g)
        # header separator
        lg = QLinearGradient(0, 0, w, 0)
        lg.setColorAt(0.0, theme.alpha(theme.BORDER, 0.0))
        lg.setColorAt(0.25, theme.BORDER)
        lg.setColorAt(0.75, theme.BORDER)
        lg.setColorAt(1.0, theme.alpha(theme.BORDER, 0.0))
        p.fillRect(QRectF(0, 64, w, 1), lg)
        p.end()


class MainWindow(QWidget):
    WIDTH, HEIGHT = 1100, 720

    def __init__(self, demo: str | None = None, use_settings: bool = True):
        super().__init__()
        self.demo = demo
        self.setWindowTitle("AULA F75 · Control Center")
        icon = ASSETS / "icon.svg"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.setFixedSize(self.WIDTH, self.HEIGHT)

        self.settings = QSettings("aula-f75-linux", "control-center") if use_settings else None
        self.conn = backend.Connection("none")
        self._last_toast: dict[str, float] = {}
        self._battery_level: int | None = None
        self._loading = True

        # --------------------------------------------------------- state --
        s = self.settings
        def get(key, default, typ):
            if s is None:
                return default
            v = s.value(key, default)
            try:
                return typ(v) if typ is not bool else (v in (True, "true", "1", 1))
            except (TypeError, ValueError):
                return default
        self.effect = get("effect", FIXED_ON, int)
        if self.effect not in backend.EFFECT_BY_CODE:
            self.effect = FIXED_ON
        self.color = QColor(get("color", "#22E4FF", str))
        if not self.color.isValid():
            self.color = QColor(theme.ACCENT)
        self.brightness = get("brightness", 9, int)
        self.speed = get("speed", 5, int)
        self.colorful = get("colorful", False, bool)
        self.sleep_mode = get("sleep_mode", 1, int)
        self.sleep_minutes = get("sleep_minutes", 10, int)
        self.mirror = get("mirror_keys", True, bool)

        self._build()
        self._apply_state_to_ui()
        self._loading = False

        # ------------------------------------------------------- workers --
        self.worker = DeviceWorker(self)
        self.worker.started_job.connect(self._on_job_started)
        self.worker.finished_job.connect(self._on_job_finished)
        self.worker.battery.connect(self._on_battery)
        self.worker.idle.connect(lambda: self.activity.setBusy(None))
        self.monitor = MonitorWorker(self)
        self.monitor.mirror_keys = self.mirror
        self.monitor.connection.connect(self._on_connection)
        self.monitor.battery_event.connect(self._on_battery)
        self.monitor.key_pressed.connect(self.preview.flash_usage)

        self._battery_timer = QTimer(self)
        self._battery_timer.timeout.connect(self._poll_battery)
        self._color_debounce = self._debouncer(320, self._commit_color)
        self._sleep_debounce = self._debouncer(700, self._commit_sleep_minutes)

        if demo:
            QTimer.singleShot(0, lambda: self._on_connection(backend.Connection(demo, "", "demo")))
        else:
            self.worker.start()
            self.monitor.start()
            if backend.LIB_ERROR:
                QTimer.singleShot(400, lambda: self.toast(
                    f"Can't drive the keyboard: {backend.LIB_ERROR}", "error", 7000))

    # ===================================================================== UI
    def _build(self):
        self.backdrop = Backdrop(self)
        self.backdrop.setGeometry(0, 0, self.WIDTH, self.HEIGHT)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 0, 18, 18)
        root.setSpacing(14)
        root.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(14)
        root.addLayout(body, 1)

        left = QVBoxLayout()
        left.setSpacing(14)
        left.addWidget(self._build_preview_card(), 1)
        left.addWidget(self._build_effects_card())
        body.addLayout(left, 1)

        right_w = QWidget()
        right_w.setFixedWidth(338)
        right = QVBoxLayout(right_w)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(12)
        right.addWidget(self._build_color_card())
        right.addWidget(self._build_lighting_card())
        right.addWidget(self._build_colorful_card(), 1)
        right.addWidget(self._build_sleep_card())
        body.addWidget(right_w)

        self.toasts = ToastHost(self, bottom_margin=26)

    def _build_header(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(64)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 8, 0, 6)
        h.setSpacing(12)
        h.addWidget(LogoMark())
        titles = QVBoxLayout()
        titles.setSpacing(0)
        t1 = QLabel("AULA F75")
        t1.setFont(theme.font(21, W.ExtraBold, display=True, spacing=1.2))
        t1.setStyleSheet(f"color:{theme.TEXT.name()}; background:transparent;")
        t2 = QLabel("CONTROL CENTER  ·  LINUX")
        t2.setFont(theme.font(10, W.Bold, spacing=2.2))
        t2.setStyleSheet(f"color:{theme.TEXT_MUTED.name()}; background:transparent;")
        titles.addStretch(1)
        titles.addWidget(t1)
        titles.addWidget(t2)
        titles.addStretch(1)
        h.addLayout(titles)
        if self.demo:
            h.addSpacing(6)
            h.addWidget(Pill("demo · no hardware", theme.WARN), 0, Qt.AlignmentFlag.AlignVCenter)
        h.addStretch(1)
        self.activity = ActivityIndicator()
        h.addWidget(self.activity)
        self.badge = ConnectionBadge()
        h.addWidget(self.badge)
        sep = QWidget()
        sep.setFixedSize(1, 22)
        sep.setStyleSheet(f"background:{theme.BORDER.name()};")
        h.addWidget(sep)
        self.battery = BatteryIndicator()
        self.battery.clicked.connect(lambda: self._poll_battery(manual=True))
        h.addWidget(self.battery)
        return w

    def _build_preview_card(self) -> Card:
        card = Card("Live preview", padding=(16, 13, 16, 10), spacing=4)
        self.effect_title = QLabel("")
        self.effect_title.setFont(theme.font(15, W.Bold, display=True, spacing=0.4))
        self.effect_title.setStyleSheet(f"color:{theme.TEXT.name()}; background:transparent;")
        card.header.insertSpacing(1, 6)
        card.header.insertWidget(2, self.effect_title)
        self.effect_code = Pill("0x01", theme.ACCENT)
        card.header.insertWidget(3, self.effect_code)
        self.offline_pill = Pill("Preview only", theme.WARN)
        self.offline_pill.setToolTip("No keyboard connected — changes are shown here but not sent.")
        card.header.insertWidget(4, self.offline_pill)
        lab = SectionLabel("Mirror keypresses")
        lab.setToolTip("Flash keys on the preview as you type on the keyboard.\n"
                       "Read locally from hidraw; nothing is stored.")
        card.header.addWidget(lab)
        self.mirror_toggle = ToggleSwitch(self.mirror)
        self.mirror_toggle.setToolTip(lab.toolTip())
        self.mirror_toggle.toggled.connect(self._on_mirror)
        card.header.addWidget(self.mirror_toggle)
        self.preview = KeyboardPreview()
        card.body.addWidget(self.preview, 1)
        return card

    def _build_effects_card(self) -> Card:
        card = Card("Lighting effects", padding=(12, 12, 12, 10), spacing=6)
        card.header.setContentsMargins(4, 0, 4, 0)
        n = len(backend.EFFECTS)
        card.header.addWidget(Hint(f"{n} effects"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(0)
        self.effect_cards: dict[int, EffectCard] = {}
        for i, e in enumerate(backend.EFFECTS):
            c = EffectCard(e.code, e.name, self.preview.params, SHORT_NAMES.get(e.code))
            c.clicked.connect(self._on_effect_clicked)
            self.effect_cards[e.code] = c
            grid.addWidget(c, i // 6, i % 6)
        n_eff = len(backend.EFFECTS)
        if n_eff % 6:
            grid.addWidget(TipTile("Click any key in the preview"), n_eff // 6, n_eff % 6)
        card.body.addLayout(grid)
        return card

    def _build_color_card(self) -> Card:
        card = Card("Color", spacing=10)
        self.color_pill = Pill("Fixed On", theme.ACCENT)
        card.header.addWidget(self.color_pill)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.wheel = ColorWheel()
        self.wheel.colorChanged.connect(self._on_color_drag)
        self.wheel.colorCommitted.connect(self._on_color_pick)
        row.addWidget(self.wheel)
        col = QVBoxLayout()
        col.setSpacing(10)
        hexrow = QHBoxLayout()
        hexrow.setSpacing(8)
        self.chip = ColorChip()
        self.hex = HexInput()
        self.hex.colorEntered.connect(self._on_color_pick)
        hexrow.addWidget(self.chip)
        hexrow.addWidget(self.hex, 1)
        col.addLayout(hexrow)
        sw = QGridLayout()
        sw.setHorizontalSpacing(4)
        sw.setVerticalSpacing(4)
        self.swatches: list[Swatch] = []
        for i, (name, hx) in enumerate(theme.PRESETS):
            s = Swatch(name, hx)
            s.clicked.connect(self._on_color_pick)
            self.swatches.append(s)
            sw.addWidget(s, i // 4, i % 4)
        col.addLayout(sw)
        self.color_hint = Hint("Picking a color switches to Fixed On.")
        col.addWidget(self.color_hint)
        col.addStretch(1)
        row.addLayout(col, 1)
        card.body.addLayout(row)
        return card

    def _build_lighting_card(self) -> Card:
        card = Card("Brightness & speed", spacing=8)
        r1 = QHBoxLayout()
        r1.setSpacing(10)
        self.sun = SunIcon()
        self.bright = GlowSlider(0, 9, self.brightness, colors=(QColor("#3a4458"), QColor("#FFE58A")))
        self.bright.valueChanged.connect(self._on_brightness_drag)
        self.bright.committed.connect(self._on_brightness_commit)
        self.bright_val = ValueLabel()
        self.bright_val.setFixedWidth(30)
        r1.addWidget(self.sun)
        r1.addWidget(self.bright, 1)
        r1.addWidget(self.bright_val)
        card.body.addLayout(r1)
        r2 = QHBoxLayout()
        r2.setSpacing(10)
        self.speed_icon = SpeedIcon()
        self.speed_slider = GlowSlider(0, 10, self.speed, colors=(theme.ACCENT_DEEP, theme.VIOLET))
        self.speed_slider.valueChanged.connect(self._on_speed)
        tip = ("Animation speed of the on-screen preview.\n"
               "The keyboard's own effect speed isn't decoded in the protocol yet.")
        self.speed_slider.setToolTip(tip)
        self.speed_val = ValueLabel()
        self.speed_val.setFixedWidth(30)
        r2.addWidget(self.speed_icon)
        r2.addWidget(self.speed_slider, 1)
        r2.addWidget(self.speed_val)
        card.body.addLayout(r2)
        foot = QHBoxLayout()
        foot.setContentsMargins(40, 0, 0, 0)
        self.speed_pill = Pill("Speed: preview only", theme.TEXT_MUTED)
        self.speed_pill.setToolTip(tip)
        foot.addWidget(self.speed_pill)
        foot.addStretch(1)
        self.bright_pill = Pill("Brightness via 2.4G", theme.TEXT_MUTED)
        self.bright_pill.setToolTip("The library sends brightness through the dongle's\n"
                                    "Fixed On parameter sequence.")
        foot.addWidget(self.bright_pill)
        card.body.addLayout(foot)
        return card

    def _build_colorful_card(self) -> Card:
        card = Card("Colorful mode", spacing=8)
        self.colorful_toggle = ToggleSwitch(self.colorful)
        self.colorful_toggle.toggled.connect(self._on_colorful)
        card.header.addWidget(self.colorful_toggle)
        self.strip = ColorfulStrip()
        card.body.addWidget(self.strip)
        card.body.addWidget(Hint("Fixed On with a different hue on every key."))
        card.body.addStretch(1)
        return card

    def _build_sleep_card(self) -> Card:
        card = Card("Wireless sleep", spacing=10)
        card.header.addWidget(Pill("2.4G", QColor("#A98BFF")))
        self.sleep_seg = SegmentedControl(["Off", "Default", "Custom"])
        self.sleep_seg.currentChanged.connect(self._on_sleep_mode)
        card.body.addWidget(self.sleep_seg)
        row = QHBoxLayout()
        row.setSpacing(10)
        lab = QLabel("Timeout")
        lab.setFont(theme.font(12, W.Medium))
        lab.setStyleSheet(f"color:{theme.TEXT_DIM.name()}; background:transparent;")
        row.addWidget(lab)
        row.addStretch(1)
        # Skip 3: the sleep protocol reserves 0x03 for "default timeout",
        # so a custom value of 3 minutes would silently send the wrong code.
        self.sleep_step = Stepper(1, 255, self.sleep_minutes, " min",
                                  skip=frozenset({SLEEP_DEFAULT}))
        self.sleep_step.setFixedWidth(150)
        self.sleep_step.valueChanged.connect(self._on_sleep_minutes)
        row.addWidget(self.sleep_step)
        card.body.addLayout(row)
        return card

    # ============================================================ state → UI
    def _apply_state_to_ui(self):
        self.preview.set_params(color=_rgbf(self.color), colorful=self.colorful,
                                brightness=self.brightness, speed=self.speed / 10)
        self.preview.set_effect(self.effect)
        self._sync_effect_ui()
        self._sync_color_ui(self.color, from_wheel=False)
        self.bright.setValue(self.brightness, animate=False)
        self._on_brightness_drag(self.brightness)
        self.speed_slider.setValue(self.speed, animate=False)
        self._on_speed(self.speed)
        self.colorful_toggle.setChecked(self.colorful, animate=False)
        self.strip.setOn(self.colorful, animate=False)
        self.sleep_seg.setCurrentIndex(self.sleep_mode, animate=False)
        self.sleep_step.setValue(self.sleep_minutes)
        # A persisted value of 3 (the reserved 0x03 code) was just resolved
        # upward by the stepper — adopt the resolved value so a later commit
        # can never send 3.
        self.sleep_minutes = self.sleep_step.value()
        self.sleep_step.setEnabled(self.sleep_mode == 2)
        self._sync_badge()

    def _sync_effect_ui(self):
        for code, card in self.effect_cards.items():
            card.setSelected(code == self.effect)
        info = backend.EFFECT_BY_CODE.get(self.effect)
        name = info.name if info else f"0x{self.effect:02x}"
        if self.effect == FIXED_ON and self.colorful:
            name += " · Colorful"
        self.effect_title.setText(name)
        self.effect_code.setText(f"0x{self.effect:02X}")
        animated = self.effect in fx.ANIMATED
        self.speed_slider.setEnabled(animated)
        self.speed_icon.setActive(animated)
        self.speed_val.setText(str(self.speed) if animated else "–")

    def _sync_color_ui(self, c: QColor, from_wheel: bool):
        if not from_wheel:
            self.wheel.setColor(c)
        self.chip.setColor(c)
        self.hex.setColor(c)
        self.strip.setColor(c)
        for s in self.swatches:
            s.setSelected(s.color.name().lower() == c.name().lower())

    def _sync_badge(self):
        k = self.conn.kind
        tips = {
            "wired": "Wired USB · 258a:010c",
            "wireless": "2.4G dongle · 3554:fa09",
            "none": "Plug in the USB cable or the 2.4G dongle",
            "no_permission": "Keyboard found but not writable — install 99-aula-f75.rules",
        }
        self.badge.setState(k, tips.get(k, "") + (" (demo)" if self.demo else ""))
        self.offline_pill.setVisible(k not in ("wired", "wireless"))
        for code, card in self.effect_cards.items():
            info = backend.EFFECT_BY_CODE[code]
            card.setLocked("wired only" if (info.wired_only and k == "wireless") else "")

    def _persist(self, **kw):
        if self.settings is None:
            return
        for k, v in kw.items():
            self.settings.setValue(k, v)

    # ============================================================== handlers
    def _on_effect_clicked(self, code: int):
        self.effect = code
        self.preview.set_effect(code)
        self._sync_effect_ui()
        self._persist(effect=code)
        info = backend.EFFECT_BY_CODE[code]
        self._submit("effect", info.name, backend.apply_effect, info.alias)

    def _on_color_drag(self, c: QColor):
        self.preview.set_params(color=_rgbf(c))
        self._sync_color_ui(c, from_wheel=True)

    def _on_color_pick(self, c: QColor):
        c = QColor(c)
        self.color = c
        if self.colorful:
            self.colorful = False   # the OEM app / library clear colourful on colour pick
            self.colorful_toggle.setChecked(False)
            self.strip.setOn(False)
            self.preview.set_params(colorful=False)
        if self.effect != FIXED_ON:
            self.effect = FIXED_ON
            self.preview.set_effect(FIXED_ON)
        self.preview.set_params(color=_rgbf(c))
        self._sync_color_ui(c, from_wheel=False)
        self._sync_effect_ui()
        self._refresh_cards()
        self._persist(color=c.name(), colorful=False, effect=FIXED_ON)
        self._color_debounce.start()

    def _commit_color(self):
        hx = self.color.name().upper()
        self._submit("color", f"Color {hx}", backend.apply_color, hx, wireless_only="color")

    def _on_brightness_drag(self, v: int):
        self.brightness = v
        self.preview.set_params(brightness=v)
        self.sun.setLevel(v / 9)
        self.bright_val.setText(str(v))

    def _on_brightness_commit(self, v: int):
        self._persist(brightness=v)
        self._submit("brightness", f"Brightness {v}", backend.apply_brightness, v, wireless_only="brightness")

    def _on_speed(self, v: int):
        self.speed = v
        self.preview.set_params(speed=v / 10)
        self.speed_icon.setSpeed(v / 10)
        if self.effect in fx.ANIMATED:
            self.speed_val.setText(str(v))
        self._persist(speed=v)

    def _on_colorful(self, on: bool):
        self.colorful = on
        self.strip.setOn(on)
        self.preview.set_params(colorful=on)
        if on and self.effect != FIXED_ON:
            self.effect = FIXED_ON
            self.preview.set_effect(FIXED_ON)
        self._sync_effect_ui()
        self._refresh_cards()
        self._persist(colorful=on, effect=self.effect)
        self._submit("colorful", f"Colorful {'on' if on else 'off'}", backend.apply_colorful, on)

    def _on_sleep_mode(self, i: int):
        self.sleep_mode = i
        self.sleep_step.setEnabled(i == 2)
        self._persist(sleep_mode=i)
        if i == 0:
            self._submit("sleep", "Sleep off", backend.apply_sleep, SLEEP_OFF, wireless_only="sleep")
        elif i == 1:
            self._submit("sleep", "Sleep · default timeout", backend.apply_sleep, SLEEP_DEFAULT,
                         wireless_only="sleep")
        else:
            self._sleep_debounce.start()

    def _on_sleep_minutes(self, v: int):
        self.sleep_minutes = v
        self._persist(sleep_minutes=v)
        if self.sleep_mode == 2:
            self._sleep_debounce.start()

    def _commit_sleep_minutes(self):
        v = self.sleep_minutes
        self._submit("sleep", f"Sleep after {v} min", backend.apply_sleep, v, wireless_only="sleep")

    def _on_mirror(self, on: bool):
        self.mirror = on
        self.monitor.mirror_keys = on
        self._persist(mirror_keys=on)

    def _refresh_cards(self):
        for c in self.effect_cards.values():
            c.refresh()

    # ============================================================ hardware io
    def _debouncer(self, ms: int, fn) -> QTimer:
        t = QTimer(self)
        t.setSingleShot(True)
        t.setInterval(ms)
        t.timeout.connect(fn)
        return t

    def _throttled_toast(self, key: str, text: str, kind: str, every: float = 6.0):
        now = time.monotonic()
        if now - self._last_toast.get(key, 0) >= every:
            self._last_toast[key] = now
            self.toast(text, kind)

    def _submit(self, key: str, label: str, fn, *args, wireless_only: str | None = None):
        if self._loading:
            return
        kind = self.conn.kind
        if kind == "none":
            self._throttled_toast("offline", "Not connected — showing a preview only", "info")
            return
        if kind == "no_permission":
            self._throttled_toast("perm", "No USB permission — install 99-aula-f75.rules", "warn")
            return
        if wireless_only and kind == "wired":
            what = WIRELESS_ONLY[wireless_only]
            self._throttled_toast(f"wired-{key}", f"{what} is only decoded for the 2.4G dongle — preview updated",
                                  "warn", 3.0)
            return
        if self.demo:
            self._on_job_started(label, False)
            QTimer.singleShot(650, lambda: (self._on_job_finished(label, True, "", {}),
                                            self.activity.setBusy(None)))
            return
        self.worker.submit(Job(key, label, fn, args))

    def _poll_battery(self, manual: bool = False):
        kind = self.conn.kind
        if kind not in ("wired", "wireless") or self.demo:
            if manual and not self.demo:
                self.toast("Battery: keyboard not connected", "info")
            return
        if self.worker.pending() and not manual:
            return
        self.worker.submit(Job("battery", "Battery", backend.read_battery, (kind,), quiet=not manual,
                               meta={"battery": True, "manual": manual}))

    def _on_job_started(self, label: str, quiet: bool):
        if not quiet:
            self.activity.setBusy(f"Applying {label}…")

    def _on_job_finished(self, label: str, ok: bool, msg: str, meta: dict):
        if meta.get("battery"):
            if not ok and meta.get("manual"):
                self.toast(f"Battery read failed: {msg}", "error")
            return
        if ok:
            self.toast(f"{label} applied", "ok")
        else:
            self.toast(msg, "error", 4200)

    def _on_battery(self, b: backend.Battery):
        level = b.level if b.level is not None else self._battery_level
        if b.level is not None:
            self._battery_level = b.level
        self.battery.setBattery(level, b.charging, b.source)

    def _on_connection(self, conn: backend.Connection):
        prev = self.conn.kind
        self.conn = conn
        self._sync_badge()
        if conn.kind in ("wired", "wireless"):
            if prev not in ("wired", "wireless") and not self._loading and prev != conn.kind:
                label = "Wired keyboard connected" if conn.kind == "wired" else "2.4G dongle connected"
                if not self.demo:
                    self.toast(label, "ok")
            interval = 300_000 if conn.kind == "wired" else 120_000
            self._battery_timer.start(interval)
            QTimer.singleShot(1500, self._poll_battery)
        else:
            self._battery_timer.stop()
            self._battery_level = None
            self.battery.setBattery(None)
            if prev in ("wired", "wireless"):
                self.toast("Keyboard disconnected", "warn")
            if conn.kind == "no_permission":
                self.toast("Keyboard found, but USB access is denied — see README (udev rule)", "warn", 5000)

    # ================================================================ misc
    def toast(self, text: str, kind: str = "ok", ms: int = 2600):
        self.toasts.show(text, kind, ms)

    def shutdown(self):
        """Stop worker threads (idempotent). A write in flight is allowed to
        finish so the library's Session can hand the interface back to usbhid."""
        for w in (self.monitor, self.worker):
            w.stop()
        for w in (self.monitor, self.worker):
            if w.isRunning():
                w.wait(8000)

    def changeEvent(self, e):
        # Minimised: stop every animation clock so the app costs ~nothing.
        if e.type() == e.Type.WindowStateChange:
            self._set_animating(not self.isMinimized())
        super().changeEvent(e)

    def _set_animating(self, on: bool):
        self.preview.set_running(on)
        for c in self.effect_cards.values():
            c.set_running(on)

    def closeEvent(self, e):
        self.shutdown()
        super().closeEvent(e)


# ======================================================================= main
SCREEN_STATES = {
    "fixed-green": dict(effect=0x01, color="#00FF6A", colorful=False, brightness=9, speed=5),
    "rainbow": dict(effect=0x03, color="#22E4FF", colorful=False, brightness=9, speed=5),
    "colorful": dict(effect=0x01, color="#22E4FF", colorful=True, brightness=8, speed=5),
}


def _apply_screen_state(win: MainWindow, name: str):
    st = SCREEN_STATES[name]
    win._loading = True
    win.effect = st["effect"]
    win.color = QColor(st["color"])
    win.colorful = st["colorful"]
    win.brightness = st["brightness"]
    win.speed = st["speed"]
    win._apply_state_to_ui()
    win._refresh_cards()
    win._loading = False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aula_f75_gui", description="AULA F75 control center")
    ap.add_argument("--demo", choices=["wired", "wireless", "none"],
                    help="run without touching hardware, faking this connection")
    ap.add_argument("--battery", type=int, help="demo battery level")
    ap.add_argument("--charging", action="store_true", help="demo: show charging")
    ap.add_argument("--screenshot", metavar="PNG", help="render the window to PNG and exit")
    ap.add_argument("--state", choices=sorted(SCREEN_STATES), help="preset UI state (screenshots)")
    ap.add_argument("--press", default="", help="comma-separated HID usages to ripple before the shot")
    ap.add_argument("--toast", default="", help="show this toast in the screenshot")
    args = ap.parse_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("AULA F75 Control Center")
    app.setDesktopFileName("aula-f75-control")
    theme.init_fonts()
    app.setStyleSheet(theme.stylesheet())
    app.setFont(theme.font(13))

    demo = args.demo
    shot = args.screenshot
    win = MainWindow(demo=demo, use_settings=not (shot or demo))
    if args.state:
        _apply_screen_state(win, args.state)
    if demo and demo != "none" and (args.battery is not None or args.charging):
        QTimer.singleShot(10, lambda: win.battery.setBattery(args.battery, args.charging, "demo"))
    win.show()
    app.aboutToQuit.connect(win.shutdown)
    # Ctrl+C in the terminal: quit cleanly (the timer lets Python see the signal)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer(app)
    tick.timeout.connect(lambda: None)
    tick.start(250)

    if shot:
        win.preview.freeze_time(2.6)
        if args.toast:
            QTimer.singleShot(500, lambda: win.toast(args.toast, "ok", 10_000))
        for i, u in enumerate(x for x in args.press.split(",") if x.strip()):
            QTimer.singleShot(1200 + i * 60, lambda u=u: win.preview.flash_usage(int(u, 0)))

        def grab():
            win.grab().save(shot)
            print(f"saved {shot}")
            win.close()
            app.quit()
        QTimer.singleShot(1400, grab)
    return app.exec()

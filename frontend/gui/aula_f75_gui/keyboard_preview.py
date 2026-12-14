"""
keyboard_preview.py
===================
The signature element: a QPainter-rendered 75% AULA F75 that mirrors the
selected effect in real time.

Rendering layers, back to front:
  1. ambient desk glow tinted by the average key colour
  2. aluminium-look chassis + recessed plate (cached per size)
  3. bloom: per-key light painted into a tiny image and upscaled smoothly,
     composited additively onto the plate so light bleeds between caps
  4. keycaps (cached bodies) + per-frame rim light, face wash and
     shine-through legends
  5. rotary knob, hover outline, key-press ripples

Colour changes cross-fade through a QVariantAnimation; physical key presses
(and clicks on the preview) start a ripple that rolls across the board.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

from . import fx, theme

# ------------------------------------------------------------------ layout --
# (label, width_u, hid_usage, tag). A float alone is a horizontal gap.
_F = [("F%d" % i, 1, 0x39 + i, "frow") for i in range(1, 13)]
ROWS = [
    [("esc", 1, 0x29, "mod"), 0.25, *_F[0:4], 0.25, *_F[4:8], 0.25, *_F[8:12], 0.25,
     ("del", 1, 0x4C, "")],
    [("`", 1, 0x35, ""), ("1", 1, 0x1E, ""), ("2", 1, 0x1F, ""), ("3", 1, 0x20, ""),
     ("4", 1, 0x21, ""), ("5", 1, 0x22, ""), ("6", 1, 0x23, ""), ("7", 1, 0x24, ""),
     ("8", 1, 0x25, ""), ("9", 1, 0x26, ""), ("0", 1, 0x27, ""), ("-", 1, 0x2D, ""),
     ("=", 1, 0x2E, ""), ("back", 2, 0x2A, "mod"), ("pgup", 1, 0x4B, "")],
    [("tab", 1.5, 0x2B, "mod"), ("Q", 1, 0x14, ""), ("W", 1, 0x1A, "wasd"), ("E", 1, 0x08, ""),
     ("R", 1, 0x15, ""), ("T", 1, 0x17, ""), ("Y", 1, 0x1C, ""), ("U", 1, 0x18, ""),
     ("I", 1, 0x0C, ""), ("O", 1, 0x12, ""), ("P", 1, 0x13, ""), ("[", 1, 0x2F, ""),
     ("]", 1, 0x30, ""), ("\\", 1.5, 0x31, ""), ("pgdn", 1, 0x4E, "")],
    [("caps", 1.75, 0x39, "mod"), ("A", 1, 0x04, "wasd"), ("S", 1, 0x16, "wasd"),
     ("D", 1, 0x07, "wasd"), ("F", 1, 0x09, ""), ("G", 1, 0x0A, ""), ("H", 1, 0x0B, ""),
     ("J", 1, 0x0D, ""), ("K", 1, 0x0E, ""), ("L", 1, 0x0F, ""), (";", 1, 0x33, ""),
     ("'", 1, 0x34, ""), ("enter", 2.25, 0x28, "mod"), ("home", 1, 0x4A, "")],
    [("shift", 2.25, 0xE1, "mod"), ("Z", 1, 0x1D, ""), ("X", 1, 0x1B, ""), ("C", 1, 0x06, ""),
     ("V", 1, 0x19, ""), ("B", 1, 0x05, ""), ("N", 1, 0x11, ""), ("M", 1, 0x10, ""),
     (",", 1, 0x36, ""), (".", 1, 0x37, ""), ("/", 1, 0x38, ""), ("shift", 1.75, 0xE5, "mod"),
     ("↑", 1, 0x52, "arrows"), ("end", 1, 0x4D, "")],
    [("ctrl", 1.25, 0xE0, "mod"), ("win", 1.25, 0xE3, "mod"), ("alt", 1.25, 0xE2, "mod"),
     ("", 6.25, 0x2C, ""), ("alt", 1, 0xE6, "mod"), ("fn", 1, 0, "mod"), ("ctrl", 1, 0xE4, "mod"),
     ("←", 1, 0x50, "arrows"), ("↓", 1, 0x51, "arrows"), ("→", 1, 0x4F, "arrows")],
]
ROW_Y = [0.0, 1.25, 2.25, 3.25, 4.25, 5.25]
BOARD_W = 16.0
BOARD_H = 6.25
KNOB = (15.0, 0.0)  # knob cell (x, y) in units


@dataclass
class Key:
    label: str
    x: float
    y: float
    w: float
    usage: int
    tag: str
    row: int


def build_keys() -> list[Key]:
    keys: list[Key] = []
    for r, row in enumerate(ROWS):
        x = 0.0
        for item in row:
            if isinstance(item, float):
                x += item
                continue
            label, w, usage, tag = item
            keys.append(Key(label, x, ROW_Y[r], float(w), usage, tag, r))
            x += w
    return keys


def build_pixels(keys: list[Key]) -> list[fx.Pixel]:
    # serpentine order for snake-type effects
    order: dict[int, int] = {}
    n = 0
    for r in range(len(ROWS)):
        idx = [i for i, k in enumerate(keys) if k.row == r]
        idx.sort(key=lambda i: keys[i].x, reverse=(r % 2 == 1))
        for i in idx:
            order[i] = n
            n += 1
    out = []
    for i, k in enumerate(keys):
        cx = (k.x + k.w / 2) / BOARD_W
        cy = (k.y + 0.5) / BOARD_W
        seed = (math.sin(i * 91.7 + 3.3) * 43758.5453) % 1.0
        out.append(fx.Pixel(cx, cy, k.row, order[i], seed, k.tag))
    return out


# --------------------------------------------------------------- the widget --
class KeyboardPreview(QWidget):
    keyClicked = pyqtSignal(int)  # HID usage

    BEZEL = 0.34

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(560, 250)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.keys = build_keys()
        self.pixels = build_pixels(self.keys)
        self._usage_index = {k.usage: i for i, k in enumerate(self.keys) if k.usage}
        self.params = fx.Params(aspect=BOARD_H / BOARD_W)
        self.effect = 0x01
        self._t0 = time.monotonic()
        self._time_override: float | None = None

        self._shown = [(0.0, 0.0, 0.0)] * len(self.keys)
        self._from = list(self._shown)
        self._blend = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(theme.DUR_SLOW)
        self._anim.setEasingCurve(theme.EASE)
        self._anim.valueChanged.connect(self._on_blend)

        self._ripples: list[tuple[float, float, float, int]] = []
        self._hover = -1
        self._static: QPixmap | None = None
        self._geom_key = None
        self._caps: QPixmap | None = None
        self._dirty = True

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._timer.start(25)

    def _tick(self):
        moving = (self.effect in fx.ANIMATED or self._blend < 1.0 or bool(self._ripples)
                  or self._time_override is not None)
        if moving or self._dirty:
            self._dirty = False
            self.update()

    # ----------------------------------------------------------- public API --
    def set_effect(self, code: int) -> None:
        if code != self.effect:
            self._begin_transition()
            self.effect = code

    def set_params(self, **kw) -> None:
        self._dirty = True
        changed = False
        for k, v in kw.items():
            if getattr(self.params, k) != v:
                setattr(self.params, k, v)
                changed = True
        if changed and ("color" in kw or "colorful" in kw or "brightness" in kw):
            self._begin_transition()

    def flash_usage(self, usage: int) -> None:
        i = self._usage_index.get(usage)
        if i is not None:
            self._ripple_at(i)

    def set_running(self, on: bool) -> None:
        if on and not self._timer.isActive():
            self._timer.start(25)
        elif not on:
            self._timer.stop()

    def freeze_time(self, t: float | None) -> None:
        """Pin the animation clock (used for deterministic screenshots)."""
        self._time_override = t

    # -------------------------------------------------------------- internal --
    def _now(self) -> float:
        if self._time_override is not None:
            return self._time_override
        return time.monotonic() - self._t0

    def _begin_transition(self):
        self._from = list(self._shown)
        self._blend = 0.0
        self._anim.stop()
        self._anim.start()

    def _on_blend(self, v):
        self._blend = float(v)
        self._dirty = True

    def _ripple_at(self, i: int):
        k = self.keys[i]
        self._ripples.append((k.x + k.w / 2, k.y + 0.5, time.monotonic(), i))
        self._ripples = self._ripples[-12:]

    # geometry -----------------------------------------------------------
    def _layout(self):
        w, h = self.width(), self.height()
        b = self.BEZEL
        u = min((w - 24) / (BOARD_W + 2 * b), (h - 18) / (BOARD_H + 2 * b))
        bw, bh = (BOARD_W + 2 * b) * u, (BOARD_H + 2 * b) * u
        ox = (w - bw) / 2
        oy = (h - bh) / 2 - 3
        return u, QRectF(ox, oy, bw, bh), QPointF(ox + b * u, oy + b * u)

    def _key_rect(self, k: Key, u: float, origin: QPointF) -> QRectF:
        return QRectF(origin.x() + k.x * u, origin.y() + k.y * u, k.w * u, u)

    # static layer: chassis + plate + keycap bodies -----------------------
    def _build_static(self, u: float, chassis: QRectF, origin: QPointF):
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # drop shadow under the board (stacked soft rects)
        for i in range(10, 0, -1):
            sh = QColor(0, 0, 0, int(14 * (11 - i) / 10))
            r = chassis.adjusted(-i * 1.6, -i * 0.6 + 6, i * 1.6, i * 2.4 + 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(sh)
            p.drawRoundedRect(r, 0.5 * u + i, 0.5 * u + i)

        # chassis body
        g = QLinearGradient(chassis.topLeft(), chassis.bottomLeft())
        g.setColorAt(0.0, theme.CHASSIS_TOP)
        g.setColorAt(1.0, theme.CHASSIS_BOT)
        p.setBrush(g)
        edge = QLinearGradient(chassis.topLeft(), chassis.bottomLeft())
        edge.setColorAt(0.0, QColor(255, 255, 255, 46))
        edge.setColorAt(0.08, QColor(255, 255, 255, 14))
        edge.setColorAt(1.0, QColor(0, 0, 0, 120))
        p.setPen(QPen(edge, 1.2))
        p.drawRoundedRect(chassis, 0.48 * u, 0.48 * u)

        # brushed highlight sweep
        sweep = QLinearGradient(chassis.topLeft(), chassis.topRight())
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.35, QColor(255, 255, 255, 7))
        sweep.setColorAt(0.6, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sweep)
        p.drawRoundedRect(chassis.adjusted(1, 1, -1, -1), 0.46 * u, 0.46 * u)

        # recessed plate
        plate = self._plate_rect(u, origin)
        p.setBrush(QColor("#07080c"))
        p.setPen(QPen(QColor(0, 0, 0, 160), 1))
        p.drawRoundedRect(plate, 0.22 * u, 0.22 * u)
        p.end()
        return pm

    def _build_caps(self, u: float, origin: QPointF):
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # keycap bodies (effect independent, so cached here)
        inset = 0.055 * u
        rad = 0.13 * u
        for k in self.keys:
            r = self._key_rect(k, u, origin).adjusted(inset, inset, -inset, -inset)
            sk = QLinearGradient(r.topLeft(), r.bottomLeft())
            sk.setColorAt(0.0, QColor("#1d212c"))
            sk.setColorAt(1.0, theme.KEYCAP_SKIRT)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(sk)
            p.drawRoundedRect(r, rad, rad)
            face = self._face(r, u)
            fg = QLinearGradient(face.topLeft(), face.bottomLeft())
            fg.setColorAt(0.0, theme.KEYCAP_TOP)
            fg.setColorAt(1.0, theme.KEYCAP_BOT)
            p.setPen(QPen(QColor(255, 255, 255, 12), 1))
            p.setBrush(fg)
            p.drawRoundedRect(face, rad * 0.8, rad * 0.8)
        self._draw_legends(p, u, origin, QColor("#4c5468"))
        self._paint_knob(p, u, origin)
        p.end()
        return pm

    @staticmethod
    def _face(r: QRectF, u: float) -> QRectF:
        return r.adjusted(u * 0.085, u * 0.05, -u * 0.085, -u * 0.15)

    def _plate_rect(self, u, origin):
        return QRectF(origin.x() - 0.12 * u, origin.y() - 0.12 * u,
                      (BOARD_W - 1.0) * u + 0.24 * u + u, BOARD_H * u + 0.24 * u)

    # paint ---------------------------------------------------------------
    def paintEvent(self, ev):
        u, chassis, origin = self._layout()
        gk = (self.width(), self.height(), round(u, 3))
        if gk != self._geom_key or self._static is None:
            self._static = self._build_static(u, chassis, origin)
            self._caps = self._build_caps(u, origin)
            self._build_masks(u, origin)
            self._geom_key = gk

        t = self._now()
        target = fx.render(self.effect, self.pixels, t, self.params)
        if self._blend < 1.0:
            b = self._blend
            cols = [(f[0] + (c[0] - f[0]) * b, f[1] + (c[1] - f[1]) * b, f[2] + (c[2] - f[2]) * b)
                    for f, c in zip(self._from, target)]
        else:
            cols = target

        # ripples
        now = time.monotonic()
        self._ripples = [r for r in self._ripples if now - r[2] < 1.1]
        press = [0.0] * len(cols)
        if self._ripples:
            cols = list(cols)
            for (rx, ry, ts, ki) in self._ripples:
                age = now - ts
                rad = age * 13.0
                fade = max(0.0, 1.0 - age / 1.1) ** 1.5
                for i, k in enumerate(self.keys):
                    d = math.hypot(k.x + k.w / 2 - rx, (k.y + 0.5 - ry) * 1.1)
                    ring = math.exp(-((d - rad) / 0.95) ** 2) * fade * 0.85
                    if ring > 0.01:
                        c = cols[i]
                        cols[i] = (min(1, c[0] + 0.55 * ring), min(1, c[1] + 0.92 * ring),
                                   min(1, c[2] + 1.0 * ring))
                press[ki] = max(press[ki], math.exp(-age * 5.0))
        self._shown = cols

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        avg = [sum(c[j] for c in cols) / len(cols) for j in range(3)]
        lum = max(avg)
        # 1) ambient desk glow
        if lum > 0.01:
            cx, cy = chassis.center().x(), chassis.bottom() - chassis.height() * 0.3
            rg = QRadialGradient(QPointF(cx, cy), chassis.width() * 0.62)
            gc = QColor.fromRgbF(min(1, avg[0] / lum), min(1, avg[1] / lum), min(1, avg[2] / lum))
            rg.setColorAt(0.0, theme.alpha(gc, 0.20 * min(1.0, lum * 1.6)))
            rg.setColorAt(0.55, theme.alpha(gc, 0.06 * min(1.0, lum * 1.6)))
            rg.setColorAt(1.0, theme.alpha(gc, 0.0))
            p.save()
            p.translate(cx, cy)
            p.scale(1.0, 0.42)
            p.translate(-cx, -cy)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rg)
            p.drawEllipse(QPointF(cx, cy), chassis.width() * 0.62, chassis.width() * 0.62)
            p.restore()

        # 2) chassis + plate
        p.drawPixmap(0, 0, self._static)

        # 3) bloom
        plate = self._plate_rect(u, origin)
        self._paint_bloom(p, cols, u, origin, plate)

        # 4) keycaps
        p.drawPixmap(0, 0, self._caps)
        self._paint_caps(p, cols, press, u, origin)

        p.end()

    def _paint_bloom(self, p: QPainter, cols, u, origin, plate: QRectF):
        s = 0.16  # bloom resolution relative to widget pixels
        iw, ih = max(1, int(plate.width() * s)), max(1, int(plate.height() * s))
        img = QImage(iw, ih, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        for k, c in zip(self.keys, cols):
            i = max(c)
            if i < 0.02:
                continue
            r = self._key_rect(k, u, origin)
            r = QRectF((r.x() - plate.x()) * s, (r.y() - plate.y()) * s, r.width() * s, r.height() * s)
            q.setBrush(QColor.fromRgbF(min(1, c[0]), min(1, c[1]), min(1, c[2]), min(1.0, 0.35 + i)))
            cx, cy = r.center().x(), r.center().y()
            hw, hh = r.width() * 0.36, r.height() * 0.30
            q.drawRoundedRect(QRectF(cx - hw, cy - hh, hw * 2, hh * 2), 1.2, 1.2)
        q.end()
        # downscale twice, fold the softer copy back in, upscale once:
        # a cheap two-radius blur with a single full-size draw
        mid = img.scaled(max(1, iw // 2), max(1, ih // 2), Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        soft = mid.scaled(max(1, iw // 5), max(1, ih // 5), Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
        q = QPainter(mid)
        q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        q.setOpacity(0.75)
        q.drawImage(QRectF(-mid.width() * 0.04, -mid.height() * 0.08, mid.width() * 1.08, mid.height() * 1.16), soft)
        q.end()
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(plate, 0.22 * u, 0.22 * u)
        p.setClipPath(clip)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setOpacity(0.58)
        p.drawImage(plate, mid)
        p.restore()

    # Per-frame key lighting is done with cached masks so the per-key work
    # in Python is a single fillRect: colour layers are built from plain
    # rects, then clipped to the rim / face / legend masks in C++.
    def _legend_fonts(self, u):
        return (theme.font(max(8, int(u * 0.27)), theme.QFont.Weight.DemiBold),
                theme.font(max(7, int(u * 0.19)), theme.QFont.Weight.DemiBold, spacing=0.3),
                theme.font(max(7, int(u * 0.2)), theme.QFont.Weight.DemiBold))

    def _draw_legends(self, p: QPainter, u, origin, color: QColor):
        alpha_font, word_font, fn_font = self._legend_fonts(u)
        inset = 0.055 * u
        p.setPen(color)
        for k in self.keys:
            if not k.label:
                continue
            r = self._key_rect(k, u, origin).adjusted(inset, inset, -inset, -inset)
            face = self._face(r, u)
            if len(k.label) == 1 or k.label in ("←", "→", "↑", "↓"):
                p.setFont(alpha_font)
            elif k.tag == "frow":
                p.setFont(fn_font)
            else:
                p.setFont(word_font)
            tr = face.adjusted(u * 0.07, u * 0.02, -u * 0.07, -u * 0.02)
            align = Qt.AlignmentFlag.AlignCenter
            if k.tag == "mod" and k.w > 1.0:
                align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            p.drawText(tr, align, k.label)

    def _new_image(self) -> QImage:
        """Transparent image covering just the plate (where keys live)."""
        dpr = self.devicePixelRatioF()
        r = self._layer_rect
        img = QImage(int(r.width() * dpr) + 2, int(r.height() * dpr) + 2,
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        return img

    def _layer_painter(self, img: QImage) -> QPainter:
        q = QPainter(img)
        q.translate(-self._layer_rect.topLeft())
        return q

    def _build_masks(self, u, origin):
        self._layer_rect = self._plate_rect(u, origin).adjusted(-2, -2, 2, 2)
        inset = 0.055 * u
        rad = 0.13 * u
        rimface, legend = self._new_image(), self._new_image()
        pr, pl = self._layer_painter(rimface), self._layer_painter(legend)
        for q in (pr, pl):
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        # one mask: faint face wash (10 %) + strong rim light (78 %)
        for k in self.keys:
            r = self._key_rect(k, u, origin).adjusted(inset, inset, -inset, -inset)
            pr.setPen(Qt.PenStyle.NoPen)
            pr.setBrush(QColor(255, 255, 255, 26))
            pr.drawRoundedRect(self._face(r, u), rad * 0.8, rad * 0.8)
            pr.setBrush(Qt.BrushStyle.NoBrush)
            pr.setPen(QPen(QColor(255, 255, 255, 200), max(1.0, u * 0.03)))
            pr.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        self._draw_legends(pl, u, origin, QColor(255, 255, 255))
        for q in (pr, pl):
            q.end()
        self._mask_rimface, self._mask_legend = rimface, legend

    def _masked(self, layer: QImage, mask: QImage) -> QImage:
        out = layer.copy()
        out.setDevicePixelRatio(layer.devicePixelRatio())
        q = QPainter(out)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        q.drawImage(0, 0, mask)
        q.end()
        return out

    def _paint_caps(self, p: QPainter, cols, press, u, origin):
        lit_layer, legend_layer = self._new_image(), self._new_image()
        ql, qg = self._layer_painter(lit_layer), self._layer_painter(legend_layer)
        any_lit = False
        for k, c in zip(self.keys, cols):
            inten = min(1.0, max(c))
            if inten < 0.02:
                continue
            any_lit = True
            n = 1.0 / inten
            lit = QColor.fromRgbF(min(1, c[0] * n), min(1, c[1] * n), min(1, c[2] * n), inten)
            r = self._key_rect(k, u, origin)
            ql.fillRect(r, lit)
            lg = QColor.fromRgbF(min(1, c[0] * n * 0.65 + 0.35), min(1, c[1] * n * 0.65 + 0.35),
                                 min(1, c[2] * n * 0.65 + 0.35), min(1.0, inten * 1.5))
            qg.fillRect(r, lg)
        ql.end()
        qg.end()
        if any_lit:
            at = self._layer_rect.topLeft()
            p.drawImage(at, self._masked(lit_layer, self._mask_rimface))
            p.drawImage(at, self._masked(legend_layer, self._mask_legend))

        # the few keys that are pressed / hovered get individual treatment
        inset = 0.055 * u
        rad = 0.13 * u
        for idx, pr in enumerate(press):
            if pr < 0.02 and idx != self._hover:
                continue
            k = self.keys[idx]
            r = self._key_rect(k, u, origin).adjusted(inset, inset, -inset, -inset)
            if pr >= 0.02:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(215, 250, 255, int(130 * pr)))
                p.drawRoundedRect(self._face(r, u), rad * 0.8, rad * 0.8)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(230, 252, 255, int(220 * pr)), max(1.2, u * 0.035)))
                p.drawRoundedRect(r, rad, rad)
            if idx == self._hover:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(theme.alpha(theme.ACCENT, 0.9), 1.4))
                p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), rad + 1, rad + 1)

    def _paint_knob(self, p: QPainter, u, origin):
        cx = origin.x() + (KNOB[0] + 0.5) * u
        cy = origin.y() + (KNOB[1] + 0.5) * u
        R = 0.47 * u
        p.save()
        # socket shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawEllipse(QPointF(cx, cy + 1.5), R + 1.5, R + 1.5)
        # body
        g = QRadialGradient(QPointF(cx - R * 0.35, cy - R * 0.45), R * 1.6)
        g.setColorAt(0.0, QColor("#4a5163"))
        g.setColorAt(0.45, QColor("#262b36"))
        g.setColorAt(1.0, QColor("#11141a"))
        p.setBrush(g)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawEllipse(QPointF(cx, cy), R, R)
        # knurling
        p.setPen(QPen(QColor(0, 0, 0, 120), max(1.0, u * 0.018)))
        for i in range(40):
            a = i / 40 * math.tau
            p.drawLine(QPointF(cx + math.cos(a) * R * 0.86, cy + math.sin(a) * R * 0.86),
                       QPointF(cx + math.cos(a) * R * 0.99, cy + math.sin(a) * R * 0.99))
        # cap
        cg = QRadialGradient(QPointF(cx - R * 0.2, cy - R * 0.3), R)
        cg.setColorAt(0.0, QColor("#3a4150"))
        cg.setColorAt(1.0, QColor("#1a1e27"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cg)
        p.drawEllipse(QPointF(cx, cy), R * 0.74, R * 0.74)
        # indicator with glow
        a = -math.pi / 2 + 0.6
        ix, iy = cx + math.cos(a) * R * 0.5, cy + math.sin(a) * R * 0.5
        for rr, al in ((u * 0.12, 0.10), (u * 0.075, 0.22), (u * 0.04, 1.0)):
            p.setBrush(theme.alpha(theme.ACCENT, al))
            p.drawEllipse(QPointF(ix, iy), rr, rr)
        p.restore()

    # interaction ---------------------------------------------------------
    def _hit(self, pos) -> int:
        u, _, origin = self._layout()
        for i, k in enumerate(self.keys):
            if self._key_rect(k, u, origin).contains(QPointF(pos)):
                return i
        return -1

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        if h != self._hover:
            self._hover = h
            self._dirty = True

    def leaveEvent(self, e):
        self._hover = -1
        self._dirty = True

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        if i >= 0:
            self._ripple_at(i)
            self.keyClicked.emit(self.keys[i].usage)

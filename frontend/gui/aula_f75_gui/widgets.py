"""
widgets.py
==========
Hand-painted widget kit. Nothing here uses a stock Qt look: every control
paints itself from `theme` tokens and animates its states with
QPropertyAnimation / QVariantAnimation (150-250 ms, ease-out).
"""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegularExpressionValidator,
)
from PyQt6.QtCore import QRegularExpression
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from . import fx, theme

W = QFont.Weight


def _anim(obj, prop: bytes, dur: int = theme.DUR, curve=theme.EASE) -> QPropertyAnimation:
    a = QPropertyAnimation(obj, prop, obj)
    a.setDuration(dur)
    a.setEasingCurve(curve)
    return a


def _go(a: QPropertyAnimation, start: float, end: float):
    a.stop()
    a.setStartValue(start)
    a.setEndValue(end)
    a.start()


def _painter(w) -> QPainter:
    p = QPainter(w)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    return p


def glow_rect(p: QPainter, r: QRectF, radius: float, color: QColor, strength: float, spread: int = 8):
    """Soft outer glow made of stacked translucent rounded rects."""
    if strength <= 0.01:
        return
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(spread, 0, -1):
        a = strength * 0.045 * (1 - i / (spread + 1)) ** 1.3
        p.setBrush(theme.alpha(color, a))
        p.drawRoundedRect(r.adjusted(-i, -i, i, i), radius + i, radius + i)
    p.restore()


# =========================================================== small pieces ==
class Pill(QWidget):
    """Tiny uppercase tag, e.g. PREVIEW / 2.4G ONLY."""

    def __init__(self, text: str, color: QColor = theme.TEXT_DIM, parent=None):
        super().__init__(parent)
        self._text = text
        self._color = color
        self._font = theme.font(9, W.Bold, spacing=1.0, caps=True)
        fm = QFontMetricsF(self._font)
        self.setFixedSize(int(fm.horizontalAdvance(text.upper()) + 14), 17)

    def setText(self, text: str, color: QColor | None = None):
        self._text = text
        if color is not None:
            self._color = color
        fm = QFontMetricsF(self._font)
        self.setFixedSize(int(fm.horizontalAdvance(text.upper()) + 14), 17)
        self.update()

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(theme.alpha(self._color, 0.38), 1))
        p.setBrush(theme.alpha(self._color, 0.10))
        p.drawRoundedRect(r, 8, 8)
        p.setPen(self._color)
        p.setFont(self._font)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._text)


class SectionLabel(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setFont(theme.label_font())
        self.setStyleSheet(f"color: {theme.TEXT_DIM.name()}; background: transparent;")


class ValueLabel(QLabel):
    """Right-aligned numeric readout in card headers."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setFont(theme.font(13, W.Bold, mono=True))
        self.setStyleSheet(f"color: {theme.TEXT.name()}; background: transparent;")
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


class Hint(QLabel):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setFont(theme.font(11, W.Medium))
        self.setStyleSheet(f"color: {theme.TEXT_MUTED.name()}; background: transparent;")
        self.setWordWrap(True)


# ================================================================= cards ==
class Card(QWidget):
    """Rounded panel with a caps title row; border brightens on hover."""

    def __init__(self, title: str = "", parent=None, padding=(16, 14, 16, 16), spacing=10):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._hover = 0.0
        self._ha = _anim(self, b"hover", theme.DUR)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(*padding)
        outer.setSpacing(spacing)
        self.header = QHBoxLayout()
        self.header.setContentsMargins(0, 0, 0, 0)
        self.header.setSpacing(8)
        self.title = SectionLabel(title)
        if title:
            self.header.addWidget(self.title)
            self.header.addStretch(1)
            outer.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(spacing)
        outer.addLayout(self.body)

    def getHover(self):
        return self._hover

    def setHover(self, v):
        self._hover = v
        self.update()

    hover = pyqtProperty(float, getHover, setHover)

    def enterEvent(self, e):
        _go(self._ha, self._hover, 1.0)

    def leaveEvent(self, e):
        _go(self._ha, self._hover, 0.0)

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0.0, theme.mix(theme.CARD, theme.CARD_HI, 0.55 + 0.45 * self._hover))
        g.setColorAt(0.35, theme.CARD)
        g.setColorAt(1.0, theme.CARD)
        p.setBrush(g)
        p.setPen(QPen(theme.mix(theme.BORDER, theme.BORDER_HI, self._hover), 1))
        p.drawRoundedRect(r, theme.RADIUS, theme.RADIUS)
        # hairline top highlight
        p.setPen(QPen(QColor(255, 255, 255, 10), 1))
        p.drawLine(QPointF(r.left() + theme.RADIUS, r.top() + 1), QPointF(r.right() - theme.RADIUS, r.top() + 1))


class EffectCard(QWidget):
    """Selectable effect tile with a live mini preview."""

    clicked = pyqtSignal(int)
    COLS, ROWS = 12, 4

    def __init__(self, code: int, name: str, params: fx.Params, short: str | None = None, parent=None):
        super().__init__(parent)
        self.code = code
        self.name = short or name
        self.params = params
        self.setFixedSize(112, 80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(f"{name}  ·  0x{code:02x}")
        self._pixels = fx.grid(self.COLS, self.ROWS, aspect=0.32)
        self._mini_params = fx.Params(aspect=0.32)
        self._lift = 0.0
        self._sel = 0.0
        self._press = 0.0
        self._phase = 0.0
        self._last_paint = 0.0
        self._locked_text = ""
        self.selected = False

        self._la = _anim(self, b"lift", theme.DUR)
        self._sa = _anim(self, b"sel", theme.DUR_SLOW)
        self._pa = _anim(self, b"press", theme.DUR_FAST)
        # looping clock for the mini preview (QPropertyAnimation-driven)
        self._clock = QPropertyAnimation(self, b"phase", self)
        self._clock.setStartValue(0.0)
        self._clock.setEndValue(1.0)
        self._clock.setDuration(6000)
        self._clock.setLoopCount(-1)
        if code in fx.ANIMATED:
            self._clock.start()

    # animated properties ---------------------------------------------------
    def _get_lift(self):
        return self._lift

    def _set_lift(self, v):
        self._lift = v
        self.update()

    lift = pyqtProperty(float, _get_lift, _set_lift)

    def _get_sel(self):
        return self._sel

    def _set_sel(self, v):
        self._sel = v
        self.update()

    sel = pyqtProperty(float, _get_sel, _set_sel)

    def _get_press(self):
        return self._press

    def _set_press(self, v):
        self._press = v
        self.update()

    press = pyqtProperty(float, _get_press, _set_press)

    def _get_phase(self):
        return self._phase

    def _set_phase(self, v):
        self._phase = v
        now = time.monotonic()
        if now - self._last_paint > 0.075:  # ~13 fps is plenty for a thumbnail
            self._last_paint = now
            self.update()

    phase = pyqtProperty(float, _get_phase, _set_phase)

    # API ------------------------------------------------------------------
    def setSelected(self, on: bool):
        if on != self.selected:
            self.selected = on
            _go(self._sa, self._sel, 1.0 if on else 0.0)

    def setLocked(self, text: str):
        """Grey the card out with a reason tag ("" to unlock)."""
        self._locked_text = text
        self.setCursor(Qt.CursorShape.ForbiddenCursor if text else Qt.CursorShape.PointingHandCursor)
        self.update()

    def refresh(self):
        self.update()

    def set_running(self, on: bool):
        if self.code not in fx.ANIMATED:
            return
        if on and self._clock.state() == QPropertyAnimation.State.Paused:
            self._clock.resume()
        elif not on and self._clock.state() == QPropertyAnimation.State.Running:
            self._clock.pause()

    def clock_time(self) -> float:
        return (max(0, self._clock.currentLoop()) + self._phase) * 6.0

    # events -----------------------------------------------------------------
    def enterEvent(self, e):
        _go(self._la, self._lift, 1.0)

    def leaveEvent(self, e):
        _go(self._la, self._lift, 0.0)
        _go(self._pa, self._press, 0.0)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            _go(self._pa, self._press, 1.0)

    def mouseReleaseEvent(self, e):
        _go(self._pa, self._press, 0.0)
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            if not self._locked_text:
                self.clicked.emit(self.code)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) and not self._locked_text:
            self.clicked.emit(self.code)
        else:
            super().keyPressEvent(e)

    def _paint_chrome(self, p: QPainter, r: QRectF, lift: float):
        """Shadow, glow, background and border. Cached while at rest."""
        key = (round(lift, 3), round(self._sel, 3), round(self._press, 3), r.width(), r.height())
        resting = all(v in (0.0, 1.0) for v in key[:3])
        if resting and getattr(self, "_chrome_key", None) == key:
            p.drawPixmap(0, 0, self._chrome)
            return
        target = p
        if resting:
            dpr = self.devicePixelRatioF()
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            target = _painter(pm)
        glow_rect(target, r.translated(0, 2), 11, QColor(0, 0, 0), 2.2 * lift + 0.8, spread=6)
        glow_rect(target, r, 11, theme.ACCENT, 1.6 * self._sel, spread=7)
        bg = QLinearGradient(r.topLeft(), r.bottomLeft())
        bg.setColorAt(0.0, theme.mix(theme.CARD_HI, theme.mix(theme.CARD_HI, theme.ACCENT, 0.10), self._sel))
        bg.setColorAt(1.0, theme.mix(theme.CARD, theme.CARD_HI, lift * 0.6))
        target.setBrush(bg)
        border = theme.mix(theme.mix(theme.BORDER, theme.BORDER_HI, lift), theme.ACCENT, self._sel)
        target.setPen(QPen(border, 1.0 + 0.4 * self._sel))
        target.drawRoundedRect(r, 11, 11)
        if resting:
            target.end()
            self._chrome, self._chrome_key = pm, key
            p.drawPixmap(0, 0, pm)

    def paintEvent(self, e):
        p = _painter(self)
        locked = bool(self._locked_text)
        if locked:
            p.setOpacity(0.42)
        lift = self._lift * (0 if locked else 1)
        dy = -2.0 * lift + 1.0 * self._press
        r = QRectF(self.rect()).adjusted(4, 5, -4, -3).translated(0, dy)
        if self._press > 0:
            s = 0.025 * self._press
            r = r.adjusted(r.width() * s, r.height() * s, -r.width() * s, -r.height() * s)

        self._paint_chrome(p, r, lift)

        # mini preview
        pv = QRectF(r.left() + 7, r.top() + 7, r.width() - 14, 32)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#090b0f"))
        p.drawRoundedRect(pv, 7, 7)
        mp = self._mini_params
        mp.color, mp.colorful, mp.speed = self.params.color, self.params.colorful, 0.5
        mp.brightness = 9
        cols = fx.render(self.code, self._pixels, self.clock_time(), mp)
        gap = 1.6
        inner = pv.adjusted(4, 4, -4, -4)
        cw = (inner.width() - gap * (self.COLS - 1)) / self.COLS
        ch = (inner.height() - gap * (self.ROWS - 1)) / self.ROWS
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        base = QColor("#1a1e28")
        br, bg_, bb = base.redF(), base.greenF(), base.blueF()
        for i, c in enumerate(cols):
            row, col = divmod(i, self.COLS)
            kr = QRectF(inner.left() + col * (cw + gap), inner.top() + row * (ch + gap), cw, ch)
            inten = max(c)
            if inten > 0.01:
                m = min(1.0, 0.25 + inten)
                p.fillRect(kr, QColor.fromRgbF(br + (min(1, c[0]) - br) * m, bg_ + (min(1, c[1]) - bg_) * m,
                                               bb + (min(1, c[2]) - bb) * m))
            else:
                p.fillRect(kr, base)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # glass sheen
        sheen = QLinearGradient(pv.topLeft(), pv.bottomLeft())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 22))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 0))
        p.setBrush(sheen)
        p.drawRoundedRect(pv, 7, 7)

        # name + code
        p.setPen(theme.mix(theme.TEXT_DIM, theme.TEXT, max(lift, self._sel)))
        p.setFont(theme.font(11, W.DemiBold, spacing=0.1))
        tr = QRectF(r.left() + 9, pv.bottom() + 3, r.width() - 18, r.bottom() - pv.bottom() - 6)
        fm = QFontMetricsF(p.font())
        p.drawText(tr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.name, Qt.TextElideMode.ElideRight, tr.width()))

        # selected marker
        if self._sel > 0.01:
            c = QPointF(pv.right() - 6, pv.top() + 6)
            p.setBrush(theme.alpha(theme.ACCENT, 0.25 * self._sel))
            p.drawEllipse(c, 5.5 * self._sel, 5.5 * self._sel)
            p.setBrush(theme.alpha(theme.ACCENT, self._sel))
            p.drawEllipse(c, 2.6 * self._sel, 2.6 * self._sel)

        if locked:
            p.setOpacity(1.0)
            f = theme.font(9, W.Bold, spacing=1.0, caps=True)
            fm = QFontMetricsF(f)
            tw = fm.horizontalAdvance(self._locked_text.upper()) + 12
            tag = QRectF(pv.center().x() - tw / 2, pv.center().y() - 8, tw, 16)
            p.setBrush(theme.alpha(theme.BG_DEEP, 0.9))
            p.setPen(QPen(theme.alpha(theme.WARN, 0.6), 1))
            p.drawRoundedRect(tag, 8, 8)
            p.setPen(theme.WARN)
            p.setFont(f)
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, self._locked_text)


# =============================================================== sliders ==
class GlowSlider(QWidget):
    """Integer slider with gradient fill, tick dots and a glowing handle."""

    valueChanged = pyqtSignal(int)
    committed = pyqtSignal(int)

    def __init__(self, minimum=0, maximum=9, value=0, colors=(theme.ACCENT_DEEP, theme.ACCENT),
                 ticks=True, parent=None):
        super().__init__(parent)
        self._min, self._max = minimum, maximum
        self._value = value
        self._pos = float(value)
        self._colors = colors
        self._ticks = ticks
        self._hover = 0.0
        self._drag = 0.0
        self._dragging = False
        self.setFixedHeight(28)
        self.setMinimumWidth(120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._posa = _anim(self, b"pos", theme.DUR_FAST)
        self._ha = _anim(self, b"hover", theme.DUR)
        self._da = _anim(self, b"drag", theme.DUR_FAST)

    def _gp(self):
        return self._pos

    def _sp(self, v):
        self._pos = v
        self.update()

    pos = pyqtProperty(float, _gp, _sp)

    def _gh(self):
        return self._hover

    def _sh(self, v):
        self._hover = v
        self.update()

    hover = pyqtProperty(float, _gh, _sh)

    def _gd(self):
        return self._drag

    def _sd(self, v):
        self._drag = v
        self.update()

    drag = pyqtProperty(float, _gd, _sd)

    def value(self) -> int:
        return self._value

    def setValue(self, v: int, animate=True, emit=False):
        v = max(self._min, min(self._max, int(v)))
        changed = v != self._value
        self._value = v
        if animate:
            _go(self._posa, self._pos, float(v))
        else:
            self._pos = float(v)
            self.update()
        if changed and emit:
            self.valueChanged.emit(v)

    def _track(self) -> QRectF:
        return QRectF(10, self.height() / 2 - 3, self.width() - 20, 6)

    def _x_for(self, v: float) -> float:
        t = self._track()
        span = max(1, self._max - self._min)
        return t.left() + (v - self._min) / span * t.width()

    def _v_for(self, x: float) -> float:
        t = self._track()
        span = max(1, self._max - self._min)
        return self._min + max(0.0, min(1.0, (x - t.left()) / t.width())) * span

    def enterEvent(self, e):
        _go(self._ha, self._hover, 1.0)

    def leaveEvent(self, e):
        _go(self._ha, self._hover, 0.0)

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self._dragging = True
        _go(self._da, self._drag, 1.0)
        self._follow(e.position().x())

    def mouseMoveEvent(self, e):
        if self._dragging:
            self._follow(e.position().x())

    def _follow(self, x):
        v = self._v_for(x)
        self._posa.stop()
        self._pos = v
        nv = int(round(v))
        if nv != self._value:
            self._value = nv
            self.valueChanged.emit(nv)
        self.update()

    def mouseReleaseEvent(self, e):
        if not self._dragging:
            return
        self._dragging = False
        _go(self._da, self._drag, 0.0)
        _go(self._posa, self._pos, float(self._value))
        self.committed.emit(self._value)

    def wheelEvent(self, e):
        step = 1 if e.angleDelta().y() > 0 else -1
        old = self._value
        self.setValue(self._value + step, emit=True)
        if self._value != old:
            self.committed.emit(self._value)

    def keyPressEvent(self, e):
        k = e.key()
        step = {Qt.Key.Key_Right: 1, Qt.Key.Key_Up: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_Down: -1}.get(k)
        if step is None:
            return super().keyPressEvent(e)
        old = self._value
        self.setValue(self._value + step, emit=True)
        if self._value != old:
            self.committed.emit(self._value)

    def paintEvent(self, e):
        p = _painter(self)
        if not self.isEnabled():
            p.setOpacity(0.4)
        t = self._track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.INSET)
        p.drawRoundedRect(t.adjusted(-1, -1, 1, 1), 4, 4)
        p.setBrush(QColor("#1f2431"))
        p.drawRoundedRect(t, 3, 3)
        hx = self._x_for(self._pos)
        fill = QRectF(t.left(), t.top(), max(0.0, hx - t.left()), t.height())
        g = QLinearGradient(t.topLeft(), t.topRight())
        g.setColorAt(0.0, self._colors[0])
        g.setColorAt(1.0, self._colors[1])
        if fill.width() > 0:
            # glow under the fill
            p.setBrush(theme.alpha(self._colors[1], 0.14))
            p.drawRoundedRect(fill.adjusted(-1, -3, 1, 3), 6, 6)
            p.setBrush(g)
            p.drawRoundedRect(fill, 3, 3)
        if self._ticks and (self._max - self._min) <= 12:
            for v in range(self._min, self._max + 1):
                x = self._x_for(v)
                on = v <= self._pos + 1e-6
                p.setBrush(QColor(255, 255, 255, 150) if on else QColor(255, 255, 255, 34))
                p.drawEllipse(QPointF(x, t.center().y()), 1.3, 1.3)
        # handle
        c = QPointF(hx, t.center().y())
        halo = 9 + 4 * self._hover + 4 * self._drag
        rg = QRadialGradient(c, halo + 4)
        rg.setColorAt(0.0, theme.alpha(self._colors[1], 0.35 * (0.35 + 0.65 * max(self._hover, self._drag))))
        rg.setColorAt(1.0, theme.alpha(self._colors[1], 0.0))
        p.setBrush(rg)
        p.drawEllipse(c, halo + 4, halo + 4)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawEllipse(c + QPointF(0, 1.2), 8.5, 8.5)
        hg = QLinearGradient(c - QPointF(0, 8), c + QPointF(0, 8))
        hg.setColorAt(0.0, QColor("#ffffff"))
        hg.setColorAt(1.0, QColor("#d6dde9"))
        p.setBrush(hg)
        p.setPen(QPen(theme.mix(self._colors[1], QColor("#ffffff"), 0.2), 2.0))
        p.drawEllipse(c, 7.5 - 0.6 * self._drag, 7.5 - 0.6 * self._drag)
        if self.hasFocus():
            p.setPen(QPen(theme.alpha(theme.ACCENT, 0.5), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 11.5, 11.5)


class SunIcon(QWidget):
    """Sun that grows rays and glow with brightness (animated)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self._level = 1.0
        self._a = _anim(self, b"level", theme.DUR_SLOW)

    def _g(self):
        return self._level

    def _s(self, v):
        self._level = v
        self.update()

    level = pyqtProperty(float, _g, _s)

    def setLevel(self, v: float):
        _go(self._a, self._level, max(0.0, min(1.0, v)))

    def paintEvent(self, e):
        p = _painter(self)
        L = self._level
        c = QPointF(self.width() / 2, self.height() / 2)
        col = theme.mix(QColor("#4d5568"), QColor("#FFE58A"), L)
        if L > 0.02:
            rg = QRadialGradient(c, 15)
            rg.setColorAt(0.0, theme.alpha(QColor("#FFD35A"), 0.55 * L))
            rg.setColorAt(1.0, theme.alpha(QColor("#FFD35A"), 0.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rg)
            p.drawEllipse(c, 15, 15)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        core = 3.8 + 1.6 * L
        p.drawEllipse(c, core, core)
        pen = QPen(col, 1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r0 = core + 2.6
        r1 = r0 + 1.2 + 4.2 * L
        for i in range(8):
            a = i / 8 * math.tau
            p.drawLine(QPointF(c.x() + math.cos(a) * r0, c.y() + math.sin(a) * r0),
                       QPointF(c.x() + math.cos(a) * r1, c.y() + math.sin(a) * r1))


class SpeedIcon(QWidget):
    """Three chevrons whose shimmer races faster as speed goes up."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self._phase = 0.0
        self._speed = 0.5
        self._active = True
        self._clock = QPropertyAnimation(self, b"phase", self)
        self._clock.setStartValue(0.0)
        self._clock.setEndValue(1.0)
        self._clock.setLoopCount(-1)
        self._apply_speed()
        self._clock.start()

    def _g(self):
        return self._phase

    def _s(self, v):
        self._phase = v
        now = time.monotonic()
        if now - getattr(self, "_lp", 0.0) > 0.033:
            self._lp = now
            self.update()

    phase = pyqtProperty(float, _g, _s)

    def _apply_speed(self):
        self._clock.setDuration(int(1700 - 1350 * self._speed))

    def setSpeed(self, s: float):
        self._speed = max(0.0, min(1.0, s))
        self._apply_speed()

    def setActive(self, on: bool):
        self._active = on
        self.update()

    def paintEvent(self, e):
        p = _painter(self)
        for i in range(3):
            w = 0.5 + 0.5 * math.cos(math.tau * (self._phase - i / 3))
            a = (0.25 + 0.75 * w) if self._active else 0.25
            col = theme.mix(theme.ACCENT, theme.VIOLET, i / 2)
            pen = QPen(theme.alpha(col, a), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            x = 7 + i * 6
            path = QPainterPath(QPointF(x, 9))
            path.lineTo(QPointF(x + 5, 15))
            path.lineTo(QPointF(x, 21))
            p.drawPath(path)


# ================================================================ toggle ==
class ToggleSwitch(QWidget):
    toggled = pyqtSignal(bool)

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setFixedSize(48, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._checked = checked
        self._pos = 1.0 if checked else 0.0
        self._hover = 0.0
        self._a = _anim(self, b"pos", theme.DUR_SLOW)
        self._ha = _anim(self, b"hover", theme.DUR)

    def _g(self):
        return self._pos

    def _s(self, v):
        self._pos = v
        self.update()

    pos = pyqtProperty(float, _g, _s)

    def _gh(self):
        return self._hover

    def _sh(self, v):
        self._hover = v
        self.update()

    hover = pyqtProperty(float, _gh, _sh)

    def isChecked(self):
        return self._checked

    def setChecked(self, on: bool, emit=False, animate=True):
        if on == self._checked:
            return
        self._checked = on
        if animate:
            _go(self._a, self._pos, 1.0 if on else 0.0)
        else:
            self._pos = 1.0 if on else 0.0
            self.update()
        if emit:
            self.toggled.emit(on)

    def enterEvent(self, e):
        _go(self._ha, self._hover, 1.0)

    def leaveEvent(self, e):
        _go(self._ha, self._hover, 0.0)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.setChecked(not self._checked, emit=True)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return):
            self.setChecked(not self._checked, emit=True)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = _painter(self)
        if not self.isEnabled():
            p.setOpacity(0.4)
        t = self._pos
        r = QRectF(3, 4, self.width() - 6, self.height() - 8)
        glow_rect(p, r, r.height() / 2, theme.ACCENT, 1.4 * t, spread=5)
        off = QColor("#1f2431")
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0.0, theme.mix(off, theme.ACCENT_DEEP, t))
        g.setColorAt(1.0, theme.mix(off, theme.ACCENT, t))
        p.setBrush(g)
        p.setPen(QPen(theme.mix(theme.mix(theme.BORDER, theme.BORDER_HI, self._hover), theme.ACCENT, t), 1))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        kr = r.height() / 2 - 2.5
        cx = r.left() + 2.5 + kr + t * (r.width() - 5 - 2 * kr)
        c = QPointF(cx, r.center().y())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawEllipse(c + QPointF(0, 1.2), kr + 0.6, kr + 0.6)
        kg = QLinearGradient(c - QPointF(0, kr), c + QPointF(0, kr))
        kg.setColorAt(0.0, QColor("#ffffff"))
        kg.setColorAt(1.0, theme.mix(QColor("#c9d1de"), QColor("#e8fbff"), t))
        p.setBrush(kg)
        p.drawEllipse(c, kr, kr)


# ============================================================ colour wheel ==
class ColorWheel(QWidget):
    """Hue ring around a saturation/value square."""

    colorChanged = pyqtSignal(QColor)
    colorCommitted = pyqtSignal(QColor)
    RING = 13

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(150, 150)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._h, self._s, self._v = 0.52, 0.87, 1.0
        self._mode = None
        self._hover_ring = False

    def color(self) -> QColor:
        return QColor.fromHsvF(self._h % 1.0, self._s, self._v)

    def setColor(self, c: QColor):
        h, s, v, _ = c.getHsvF()
        if h is not None and h >= 0 and s > 0.001:
            self._h = h
        self._s, self._v = s, v
        self.update()

    # geometry
    def _c(self):
        return QPointF(self.width() / 2, self.height() / 2)

    def _R(self):
        return min(self.width(), self.height()) / 2 - 3

    def _sq(self) -> QRectF:
        ri = self._R() - self.RING - 5
        half = ri / math.sqrt(2) - 1
        c = self._c()
        return QRectF(c.x() - half, c.y() - half, half * 2, half * 2)

    def mousePressEvent(self, e):
        pos = e.position()
        d = math.hypot(pos.x() - self._c().x(), pos.y() - self._c().y())
        if d >= self._R() - self.RING - 4:
            self._mode = "ring"
        elif self._sq().adjusted(-6, -6, 6, 6).contains(pos):
            self._mode = "sq"
        else:
            self._mode = None
        self._drag(pos)

    def mouseMoveEvent(self, e):
        if self._mode:
            self._drag(e.position())

    def mouseReleaseEvent(self, e):
        if self._mode:
            self._mode = None
            self.colorCommitted.emit(self.color())

    def _drag(self, pos):
        c = self._c()
        if self._mode == "ring":
            ang = math.atan2(-(pos.y() - c.y()), pos.x() - c.x())
            self._h = (ang / math.tau) % 1.0
        elif self._mode == "sq":
            sq = self._sq()
            self._s = max(0.0, min(1.0, (pos.x() - sq.left()) / sq.width()))
            self._v = max(0.0, min(1.0, 1.0 - (pos.y() - sq.top()) / sq.height()))
        else:
            return
        self.update()
        self.colorChanged.emit(self.color())

    def paintEvent(self, e):
        p = _painter(self)
        c, R = self._c(), self._R()
        # ring
        cg = QConicalGradient(c, 0)
        for i in range(13):
            cg.setColorAt(i / 12, QColor.fromHsvF((i / 12) % 1.0, 1.0, 1.0))
        ring = QPainterPath()
        ring.addEllipse(c, R, R)
        inner = QPainterPath()
        inner.addEllipse(c, R - self.RING, R - self.RING)
        ring = ring.subtracted(inner)
        # soft outer glow of current hue
        hue_col = QColor.fromHsvF(self._h % 1.0, 1, 1)
        rg = QRadialGradient(c, R + 3)
        rg.setColorAt((R - self.RING) / (R + 3), theme.alpha(hue_col, 0.0))
        rg.setColorAt(R / (R + 3), theme.alpha(hue_col, 0.18))
        rg.setColorAt(1.0, theme.alpha(hue_col, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rg)
        p.drawEllipse(c, R + 3, R + 3)
        p.setBrush(cg)
        p.drawPath(ring)
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, R - self.RING, R - self.RING)

        # SV square
        sq = self._sq()
        g1 = QLinearGradient(sq.topLeft(), sq.topRight())
        g1.setColorAt(0.0, QColor("#ffffff"))
        g1.setColorAt(1.0, hue_col)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g1)
        p.drawRoundedRect(sq, 5, 5)
        g2 = QLinearGradient(sq.topLeft(), sq.bottomLeft())
        g2.setColorAt(0.0, QColor(0, 0, 0, 0))
        g2.setColorAt(1.0, QColor(0, 0, 0, 255))
        p.setBrush(g2)
        p.drawRoundedRect(sq, 5, 5)
        p.setPen(QPen(QColor(255, 255, 255, 25), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(sq, 5, 5)

        # handles
        ang = self._h * math.tau
        rm = R - self.RING / 2
        hp = QPointF(c.x() + math.cos(ang) * rm, c.y() - math.sin(ang) * rm)
        self._handle(p, hp, hue_col, 7.5)
        sp = QPointF(sq.left() + self._s * sq.width(), sq.top() + (1 - self._v) * sq.height())
        self._handle(p, sp, self.color(), 7.0)

    @staticmethod
    def _handle(p, pt, fill, r):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawEllipse(pt + QPointF(0, 1.2), r + 1, r + 1)
        p.setBrush(fill)
        p.setPen(QPen(QColor("#ffffff"), 2.2))
        p.drawEllipse(pt, r, r)


class Swatch(QWidget):
    clicked = pyqtSignal(QColor)

    def __init__(self, name: str, hexcol: str, parent=None):
        super().__init__(parent)
        self.color = QColor(hexcol)
        self.setToolTip(f"{name}  ·  {hexcol.upper()}")
        self.setFixedSize(28, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._hover = 0.0
        self._sel = 0.0
        self.selected = False
        self._ha = _anim(self, b"hover", theme.DUR)
        self._sa = _anim(self, b"sel", theme.DUR_SLOW)

    def _gh(self):
        return self._hover

    def _sh(self, v):
        self._hover = v
        self.update()

    hover = pyqtProperty(float, _gh, _sh)

    def _gs(self):
        return self._sel

    def _ss(self, v):
        self._sel = v
        self.update()

    sel = pyqtProperty(float, _gs, _ss)

    def setSelected(self, on):
        if on != self.selected:
            self.selected = on
            _go(self._sa, self._sel, 1.0 if on else 0.0)

    def enterEvent(self, e):
        _go(self._ha, self._hover, 1.0)

    def leaveEvent(self, e):
        _go(self._ha, self._hover, 0.0)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.color)

    def paintEvent(self, e):
        p = _painter(self)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = 8.5 + 1.2 * self._hover - 1.0 * self._sel
        rg = QRadialGradient(c, 14)
        rg.setColorAt(0.4, theme.alpha(self.color, 0.35 * max(self._hover, self._sel)))
        rg.setColorAt(1.0, theme.alpha(self.color, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rg)
        p.drawEllipse(c, 14, 14)
        if self._sel > 0.01:
            p.setPen(QPen(theme.alpha(QColor("#ffffff"), 0.9 * self._sel), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, r + 3.2, r + 3.2)
        g = QLinearGradient(c - QPointF(0, r), c + QPointF(0, r))
        g.setColorAt(0.0, theme.mix(self.color, QColor("#ffffff"), 0.18))
        g.setColorAt(1.0, theme.mix(self.color, QColor("#000000"), 0.18))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(g)
        p.drawEllipse(c, r, r)


class HexInput(QLineEdit):
    """`#RRGGBB` field with a validator; emits `colorEntered` on Enter/blur."""

    colorEntered = pyqtSignal(QColor)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setValidator(QRegularExpressionValidator(QRegularExpression(r"#?[0-9A-Fa-f]{0,6}"), self))
        self.setFixedHeight(32)
        self.setMaxLength(7)
        self.editingFinished.connect(self._done)

    def setColor(self, c: QColor):
        if not self.hasFocus():
            self.setText(c.name().upper())

    def _done(self):
        t = self.text().lstrip("#")
        if len(t) == 3:
            t = "".join(ch * 2 for ch in t)
        if len(t) == 6:
            self.setText("#" + t.upper())
            self.colorEntered.emit(QColor("#" + t))


class ColorChip(QWidget):
    """Large current-colour chip with glow."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(32, 32)
        self._c = QColor(theme.ACCENT)
        self._a = QVariantAnimation(self)
        self._a.setDuration(theme.DUR)
        self._a.setEasingCurve(theme.EASE)
        self._a.valueChanged.connect(self._tick)

    def _tick(self, v):
        self._c = v
        self.update()

    def setColor(self, c: QColor):
        self._a.stop()
        self._a.setStartValue(QColor(self._c))
        self._a.setEndValue(QColor(c))
        self._a.start()

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        glow_rect(p, r, 8, self._c, 1.2, spread=3)
        p.setPen(QPen(QColor(255, 255, 255, 50), 1))
        p.setBrush(self._c)
        p.drawRoundedRect(r, 8, 8)


# ====================================================== segmented / stepper ==
class SegmentedControl(QWidget):
    currentChanged = pyqtSignal(int)

    def __init__(self, options: list[str], parent=None):
        super().__init__(parent)
        self._opts = options
        self._idx = 0
        self._x = 0.0
        self._hover_idx = -1
        self.setFixedHeight(34)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._a = _anim(self, b"x", theme.DUR_SLOW)

    def _g(self):
        return self._x

    def _s(self, v):
        self._x = v
        self.update()

    x = pyqtProperty(float, _g, _s)

    def currentIndex(self):
        return self._idx

    def setCurrentIndex(self, i: int, emit=False, animate=True):
        i = max(0, min(len(self._opts) - 1, i))
        changed = i != self._idx
        self._idx = i
        if animate:
            _go(self._a, self._x, float(i))
        else:
            self._x = float(i)
            self.update()
        if changed and emit:
            self.currentChanged.emit(i)

    def _seg_w(self):
        return (self.width() - 6) / len(self._opts)

    def mouseMoveEvent(self, e):
        i = int((e.position().x() - 3) // self._seg_w())
        if i != self._hover_idx:
            self._hover_idx = i
            self.update()

    def leaveEvent(self, e):
        self._hover_idx = -1
        self.update()

    def mouseReleaseEvent(self, e):
        i = int((e.position().x() - 3) // self._seg_w())
        if 0 <= i < len(self._opts):
            self.setCurrentIndex(i, emit=True)

    def paintEvent(self, e):
        p = _painter(self)
        if not self.isEnabled():
            p.setOpacity(0.4)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(theme.BORDER, 1))
        p.setBrush(theme.INSET)
        p.drawRoundedRect(r, 10, 10)
        sw = self._seg_w()
        hl = QRectF(3 + self._x * sw, 3, sw, self.height() - 6)
        glow_rect(p, hl, 8, theme.ACCENT, 0.5, spread=3)
        g = QLinearGradient(hl.topLeft(), hl.bottomLeft())
        g.setColorAt(0.0, QColor("#283041"))
        g.setColorAt(1.0, QColor("#1e2430"))
        p.setBrush(g)
        p.setPen(QPen(theme.alpha(theme.ACCENT, 0.55), 1))
        p.drawRoundedRect(hl, 8, 8)
        p.setFont(theme.font(12, W.DemiBold))
        for i, o in enumerate(self._opts):
            cr = QRectF(3 + i * sw, 3, sw, self.height() - 6)
            near = max(0.0, 1.0 - abs(self._x - i))
            col = theme.mix(theme.TEXT_DIM, theme.TEXT, near)
            if i == self._hover_idx and i != self._idx:
                col = theme.mix(col, theme.TEXT, 0.5)
            p.setPen(col)
            p.drawText(cr, Qt.AlignmentFlag.AlignCenter, o)


class Stepper(QWidget):
    valueChanged = pyqtSignal(int)

    def __init__(self, minimum=1, maximum=255, value=10, suffix=" min",
                 skip=frozenset(), parent=None):
        super().__init__(parent)
        self._min, self._max, self._value, self._suffix = minimum, maximum, value, suffix
        self._skip = frozenset(skip)
        self.setFixedHeight(34)
        self.setMinimumWidth(120)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._hover = 0       # -1 minus, 1 plus, 0 none
        self._pressed = 0
        self._repeat = QTimer(self)
        self._repeat.timeout.connect(self._on_repeat)
        self._fade = 1.0
        self._fa = _anim(self, b"fade", theme.DUR)

    def _gf(self):
        return self._fade

    def _sf(self, v):
        self._fade = v
        self.update()

    fade = pyqtProperty(float, _gf, _sf)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.EnabledChange:
            _go(self._fa, self._fade, 1.0 if self.isEnabled() else 0.35)

    def value(self):
        return self._value

    def _resolve(self, v: int) -> int:
        """Clamp to range, then walk upward past any skipped value."""
        v = max(self._min, min(self._max, int(v)))
        if v not in self._skip:
            return v
        for _ in range(self._max - self._min + 2):
            v += 1
            if v > self._max:
                v = self._min
            if v not in self._skip:
                return v
        return v

    def _step(self, delta: int) -> None:
        """Move `delta` positions, jumping over skipped values in the
        direction of travel (stepping down from 4 must not bounce back up)."""
        v = self._value + delta
        guard = self._max - self._min + 2
        while guard and v in self._skip:
            v += delta
            guard -= 1
        self.setValue(max(self._min, min(self._max, v)), emit=True)

    def setValue(self, v, emit=False):
        v = self._resolve(v)
        if v != self._value:
            self._value = v
            self.update()
            if emit:
                self.valueChanged.emit(v)

    def _zone(self, x):
        if x < 34:
            return -1
        if x > self.width() - 34:
            return 1
        return 0

    def mouseMoveEvent(self, e):
        z = self._zone(e.position().x())
        if z != self._hover:
            self._hover = z
            self.setCursor(Qt.CursorShape.PointingHandCursor if z else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self._hover = 0
        self.update()

    def mousePressEvent(self, e):
        z = self._zone(e.position().x())
        if z:
            self._pressed = z
            self._step(z)
            self._repeat.start(380)
            self.update()

    def _on_repeat(self):
        self._repeat.setInterval(55)
        self._step(self._pressed)

    def mouseReleaseEvent(self, e):
        self._pressed = 0
        self._repeat.stop()
        self.update()

    def wheelEvent(self, e):
        self._step(1 if e.angleDelta().y() > 0 else -1)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Up, Qt.Key.Key_Right, Qt.Key.Key_Plus):
            self._step(1)
        elif k in (Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Minus):
            self._step(-1)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = _painter(self)
        p.setOpacity(self._fade)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(theme.ACCENT if self.hasFocus() else theme.BORDER, 1))
        p.setBrush(theme.INSET)
        p.drawRoundedRect(r, 10, 10)
        for z, br in ((-1, QRectF(3, 3, 28, self.height() - 6)),
                      (1, QRectF(self.width() - 31, 3, 28, self.height() - 6))):
            on = self.isEnabled() and (self._hover == z or self._pressed == z)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#283041") if self._pressed == z else (QColor("#222837") if on else Qt.GlobalColor.transparent))
            p.drawRoundedRect(br, 8, 8)
            pen = QPen(theme.ACCENT if on else theme.TEXT_DIM, 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            c = br.center()
            p.drawLine(QPointF(c.x() - 4.5, c.y()), QPointF(c.x() + 4.5, c.y()))
            if z == 1:
                p.drawLine(QPointF(c.x(), c.y() - 4.5), QPointF(c.x(), c.y() + 4.5))
        p.setPen(theme.TEXT)
        p.setFont(theme.font(13, W.Bold, mono=True))
        fm = QFontMetricsF(p.font())
        num = str(self._value)
        p.drawText(QRectF(34, 0, self.width() - 68, self.height()), Qt.AlignmentFlag.AlignCenter,
                   num + " ")
        nw = fm.horizontalAdvance(num + " ")
        p.setFont(theme.font(11, W.Medium))
        p.setPen(theme.TEXT_DIM)
        tx = self.width() / 2 + nw / 2 - 2
        p.drawText(QRectF(tx, 0, 60, self.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self._suffix.strip())


# ============================================================ header bits ==
class BatteryIndicator(QWidget):
    """Battery glyph + percentage; colour by level, bolt when charging."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(92, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._level = 0.0
        self._known = False
        self._charging = False
        self._value = None
        self._a = _anim(self, b"level", 420)
        self.setToolTip("Battery: unknown")

    def _g(self):
        return self._level

    def _s(self, v):
        self._level = v
        self.update()

    level = pyqtProperty(float, _g, _s)

    def setBattery(self, value: int | None, charging: bool = False, source: str = ""):
        self._known = value is not None
        self._charging = charging
        self._value = value
        if value is not None:
            _go(self._a, self._level, max(0.0, min(1.0, value / 100)))
        self.setToolTip(f"Battery: {value}%{' · charging' if charging else ''}\n{source}" if value is not None
                        else ("Battery: charging" if charging else "Battery: unknown") + (f"\n{source}" if source else ""))
        self.update()

    @staticmethod
    def color_for(v: float) -> QColor:
        if v > 0.5:
            return theme.OK
        if v >= 0.2:
            return theme.MID
        return theme.DANGER

    def mouseReleaseEvent(self, e):
        self.clicked.emit()

    def paintEvent(self, e):
        p = _painter(self)
        body = QRectF(6, 9, 26, 13)
        known = self._known
        col = self.color_for(self._level) if known else theme.TEXT_MUTED
        if self._charging and not known:
            col = theme.ACCENT
        # glow
        if known:
            glow_rect(p, body, 3.5, col, 0.7, spread=4)
        p.setPen(QPen(theme.mix(theme.TEXT_DIM, col, 0.5) if known else theme.TEXT_MUTED, 1.4))
        p.setBrush(theme.alpha(theme.BG_DEEP, 0.6))
        p.drawRoundedRect(body, 3.5, 3.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.mix(theme.TEXT_DIM, col, 0.5) if known else theme.TEXT_MUTED)
        p.drawRoundedRect(QRectF(body.right() + 1.2, body.center().y() - 2.6, 2.4, 5.2), 1, 1)
        if known:
            inner = body.adjusted(2.2, 2.2, -2.2, -2.2)
            fr = QRectF(inner.left(), inner.top(), max(1.5, inner.width() * self._level), inner.height())
            g = QLinearGradient(fr.topLeft(), fr.bottomLeft())
            g.setColorAt(0.0, theme.mix(col, QColor("#ffffff"), 0.25))
            g.setColorAt(1.0, col)
            p.setBrush(g)
            p.drawRoundedRect(fr, 1.6, 1.6)
        if self._charging:
            c = body.center()
            bolt = QPainterPath(QPointF(c.x() + 1.2, c.y() - 6.5))
            bolt.lineTo(QPointF(c.x() - 3.2, c.y() + 0.8))
            bolt.lineTo(QPointF(c.x() - 0.2, c.y() + 0.8))
            bolt.lineTo(QPointF(c.x() - 1.2, c.y() + 6.5))
            bolt.lineTo(QPointF(c.x() + 3.2, c.y() - 0.8))
            bolt.lineTo(QPointF(c.x() + 0.2, c.y() - 0.8))
            bolt.closeSubpath()
            p.setPen(QPen(theme.BG_DEEP, 1.6))
            p.setBrush(QColor("#ffffff"))
            p.drawPath(bolt)
        p.setFont(theme.font(13, W.Bold, mono=True))
        p.setPen(theme.TEXT if known else theme.TEXT_MUTED)
        txt = f"{self._value}%" if known else "--"
        p.drawText(QRectF(40, 0, self.width() - 40, self.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)


class ConnectionBadge(QWidget):
    """● WIRED / ● WIRELESS 2.4G pill with a breathing status dot."""

    STATES = {
        "wired": ("WIRED", theme.ACCENT),
        "wireless": ("WIRELESS 2.4G", QColor("#A98BFF")),
        "none": ("NOT CONNECTED", theme.TEXT_MUTED),
        "no_permission": ("NO USB ACCESS", theme.WARN),
        "demo": ("DEMO", theme.WARN),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "none"
        self._color = QColor(theme.TEXT_MUTED)
        self._text = "NOT CONNECTED"
        self._phase = 0.0
        self._font = theme.font(11, W.Bold, spacing=1.3)
        self.setFixedHeight(30)
        self._resize()
        self._pulse = QPropertyAnimation(self, b"phase", self)
        self._pulse.setStartValue(0.0)
        self._pulse.setEndValue(1.0)
        self._pulse.setDuration(1900)
        self._pulse.setLoopCount(-1)
        self._ca = QVariantAnimation(self)
        self._ca.setDuration(theme.DUR_SLOW)
        self._ca.setEasingCurve(theme.EASE)
        self._ca.valueChanged.connect(self._on_color)

    def _g(self):
        return self._phase

    def _s(self, v):
        self._phase = v
        self.update()

    phase = pyqtProperty(float, _g, _s)

    def _on_color(self, c):
        self._color = c
        self.update()

    def _resize(self):
        fm = QFontMetricsF(self._font)
        self.setFixedWidth(int(fm.horizontalAdvance(self._text) + 40))

    def state(self):
        return self._state

    def setState(self, state: str, tooltip: str = ""):
        text, col = self.STATES.get(state, self.STATES["none"])
        self._state = state
        self._text = text
        self._resize()
        self._ca.stop()
        self._ca.setStartValue(QColor(self._color))
        self._ca.setEndValue(QColor(col))
        self._ca.start()
        if state in ("wired", "wireless"):
            self._pulse.start()
        else:
            self._pulse.stop()
            self._phase = 0.0
        self.setToolTip(tooltip)
        self.update()

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)
        col = self._color
        p.setPen(QPen(theme.alpha(col, 0.40), 1))
        p.setBrush(theme.alpha(col, 0.09))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        c = QPointF(r.left() + 14, r.center().y())
        if self._state in ("wired", "wireless"):
            k = self._phase
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.alpha(col, 0.45 * (1 - k)))
            p.drawEllipse(c, 3.5 + 6 * k, 3.5 + 6 * k)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(c, 3.5, 3.5)
        p.setPen(theme.mix(col, theme.TEXT, 0.35))
        p.setFont(self._font)
        p.drawText(r.adjusted(25, 0, -10, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._text)


class ActivityIndicator(QWidget):
    """Spinner + caption shown while hardware writes are in flight."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(190, 30)
        self._text = ""
        self._op = 0.0
        self._rot = 0.0
        self._oa = _anim(self, b"op", theme.DUR)
        self._spin = QPropertyAnimation(self, b"rot", self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.setDuration(900)
        self._spin.setLoopCount(-1)

    def _go_(self):
        return self._op

    def _so(self, v):
        self._op = v
        self.update()

    op = pyqtProperty(float, _go_, _so)

    def _gr(self):
        return self._rot

    def _sr(self, v):
        self._rot = v
        if self._op > 0:
            self.update()

    rot = pyqtProperty(float, _gr, _sr)

    def setBusy(self, text: str | None):
        if text:
            self._text = text
            self._spin.start()
            _go(self._oa, self._op, 1.0)
        else:
            _go(self._oa, self._op, 0.0)
            QTimer.singleShot(theme.DUR + 20, lambda: self._op < 0.05 and self._spin.stop())

    def paintEvent(self, e):
        if self._op <= 0.01:
            return
        p = _painter(self)
        p.setOpacity(self._op)
        c = QPointF(self.width() - 14, self.height() / 2)
        p.setPen(QPen(theme.alpha(theme.ACCENT, 0.18), 2.2))
        p.drawEllipse(c, 7, 7)
        pen = QPen(theme.ACCENT, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(QRectF(c.x() - 7, c.y() - 7, 14, 14), int(-self._rot * 16), 100 * 16)
        p.setPen(theme.TEXT_DIM)
        p.setFont(theme.font(12, W.Medium))
        p.drawText(QRectF(0, 0, self.width() - 28, self.height()),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._text)


class LogoMark(QWidget):
    """Our mark: a glowing keycap seen from above."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 38)

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(5, 5, 28, 28)
        glow_rect(p, r, 8, theme.ACCENT, 1.5, spread=5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor("#1f2633"))
        g.setColorAt(1.0, QColor("#0f1218"))
        stroke = QLinearGradient(r.topLeft(), r.bottomRight())
        stroke.setColorAt(0.0, theme.ACCENT)
        stroke.setColorAt(1.0, theme.VIOLET)
        p.setBrush(g)
        p.setPen(QPen(stroke, 1.6))
        p.drawRoundedRect(r, 8, 8)
        top = r.adjusted(5.5, 4.5, -5.5, -8)
        tg = QLinearGradient(top.topLeft(), top.bottomLeft())
        tg.setColorAt(0.0, QColor("#2d3546"))
        tg.setColorAt(1.0, QColor("#1b212c"))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(tg)
        p.drawRoundedRect(top, 4, 4)
        lg = QLinearGradient(top.topLeft(), top.topRight())
        lg.setColorAt(0.0, theme.ACCENT)
        lg.setColorAt(1.0, theme.VIOLET)
        pen = QPen(lg, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(r.left() + 8, r.bottom() - 4.2), QPointF(r.right() - 8, r.bottom() - 4.2))


# ================================================================= toasts ==
class Toast(QWidget):
    KINDS = {
        "ok": (theme.ACCENT, "✓"),
        "info": (QColor("#A98BFF"), "i"),
        "warn": (theme.WARN, "!"),
        "error": (theme.DANGER, "×"),
    }

    def __init__(self, text: str, kind: str, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._text = text
        self._col, self._glyph = self.KINDS.get(kind, self.KINDS["info"])
        self._p = 0.0
        self._font = theme.font(13, W.DemiBold)
        fm = QFontMetricsF(self._font)
        self.setFixedSize(int(min(560, fm.horizontalAdvance(text) + 66)), 44)
        self._a = _anim(self, b"progress", theme.DUR_SLOW)

    def _g(self):
        return self._p

    def _s(self, v):
        self._p = v
        self.update()

    progress = pyqtProperty(float, _g, _s)

    def paintEvent(self, e):
        p = _painter(self)
        p.setOpacity(max(0.0, min(1.0, self._p)))
        dy = (1 - self._p) * 10
        r = QRectF(self.rect()).adjusted(6, 4 + dy, -6, -6 + dy)
        glow_rect(p, r.translated(0, 3), r.height() / 2, QColor(0, 0, 0), 3.0, spread=6)
        glow_rect(p, r, r.height() / 2, self._col, 0.6, spread=4)
        p.setPen(QPen(theme.alpha(self._col, 0.45), 1))
        p.setBrush(QColor(24, 28, 38, 245))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        c = QPointF(r.left() + 17, r.center().y())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.alpha(self._col, 0.18))
        p.drawEllipse(c, 10, 10)
        p.setPen(self._col)
        p.setFont(theme.font(13, W.Black))
        p.drawText(QRectF(c.x() - 10, c.y() - 10, 20, 20), Qt.AlignmentFlag.AlignCenter, self._glyph)
        p.setPen(theme.TEXT)
        p.setFont(self._font)
        fm = QFontMetricsF(self._font)
        tr = r.adjusted(36, 0, -14, 0)
        p.drawText(tr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self._text, Qt.TextElideMode.ElideRight, tr.width()))


class ToastHost:
    """Stacks toasts bottom-centre over a parent widget."""

    def __init__(self, parent: QWidget, bottom_margin: int = 22):
        self.parent = parent
        self.bottom = bottom_margin
        self.toasts: list[Toast] = []

    def show(self, text: str, kind: str = "ok", ms: int = 2600):
        t = Toast(text, kind, self.parent)
        self.toasts.append(t)
        if len(self.toasts) > 3:
            self._dismiss(self.toasts[0])
        self._relayout()
        t.show()
        t.raise_()
        _go(t._a, 0.0, 1.0)
        QTimer.singleShot(ms, lambda: self._dismiss(t))

    def _dismiss(self, t: Toast):
        if t not in self.toasts:
            return
        self.toasts.remove(t)
        t._a.stop()
        t._a.setStartValue(t._p)
        t._a.setEndValue(0.0)
        t._a.finished.connect(t.deleteLater)
        t._a.start()
        self._relayout()

    def _relayout(self):
        y = self.parent.height() - self.bottom
        for t in reversed(self.toasts):
            y -= t.height()
            target = QPointF((self.parent.width() - t.width()) / 2, y).toPoint()
            if t.pos() == target or not t.isVisible():
                t.move(target)
            else:
                a = QPropertyAnimation(t, b"pos", t)
                a.setDuration(theme.DUR)
                a.setEasingCurve(theme.EASE)
                a.setEndValue(target)
                a.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
            y -= 4

    def reposition(self):
        self._relayout()


class ColorfulStrip(QWidget):
    """Animated preview of colourful mode: a flowing spectrum when on,
    the single fixed colour when off (cross-faded)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(22)
        self._on = 0.0
        self._phase = 0.0
        self._color = QColor(theme.ACCENT)
        self._oa = _anim(self, b"on", theme.DUR_SLOW)
        self._clock = QPropertyAnimation(self, b"phase", self)
        self._clock.setStartValue(0.0)
        self._clock.setEndValue(1.0)
        self._clock.setDuration(5200)
        self._clock.setLoopCount(-1)
        self._clock.start()

    def _go_(self):
        return self._on

    def _so(self, v):
        self._on = v
        self.update()

    on = pyqtProperty(float, _go_, _so)

    def _gp(self):
        return self._phase

    def _sp(self, v):
        self._phase = v
        if self._on > 0.01:
            self.update()

    phase = pyqtProperty(float, _gp, _sp)

    def setOn(self, on: bool, animate=True):
        if animate:
            _go(self._oa, self._on, 1.0 if on else 0.0)
        else:
            self._on = 1.0 if on else 0.0
            self.update()

    def setColor(self, c: QColor):
        self._color = QColor(c)
        self.update()

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(self.rect()).adjusted(1, 3, -1, -3)
        n = 22
        gap = 2.0
        cw = (r.width() - gap * (n - 1)) / n
        for i in range(n):
            x = r.left() + i * (cw + gap)
            spec = QColor.fromHsvF((i / n * 0.9 - self._phase) % 1.0, 0.95, 1.0)
            col = theme.mix(self._color, spec, self._on)
            kr = QRectF(x, r.top(), cw, r.height())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.alpha(col, 0.18))
            p.drawRoundedRect(kr.adjusted(-1.5, -1.5, 1.5, 1.5), 4, 4)
            g = QLinearGradient(kr.topLeft(), kr.bottomLeft())
            g.setColorAt(0.0, theme.mix(col, QColor("#ffffff"), 0.25))
            g.setColorAt(1.0, theme.mix(col, QColor("#000000"), 0.25))
            p.setBrush(g)
            p.drawRoundedRect(kr, 3, 3)


class TipTile(QWidget):
    """Dashed hint tile that fills the last slot of the effect grid."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._text = text
        self._phase = 0.0
        self.setFixedSize(112, 80)
        self._clock = QPropertyAnimation(self, b"phase", self)
        self._clock.setStartValue(0.0)
        self._clock.setEndValue(1.0)
        self._clock.setDuration(2400)
        self._clock.setLoopCount(-1)
        self._clock.start()

    def _g(self):
        return self._phase

    def _s(self, v):
        self._phase = v
        now = time.monotonic()
        if now - getattr(self, "_lp", 0.0) > 0.033:
            self._lp = now
            self.update()

    phase = pyqtProperty(float, _g, _s)

    def paintEvent(self, e):
        p = _painter(self)
        r = QRectF(self.rect()).adjusted(4.5, 5.5, -4.5, -3.5)
        pen = QPen(theme.BORDER_HI, 1, Qt.PenStyle.DashLine)
        pen.setDashPattern([3, 3])
        p.setPen(pen)
        p.setBrush(theme.alpha(theme.CARD, 0.4))
        p.drawRoundedRect(r, 11, 11)
        c = QPointF(r.center().x(), r.top() + 23)
        # ripple rings emanating from a key
        for k in range(2):
            t = (self._phase + k * 0.5) % 1.0
            p.setPen(QPen(theme.alpha(theme.ACCENT, 0.55 * (1 - t)), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            rr = 5 + 13 * t
            p.drawRoundedRect(QRectF(c.x() - rr, c.y() - rr * 0.8, rr * 2, rr * 1.6), 4 + t * 4, 4 + t * 4)
        p.setPen(QPen(theme.alpha(theme.ACCENT, 0.9), 1.2))
        p.setBrush(QColor("#1d2330"))
        p.drawRoundedRect(QRectF(c.x() - 6, c.y() - 5, 12, 10), 2.5, 2.5)
        p.setPen(theme.TEXT_MUTED)
        p.setFont(theme.font(10, W.DemiBold))
        p.drawText(r.adjusted(6, 40, -6, -4), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   self._text)

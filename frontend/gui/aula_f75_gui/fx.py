"""
fx.py
=====
Stateless per-key colour renderers for every AULA F75 effect.

Both the big keyboard preview and the tiny animated previews on the effect
cards call :func:`render`, so the two always agree. Every renderer is a pure
function of (pixel position, time, params) — no hidden state — which keeps
the random-looking effects (raindrops, stars, ripples) deterministic and
lets any widget render any moment in time.

These are *visual approximations* of the firmware effects, tuned to read
well on screen; the keyboard's own animation timing is not exposed by the
protocol.
"""
from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass, field

TAU = math.tau


@dataclass(frozen=True)
class Pixel:
    """One light source. ``x`` is 0..1 across the board, ``y`` is 0..aspect
    (same scale as x), ``order`` is the serpentine index for snake-type
    effects and ``seed`` a stable 0..1 random number."""
    x: float
    y: float
    row: int
    order: int
    seed: float
    tag: str = ""


@dataclass
class Params:
    color: tuple[float, float, float] = (0.13, 0.89, 1.0)
    colorful: bool = False
    brightness: int = 9          # 0..9, as on the keyboard
    speed: float = 0.5           # 0..1, preview only
    aspect: float = 0.4
    extra: dict = field(default_factory=dict)


def _h(*vals: float) -> float:
    """Cheap deterministic hash -> 0..1."""
    s = 0.0
    for i, v in enumerate(vals):
        s += v * (12.9898 + 7.233 * i)
    return (math.sin(s) * 43758.5453) % 1.0


def hsv(h: float, s: float = 1.0, v: float = 1.0) -> tuple[float, float, float]:
    return colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))


def scale(c, k):
    return (c[0] * k, c[1] * k, c[2] * k)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def speed_mult(speed: float) -> float:
    """0..1 slider -> time multiplier (0.35x .. 2.2x)."""
    return 0.35 + 1.85 * max(0.0, min(1.0, speed))


def brightness_gain(level: int) -> float:
    level = max(0, min(9, int(level)))
    return 0.07 + 0.93 * (level / 9.0) ** 1.15


# --------------------------------------------------------------------------
# effect renderers: f(pixels, t, params) -> list[(r, g, b)] in 0..1
# --------------------------------------------------------------------------

def _off(px, t, p):
    return [(0.0, 0.0, 0.0)] * len(px)


def _fixed(px, t, p):
    if p.colorful:
        return [hsv(q.x * 0.86 + q.y * 0.35) for q in px]
    return [p.color] * len(px)


def _respire(px, t, p):
    phase = (t * 0.33) % 1.0
    k = (0.5 - 0.5 * math.cos(TAU * phase)) ** 1.6
    k = 0.04 + 0.96 * k
    if p.colorful:
        c = hsv(math.floor(t * 0.33) * 0.17)
    else:
        c = p.color
    return [scale(c, k)] * len(px)


def _rainbow(px, t, p):
    return [hsv(q.x * 0.9 - t * 0.22) for q in px]


def _flash_away(px, t, p):
    period = 1.7
    cyc = math.floor(t / period)
    local = (t % period) / period
    cx, cy = 0.5, p.aspect * 0.5
    front = local * 1.25
    col = hsv(cyc * 0.21 + 0.55)
    out = []
    for q in px:
        d = math.hypot(q.x - cx, (q.y - cy)) * 1.6
        dt = front - d
        k = math.exp(-dt * 4.5) if dt > 0 else 0.0
        out.append(scale(col, k))
    return out


def _raindrops(px, t, p):
    period = 1.6
    out = []
    for i, q in enumerate(px):
        tt = t + q.seed * period
        cyc = math.floor(tt / period)
        local = (tt % period) / period
        if _h(cyc, i, 1.7) < 0.28:
            k = math.exp(-local * 5.0)
            out.append(scale(hsv(_h(cyc, i, 3.1)), k))
        else:
            out.append((0.0, 0.0, 0.0))
    return out


def _rainbow_wheel(px, t, p):
    cx, cy = 0.5, p.aspect * 0.5
    return [hsv(math.atan2(q.y - cy, q.x - cx) / TAU + t * 0.25) for q in px]


def _ripples(px, t, p):
    out = [(0.0, 0.0, 0.0)] * len(px)
    period = 2.4
    for k in range(3):
        tt = t + k * period / 3.0
        cyc = math.floor(tt / period)
        local = (tt % period) / period
        sx, sy = 0.12 + 0.76 * _h(cyc, k, 0.3), p.aspect * (0.15 + 0.7 * _h(cyc, k, 0.9))
        radius = local * 0.75
        col = hsv(_h(cyc, k, 5.5))
        fade = (1.0 - local) ** 1.3
        res = []
        for i, q in enumerate(px):
            d = math.hypot(q.x - sx, q.y - sy)
            ring = math.exp(-((d - radius) / 0.045) ** 2) * fade
            res.append(add(out[i], scale(col, ring)))
        out = res
    return out


def _stars(px, t, p):
    base = scale(p.color, 0.06) if not p.colorful else None
    out = []
    for i, q in enumerate(px):
        s = math.sin(TAU * (t * (0.35 + 0.5 * q.seed) + q.seed * 7.0))
        k = max(0.0, s) ** 14
        star = hsv(_h(i, 2.2), 0.35, 1.0) if p.colorful else (1.0, 1.0, 1.0)
        b = base if base is not None else scale(hsv(q.seed), 0.05)
        out.append(add(b, scale(add(scale(star, 0.6), scale(p.color, 0.4)), k)))
    return out


def _snake(px, t, p):
    n = max(1, len(px))
    head = (t * n * 0.16) % n
    length = max(6.0, n * 0.11)
    out = []
    for q in px:
        dist = (head - q.order) % n
        if dist < length:
            k = (1.0 - dist / length) ** 1.6
            c = hsv(0.33 - dist / length * 0.12) if p.colorful else p.color
            if dist < 1.0:
                c = add(scale(c, 0.6), (0.4, 0.4, 0.4))
            out.append(scale(c, k))
        else:
            out.append((0.0, 0.0, 0.0))
    return out


def _neon(px, t, p):
    out = []
    for q in px:
        w = 0.5 + 0.5 * math.sin(TAU * (q.x * 1.4 - t * 0.45) + q.y * 4.0)
        h = 0.5 + 0.36 * w
        out.append(hsv(h, 0.95, 0.55 + 0.45 * w))
    return out


def _reaction(px, t, p):
    period = 2.2
    out = []
    for i, q in enumerate(px):
        tt = t + q.seed * period
        cyc = math.floor(tt / period)
        local = (tt % period) / period
        if _h(cyc, i, 9.1) < 0.06:
            k = math.exp(-local * 7.0)
            c = hsv(_h(cyc, i)) if p.colorful else p.color
            out.append(scale(c, k))
        else:
            out.append((0.0, 0.0, 0.0))
    return out


def _sine(px, t, p):
    out = []
    a = p.aspect
    for q in px:
        yc = a * 0.5 + a * 0.36 * math.sin(TAU * (q.x * 1.1 - t * 0.4))
        k = math.exp(-((q.y - yc) / (a * 0.2)) ** 2)
        out.append(scale(hsv(q.x * 0.5 + t * 0.08), 0.05 + 0.95 * k))
    return out


def _windmill(px, t, p):
    cx, cy = 0.5, p.aspect * 0.5
    out = []
    for q in px:
        a = math.atan2(q.y - cy, q.x - cx)
        k = max(0.0, math.cos(2 * (a - t * 1.6))) ** 3
        out.append(scale(hsv(a / TAU + t * 0.06), 0.06 + 0.94 * k))
    return out


def _waterfall(px, t, p):
    a = p.aspect
    return [hsv(q.y / a * 0.55 - t * 0.3 + q.x * 0.08) for q in px]


def _blossom(px, t, p):
    cx, cy = 0.5, p.aspect * 0.5
    out = []
    for q in px:
        d = math.hypot(q.x - cx, (q.y - cy) * 1.25)
        w = 0.5 + 0.5 * math.sin(TAU * (d * 2.3 - t * 0.55))
        out.append(scale(hsv(d * 1.1 - t * 0.18, 0.85, 1.0), 0.18 + 0.82 * w ** 1.4))
    return out


_SELF = {
    "wasd": (0.13, 0.89, 1.0),
    "arrows": (0.55, 0.36, 1.0),
    "frow": (1.0, 0.31, 0.55),
    "mod": (0.55, 0.36, 1.0),
}


def _self_define(px, t, p):
    out = []
    for q in px:
        if q.tag in _SELF:
            out.append(_SELF[q.tag])
        elif q.tag == "":
            # mini previews have no tags: draw a stable per-key palette
            out.append(hsv([0.52, 0.73, 0.93][int(q.seed * 3)], 0.9, 0.9))
        else:
            out.append((0.16, 0.18, 0.24))
    return out


RENDERERS = {
    0x00: _off,
    0x01: _fixed,
    0x02: _respire,
    0x03: _rainbow,
    0x04: _flash_away,
    0x05: _raindrops,
    0x06: _rainbow_wheel,
    0x07: _ripples,
    0x08: _stars,
    0x0a: _snake,
    0x0b: _neon,
    0x0c: _reaction,
    0x0d: _sine,
    0x0f: _windmill,
    0x10: _waterfall,
    0x11: _blossom,
    0x15: _self_define,
}

# Which effects move (speed slider applies) and which use the colour picker.
ANIMATED = {c for c in RENDERERS if c not in (0x00, 0x01, 0x15)}
USES_COLOR = {0x01, 0x02, 0x08, 0x0a, 0x0c}


def render(code: int, px: list[Pixel], t: float, p: Params, apply_brightness: bool = True):
    fn = RENDERERS.get(code, _fixed)
    cols = fn(px, t * speed_mult(p.speed), p)
    g = brightness_gain(p.brightness) if apply_brightness else 1.0
    return [(min(1.0, c[0] * g), min(1.0, c[1] * g), min(1.0, c[2] * g)) for c in cols]


def grid(cols: int, rows: int, aspect: float | None = None) -> list[Pixel]:
    """A simple matrix of pixels (used by the mini previews)."""
    aspect = aspect if aspect is not None else rows / cols
    out = []
    for r in range(rows):
        for c in range(cols):
            order = r * cols + (c if r % 2 == 0 else cols - 1 - c)
            x = (c + 0.5) / cols
            y = (r + 0.5) / rows * aspect
            out.append(Pixel(x, y, r, order, _h(r, c, 0.77)))
    return out

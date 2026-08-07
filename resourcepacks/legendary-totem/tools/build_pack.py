#!/usr/bin/env python3
"""Build the "2660 Legendary Totem" resource pack for Minecraft 1.21.11 (Java).

Everything in the pack is generated procedurally from the vanilla 16x16 totem
of undying silhouette, so the item stays instantly recognisable while gaining a
4x-resolution body and a fully animated, seamlessly looping magical aura.

Run:  python3 tools/build_pack.py
Out:  pack/   (browsable pack tree)   dist/*.zip   (installable pack)
"""

import argparse
import json
import math
import os
import random
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pnglib import read_rgba, write_rgba  # noqa: E402

TAU = math.pi * 2.0

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK_DIR = os.path.join(ROOT, "pack")
DIST_DIR = os.path.join(ROOT, "dist")

PACK_NAME = "2660-Legendary-Totem"
PACK_VERSION = "1.0.0"

# Minecraft 1.21.11 (Java) uses resource pack format 75. min/max_format keeps the
# same zip valid on newer releases that did not change item texture handling.
PACK_FORMAT = 75
PACK_FORMAT_MIN = 75
PACK_FORMAT_MAX = 88

SCALE = 4               # 16x16 vanilla art -> 64x64 sprite
S = 16 * SCALE          # 64
FRAMES = 48             # 48 frames @ frametime 1 == 2.4s seamless loop at 20fps
BLOOM_W = 0.17          # how much of the blurred highlight is added back

# --------------------------------------------------------------------------- #
# Base art: the vanilla totem_of_undying sprite, transcribed to role letters.
# --------------------------------------------------------------------------- #

VANILLA_ART = [
    "................",
    ".....AAAAAA.....",
    "....ABBBBBBA....",
    "....CBDDEEBC....",
    "....CFFEBFFC....",
    "....CDGFFDGC....",
    "....CGHDEGHC....",
    "....CIFEBFIC....",
    ".AAAACIBBICAAAA.",
    ".ABFCBFIIFICIFC.",
    "..CCAEDEBBFACC..",
    "....ABFFFFIC....",
    "....CAAAAAAC....",
    ".....CFIIIC.....",
    ".....CFIIFC.....",
    "......CCCC......",
]

ROLE_OF = {
    "A": "edge",
    "B": "gold_light",
    "C": "outline",
    "D": "white",
    "E": "cream",
    "F": "gold",
    "G": "em_light",
    "H": "em_dark",
    "I": "shade",
}

# Deepened, higher-contrast take on the vanilla palette. The near-black outline
# is what lets the aura read as light instead of haze.
PALETTE = {
    # Vanilla uses one mid-brown (#85400F) for both the silhouette border and
    # interior shadows. Splitting them buys a strong dark rim for the aura to
    # contrast against without punching holes through the middle of the totem.
    "outline":    (0x2B, 0x13, 0x05),
    "outline_in": (0x78, 0x3A, 0x0F),
    "edge":       (0x93, 0x4C, 0x14),
    "shade":      (0xC4, 0x7A, 0x2C),
    "gold":       (0xE6, 0xAC, 0x3E),
    "gold_light": (0xFF, 0xDC, 0x8A),
    "cream":      (0xFF, 0xF3, 0xCC),
    "white":      (0xFF, 0xFD, 0xF2),
    "em_light":   (0x4C, 0xF0, 0x92),
    "em_dark":    (0x00, 0xA8, 0x48),
}

# How strongly each material picks up the travelling energy. The near-black
# outline stays almost inert - that is what keeps the silhouette readable once
# the aura is burning around it.
EMISSIVITY = {
    "outline":    0.05,
    "outline_in": 0.26,
    "edge":       0.22,
    "shade":      0.40,
    "gold":       0.62,
    "gold_light": 0.80,
    "cream":      0.88,
    "white":      0.92,
    "em_light":   1.15,
    "em_dark":    0.95,
}

# Aura ramp: cool blue-grey at the fringe -> ice -> pure white core.
# The faint blue in the low end is deliberate. A pure grey-to-white ramp reads
# as smoke; a trace of cool tint in the dim parts is what makes white read as
# *light*. It is subtle enough that the aura still looks white, not blue.
AURA_STOPS = [
    (0.00, (0x14, 0x28, 0x4C)),
    (0.20, (0x36, 0x66, 0xB4)),
    (0.42, (0x74, 0xB4, 0xF2)),
    (0.62, (0xBC, 0xE0, 0xFF)),
    (0.80, (0xE8, 0xF5, 0xFF)),
    (0.92, (0xFF, 0xFF, 0xFF)),
    (1.00, (0xFF, 0xFF, 0xFF)),
]


def aura_color(s):
    s = 0.0 if s < 0.0 else (1.0 if s > 1.0 else s)
    for i in range(len(AURA_STOPS) - 1):
        p0, c0 = AURA_STOPS[i]
        p1, c1 = AURA_STOPS[i + 1]
        if s <= p1:
            k = 0.0 if p1 == p0 else (s - p0) / (p1 - p0)
            return (
                c0[0] + (c1[0] - c0[0]) * k,
                c0[1] + (c1[1] - c0[1]) * k,
                c0[2] + (c1[2] - c0[2]) * k,
            )
    return AURA_STOPS[-1][1]


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #

def role_at(cx, cy):
    if cx < 0 or cy < 0 or cx > 15 or cy > 15:
        return None
    ch = VANILLA_ART[cy][cx]
    return None if ch == "." else ROLE_OF[ch]


def build_base():
    """Upscale the 16x16 art to 64x64 with a pixel-art bevel.

    Returns (base_rgb, mask, emis, dark) as flat lists of length S*S, where
    `dark` marks the near-black outline pixels that must stay unlit.
    """
    base = [(0.0, 0.0, 0.0)] * (S * S)
    mask = [False] * (S * S)
    emis = [0.0] * (S * S)
    dark = [False] * (S * S)

    for cy in range(16):
        for cx in range(16):
            role = role_at(cx, cy)
            if role is None:
                continue
            if role == "outline" and not any(
                role_at(cx + dx, cy + dy) is None
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))
            ):
                role = "outline_in"
            r, g, b = PALETTE[role]
            is_outline = role == "outline"

            def open_side(nx, ny):
                nr = role_at(nx, ny)
                return nr is None or (nr == "outline" and not is_outline)

            up = open_side(cx, cy - 1)
            down = open_side(cx, cy + 1)
            left = open_side(cx - 1, cy)
            right = open_side(cx + 1, cy)

            for sy in range(SCALE):
                for sx in range(SCALE):
                    k = 1.0
                    if not is_outline:
                        # Sub-pixel bevel: catch light on the open top/left,
                        # fall into shadow on the open bottom/right.
                        if up and sy == 0:
                            k *= 1.13
                        elif up and sy == 1:
                            k *= 1.05
                        if down and sy == SCALE - 1:
                            k *= 0.70
                        elif down and sy == SCALE - 2:
                            k *= 0.86
                        if left and sx == 0:
                            k *= 1.07
                        if right and sx == SCALE - 1:
                            k *= 0.82
                    else:
                        # Deepen the outline where it faces open air.
                        if (up and sy == 0) or (down and sy == SCALE - 1):
                            k *= 0.80
                        if (left and sx == 0) or (right and sx == SCALE - 1):
                            k *= 0.85

                    x = cx * SCALE + sx
                    y = cy * SCALE + sy
                    i = y * S + x
                    base[i] = (min(255.0, r * k), min(255.0, g * k), min(255.0, b * k))
                    mask[i] = True
                    emis[i] = EMISSIVITY[role]
                    dark[i] = is_outline
    return base, mask, emis, dark


def build_base_from_png(path):
    """Use a custom totem sprite instead of the built-in vanilla art.

    Accepts any square PNG whose size divides 64 (16x16, 32x32, 64x64). Roles
    are inferred rather than hand-assigned: luminance drives how strongly a
    pixel picks up the aura, and the darkest pixels sitting on the silhouette
    border are treated as outline and kept unlit.

    Returns (base, mask, emis, dark, cell) where `cell` is how many canvas
    pixels one source pixel covers - the bevel works at that granularity so the
    art keeps its blocky pixel-art read.
    """
    sw, sh, px = read_rgba(path)
    if sw != sh:
        raise SystemExit("source must be square, got %dx%d" % (sw, sh))
    if S % sw:
        raise SystemExit(
            "source size %d does not divide the %d canvas; use 16, 32 or 64"
            % (sw, S)
        )
    cell = S // sw

    def src(cx, cy):
        """(r, g, b, a) at source coords, or None outside / fully transparent."""
        if cx < 0 or cy < 0 or cx >= sw or cy >= sw:
            return None
        o = (cy * sw + cx) * 4
        if px[o + 3] < 8:
            return None
        return px[o], px[o + 1], px[o + 2], px[o + 3]

    def lum(c):
        return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255.0

    base = [(0.0, 0.0, 0.0)] * (S * S)
    mask = [False] * (S * S)
    emis = [0.0] * (S * S)
    dark = [False] * (S * S)

    for cy in range(sw):
        for cx in range(sw):
            c = src(cx, cy)
            if c is None:
                continue
            r, g, b, _a = c
            light = lum(c)
            sides = ((0, -1), (0, 1), (-1, 0), (1, 0))
            on_border = any(src(cx + dx, cy + dy) is None for dx, dy in sides)
            # Dark pixels on the silhouette edge are the outline: they hold the
            # shape, so they stay unlit no matter how bright the aura gets.
            is_outline = on_border and light < 0.34
            # Pale art carries no dark rim of its own, so a white totem would
            # dissolve straight into a white aura. Darken its outward-facing
            # sub-pixels into a keyline that holds the shape - a quarter of a
            # source pixel, and the difference between a readable sprite and a
            # glowing blob.
            keyline = on_border and not is_outline and light > 0.34
            # Bright materials drink the light, dark ones barely do.
            e = 0.05 + 0.95 * (light ** 1.3)

            def open_side(nx, ny):
                n = src(nx, ny)
                return n is None or (lum(n) < 0.34 and not is_outline)

            def outside(nx, ny):
                return src(nx, ny) is None

            up = open_side(cx, cy - 1)
            down = open_side(cx, cy + 1)
            left = open_side(cx - 1, cy)
            right = open_side(cx + 1, cy)
            k_up = outside(cx, cy - 1)
            k_down = outside(cx, cy + 1)
            k_left = outside(cx - 1, cy)
            k_right = outside(cx + 1, cy)

            for sy in range(cell):
                for sx in range(cell):
                    k = 1.0
                    if not is_outline and cell > 1:
                        if up and sy == 0:
                            k *= 1.13
                        elif up and sy == 1 and cell > 2:
                            k *= 1.05
                        if down and sy == cell - 1:
                            k *= 0.70
                        elif down and sy == cell - 2 and cell > 2:
                            k *= 0.86
                        if left and sx == 0:
                            k *= 1.07
                        if right and sx == cell - 1:
                            k *= 0.82
                    elif is_outline and cell > 1:
                        if (up and sy == 0) or (down and sy == cell - 1):
                            k *= 0.80
                        if (left and sx == 0) or (right and sx == cell - 1):
                            k *= 0.85

                    on_key = keyline and cell > 1 and (
                        (k_up and sy == 0) or (k_down and sy == cell - 1)
                        or (k_left and sx == 0) or (k_right and sx == cell - 1)
                    )
                    if on_key:
                        k *= 0.34

                    i = (cy * cell + sy) * S + (cx * cell + sx)
                    base[i] = (min(255.0, r * k), min(255.0, g * k), min(255.0, b * k))
                    mask[i] = True
                    emis[i] = 0.05 if on_key else e
                    dark[i] = is_outline or on_key
    return base, mask, emis, dark, cell


def dist_to(seed, w, h):
    """Chamfer distance from every pixel to the nearest True pixel in `seed`."""
    INF = 1e9
    d = [0.0 if seed[i] else INF for i in range(w * h)]
    A, B = 1.0, 1.4142135623730951
    for y in range(h):
        row = y * w
        prow = row - w
        for x in range(w):
            i = row + x
            v = d[i]
            if y > 0:
                t = d[prow + x] + A
                if t < v:
                    v = t
                if x > 0:
                    t = d[prow + x - 1] + B
                    if t < v:
                        v = t
                if x < w - 1:
                    t = d[prow + x + 1] + B
                    if t < v:
                        v = t
            if x > 0:
                t = d[i - 1] + A
                if t < v:
                    v = t
            d[i] = v
    for y in range(h - 1, -1, -1):
        row = y * w
        nrow = row + w
        for x in range(w - 1, -1, -1):
            i = row + x
            v = d[i]
            if y < h - 1:
                t = d[nrow + x] + A
                if t < v:
                    v = t
                if x > 0:
                    t = d[nrow + x - 1] + B
                    if t < v:
                        v = t
                if x < w - 1:
                    t = d[nrow + x + 1] + B
                    if t < v:
                        v = t
            if x < w - 1:
                t = d[i + 1] + A
                if t < v:
                    v = t
            d[i] = v
    return d


def gaussian_kernel(radius, sigma):
    k = [math.exp(-(i * i) / (2.0 * sigma * sigma)) for i in range(-radius, radius + 1)]
    s = sum(k)
    return [v / s for v in k]


def blur_channels(chans, w, h, kernel):
    """Separable blur over a list of flat float planes."""
    rad = len(kernel) // 2
    out = []
    for src in chans:
        tmp = [0.0] * (w * h)
        for y in range(h):
            row = y * w
            for x in range(w):
                acc = 0.0
                for j, kv in enumerate(kernel):
                    xx = x + j - rad
                    if xx < 0:
                        xx = 0
                    elif xx >= w:
                        xx = w - 1
                    acc += src[row + xx] * kv
                tmp[row + x] = acc
        dst = [0.0] * (w * h)
        for y in range(h):
            row = y * w
            for x in range(w):
                acc = 0.0
                for j, kv in enumerate(kernel):
                    yy = y + j - rad
                    if yy < 0:
                        yy = 0
                    elif yy >= h:
                        yy = h - 1
                    acc += tmp[yy * w + x] * kv
                dst[row + x] = acc
        out.append(dst)
    return out


# --------------------------------------------------------------------------- #
# Animation content: ribbons, sparks, motes, leaves, gem highlights
# --------------------------------------------------------------------------- #

# Flowing energy lines wrapping around the totem.
# (amplitude, vertical frequency, integer speed, phase, radius, hue, gain)
RIBBONS = [
    (23.0, 1.05, 1, 0.00, 2.3, 0.52, 1.00),
    (19.5, 1.35, 1, 0.42, 1.9, 0.80, 0.85),
    (26.0, 0.80, -1, 0.66, 2.1, 0.36, 0.75),
    (15.0, 1.75, 2, 0.19, 1.6, 0.93, 0.60),
]

# Glowing highlights pinned to the parts that matter (eyes, crown, gem, hands,
# base tip). x, y in 64-space, radius, phase, tint, gain.
GEMS = [
    (24.0, 24.0, 2.3, 0.00, 0.46, 0.62),   # left eye
    (40.0, 24.0, 2.3, 0.00, 0.46, 0.62),   # right eye
    (32.0, 9.0, 2.2, 0.30, 0.86, 0.42),    # crown
    (32.0, 43.0, 3.0, 0.55, 0.70, 0.55),   # chest core
    (10.0, 38.0, 2.1, 0.18, 0.60, 0.45),   # left hand
    (54.0, 38.0, 2.1, 0.68, 0.60, 0.45),   # right hand
    (32.0, 61.0, 2.0, 0.85, 0.78, 0.40),   # base tip
]


def side_biased_x(rnd):
    """Prefer the empty columns either side of the totem so the art stays clean."""
    r = rnd.random()
    if r < 0.44:
        return rnd.uniform(1.0, 17.0)
    if r < 0.88:
        return rnd.uniform(47.0, 63.0)
    return rnd.uniform(17.0, 47.0)


def make_particles():
    """Everything here must return to its starting state after exactly one loop.

    That means drift travels a whole number of sprite heights per cycle, sway
    and fade use integer frequencies, and spark periods divide FRAMES - anything
    else leaves a visible jump when the animation wraps around.
    """
    rnd = random.Random(26602026)
    assert all(FRAMES % p == 0 for p in (8, 12, 16, 24)), "spark periods must divide FRAMES"

    motes = []      # subtle floating dust
    for _ in range(46):
        motes.append({
            "x": side_biased_x(rnd),
            "y": rnd.uniform(0.0, S),
            "sp": float(rnd.choice((1, 1, 1, 2))),
            "sway": rnd.uniform(1.2, 4.0),
            "rate": float(rnd.choice((1, 1, 2))),
            "ph": rnd.random(),
            "rad": rnd.uniform(1.05, 1.7),
            "hue": rnd.uniform(0.30, 0.72),
            "gain": rnd.uniform(0.28, 0.62),
        })

    frags = []      # brighter floating energy fragments with light trails
    for _ in range(18):
        frags.append({
            "x": side_biased_x(rnd),
            "y": rnd.uniform(0.0, S),
            "sp": float(rnd.choice((2, 2, 3))),
            "sway": rnd.uniform(2.5, 6.5),
            "rate": float(rnd.choice((1, 2))),
            "ph": rnd.random(),
            "rad": rnd.uniform(1.5, 2.4),
            "hue": rnd.uniform(0.55, 0.95),
            "gain": rnd.uniform(0.60, 1.05),
            "trail": rnd.randint(3, 6),
        })

    leaves = []     # tiny drifting leaves
    for _ in range(9):
        leaves.append({
            "x": side_biased_x(rnd),
            "y": rnd.uniform(0.0, S),
            "sp": 1.0,
            "sway": rnd.uniform(2.0, 5.0),
            "rate": 1.0,
            "ph": rnd.random(),
            "flip": rnd.random() < 0.5,
            "gain": rnd.uniform(0.55, 0.90),
        })

    sparks = []     # short-lived energy sparks
    for _ in range(30):
        period = rnd.choice((12, 16, 24))
        sparks.append({
            "x": side_biased_x(rnd),
            "y": rnd.uniform(2.0, S - 2.0),
            "period": period,
            "offset": rnd.randrange(period),
            "life": rnd.randint(3, 5),
            "ang": rnd.uniform(0.0, math.pi),
            "len": rnd.uniform(2.2, 4.6),
            "hue": rnd.uniform(0.74, 1.0),
            "gain": rnd.uniform(0.75, 1.25),
        })

    # A few sparks that snap along the silhouette edge itself.
    edge_sparks = []
    for _ in range(14):
        period = rnd.choice((8, 12, 16))
        edge_sparks.append({
            "t": rnd.random(),
            "period": period,
            "offset": rnd.randrange(period),
            "life": rnd.randint(2, 4),
            "len": rnd.uniform(1.8, 3.4),
            "hue": rnd.uniform(0.80, 1.0),
            "gain": rnd.uniform(0.70, 1.10),
        })

    return motes, frags, leaves, sparks, edge_sparks


LEAF_SHAPE = [
    (0, -2, 0.55), (1, -2, 0.35),
    (-1, -1, 0.70), (0, -1, 1.00), (1, -1, 0.85),
    (-1, 0, 0.85), (0, 0, 1.00), (1, 0, 0.70),
    (-1, 1, 0.45), (0, 1, 0.75),
    (0, 2, 0.40),
]


# --------------------------------------------------------------------------- #
# Frame renderer
# --------------------------------------------------------------------------- #

class Frame(object):
    """Accumulates premultiplied light and its matching coverage."""

    __slots__ = ("r", "g", "b", "a")

    def __init__(self):
        n = S * S
        self.r = [0.0] * n
        self.g = [0.0] * n
        self.b = [0.0] * n
        self.a = [0.0] * n

    def glow(self, i, col, inten):
        """Add premultiplied light plus its matching coverage.

        Colour and alpha accumulate together, so un-premultiplying at the end
        recovers the true hue at low intensity and saturates to white-hot only
        where several sources genuinely overlap.
        """
        if inten <= 0.0:
            return
        cr, cg, cb = col
        self.r[i] += cr * inten
        self.g[i] += cg * inten
        self.b[i] += cb * inten
        self.a[i] += inten

    def emit(self, i, col, inten):
        """Light added onto an already-opaque body pixel."""
        if inten <= 0.0:
            return
        cr, cg, cb = col
        self.r[i] += cr * inten
        self.g[i] += cg * inten
        self.b[i] += cb * inten

    def splat(self, fx, fy, rad, col, inten):
        if inten <= 0.0 or rad <= 0.0:
            return
        x0 = int(math.floor(fx - rad))
        x1 = int(math.ceil(fx + rad))
        y0 = int(math.floor(fy - rad))
        y1 = int(math.ceil(fy + rad))
        if x1 < 0 or y1 < 0 or x0 >= S or y0 >= S:
            return
        x0 = max(0, x0); y0 = max(0, y0)
        x1 = min(S - 1, x1); y1 = min(S - 1, y1)
        inv = 1.0 / (rad * rad)
        for y in range(y0, y1 + 1):
            dy = y + 0.5 - fy
            row = y * S
            for x in range(x0, x1 + 1):
                dx = x + 0.5 - fx
                d2 = (dx * dx + dy * dy) * inv
                if d2 > 2.6:
                    continue
                f = math.exp(-d2 * 2.0)
                v = inten * f
                if v > 0.002:
                    self.glow(row + x, col, v)


def flow_field(u, v, t):
    a = math.sin(TAU * (v * 2.15 + u * 0.85 - t))
    b = math.sin(TAU * (v * 1.30 - u * 1.70 - 2.0 * t + 0.37))
    c = math.sin(TAU * (v * 3.40 + u * 2.20 + 3.0 * t + 0.11))
    return 0.50 * a + 0.33 * b + 0.17 * c


def sweep_band(u, v, t, freq, speed, phase, width):
    ph = (v * freq + u * 0.25 + phase - speed * t) % 1.0
    d = ph if ph < 0.5 else 1.0 - ph
    return math.exp(-(d * d) / (2.0 * width * width))


def render_frame(f, base, mask, emis, dark, dist_out, dist_in, edge_pts, parts, kernel):
    t = f / float(FRAMES)
    motes, frags, leaves, sparks, edge_sparks = parts
    fr = Frame()

    pulse = 0.80 + 0.20 * math.sin(TAU * t)
    pulse2 = 0.72 + 0.28 * math.sin(TAU * (2.0 * t + 0.25))

    # ---- solid body + surface energy ------------------------------------- #
    for y in range(S):
        v = y / float(S)
        row = y * S
        for x in range(S):
            i = row + x
            u = x / float(S)
            if mask[i]:
                br, bg, bb = base[i]
                e = emis[i]
                fl = flow_field(u, v, t)
                # Travelling light and shade across the surface. Kept modest so
                # the totem still reads as a carved object, not a lamp.
                k = 1.0 + 0.22 * fl * e
                fr.r[i] = br * k
                fr.g[i] = bg * k
                fr.b[i] = bb * k
                fr.a[i] = 1.0
                if dark[i]:
                    continue

                # A narrow crest of energy sweeping across the surface.
                sw = sweep_band(u, v, t, 0.85, 1.0, 0.0, 0.024)
                sw += 0.50 * sweep_band(u, v, t, -0.55, 1.0, 0.5, 0.030)
                if sw > 0.004:
                    fr.emit(i, aura_color(0.50 + 0.30 * e), sw * e * 0.15)

                # Inner rim light, sitting just inside the outline so it lines
                # the shape without eating it.
                din = dist_in[i]
                rim = math.exp(-((din - 2.6) ** 2) / (2.0 * 1.30 * 1.30))
                if rim > 0.02:
                    ri = rim * (0.30 + 0.70 * (0.5 + 0.5 * fl)) * pulse * e * 0.30
                    fr.emit(i, aura_color(0.70 + 0.22 * (0.5 + 0.5 * fl)), ri)
            else:
                d = dist_out[i]
                if d > 16.0:
                    continue
                fl = flow_field(u, v, t)
                wisp = 0.38 + 0.62 * (0.5 + 0.5 * flow_field(u * 1.6, v * 1.6, t))
                # Tight edge halo + wide mysterious aura.
                tight = math.exp(-((d - 0.8) ** 2) / (2.0 * 1.35 * 1.35))
                wide = math.exp(-d / 3.6)
                inten = (tight * 1.05 + wide * 0.17) * wisp * pulse
                inten *= 0.50 + 0.50 * (0.5 + 0.5 * fl)
                if inten > 0.004:
                    s = 0.74 - min(0.46, d * 0.045)
                    fr.glow(i, aura_color(s), inten)

    # ---- flowing energy ribbons wrapping the totem ------------------------ #
    for amp, yfreq, speed, phase, rad, hue, gain in RIBBONS:
        col_front = aura_color(min(1.0, hue + 0.12))
        col_back = aura_color(max(0.0, hue - 0.10))
        steps = S * 3
        for si in range(steps):
            yy = (si / float(steps)) * (S + 6.0) - 3.0
            v = yy / float(S)
            theta = TAU * (v * yfreq + speed * t + phase)
            xx = 32.0 + amp * math.sin(theta)
            depth = math.cos(theta)
            # Taper the ribbon at the top and bottom of the sprite.
            taper = 1.0
            if yy < 5.0:
                taper *= max(0.0, (yy + 3.0) / 8.0)
            if yy > S - 5.0:
                taper *= max(0.0, (S + 3.0 - yy) / 8.0)
            if taper <= 0.0:
                continue
            ix = int(xx)
            iy = int(yy)
            behind = (
                depth < -0.1
                and 0 <= ix < S
                and 0 <= iy < S
                and mask[iy * S + ix]
            )
            front = 0.5 + 0.5 * depth
            inten = gain * taper * (0.25 + 0.75 * front) * pulse2 * 0.80
            col = col_back if behind else col_front
            if behind:
                inten *= 0.28
            fr.splat(xx, yy, rad, col, inten / 3.0)

    # ---- floating motes, fragments, leaves -------------------------------- #
    for p in motes:
        yy = (p["y"] - p["sp"] * t * S) % S
        xx = p["x"] + p["sway"] * math.sin(TAU * (p["rate"] * t + p["ph"]))
        fade = 0.55 + 0.45 * math.sin(TAU * (p["rate"] * t + p["ph"] * 2.0))
        fr.splat(xx, yy, p["rad"], aura_color(p["hue"]), p["gain"] * fade * 0.42)

    for p in frags:
        span = p["trail"]
        for k in range(span, -1, -1):
            tt = t - k * (0.7 / FRAMES)
            yy = (p["y"] - p["sp"] * tt * S) % S
            xx = p["x"] + p["sway"] * math.sin(TAU * (p["rate"] * tt + p["ph"]))
            fade = 0.5 + 0.5 * math.sin(TAU * (p["rate"] * tt + p["ph"] * 3.0))
            decay = 1.0 if k == 0 else (1.0 - k / float(span + 1)) ** 2 * 0.55
            rad = p["rad"] * (1.0 if k == 0 else 0.55 + 0.35 * decay)
            hue = p["hue"] if k == 0 else max(0.0, p["hue"] - 0.22)
            fr.splat(xx, yy, rad, aura_color(hue),
                     p["gain"] * fade * decay * 0.55)

    for p in leaves:
        yy = (p["y"] - p["sp"] * t * S) % S
        xx = p["x"] + p["sway"] * math.sin(TAU * (p["rate"] * t + p["ph"]))
        wobble = math.sin(TAU * (t * 2.0 + p["ph"]))
        alpha = p["gain"] * (0.62 + 0.38 * (0.5 + 0.5 * wobble))
        for lx, ly, lw in LEAF_SHAPE:
            sx = xx + (-lx if p["flip"] else lx)
            sy = yy + ly
            # Desaturated to match the white aura - still reads as a leaf by
            # its shape, without dragging green back into the palette.
            leaf_col = (0xC6 + 30 * lw, 0xDA + 22 * lw, 0xE4 + 18 * lw)
            fr.splat(sx, sy, 1.05, leaf_col, alpha * lw * 0.40)
        fr.splat(xx, yy, 2.1, aura_color(0.42), alpha * 0.16)

    # ---- sparks ----------------------------------------------------------- #
    for p in sparks:
        phase = (f + p["offset"]) % p["period"]
        if phase >= p["life"]:
            continue
        k = 1.0 - phase / float(p["life"])
        k = k * k
        col = aura_color(p["hue"])
        ln = p["len"] * (0.5 + 0.5 * k)
        dx = math.cos(p["ang"]) * ln * 0.5
        dy = math.sin(p["ang"]) * ln * 0.5
        n = 4
        for j in range(n + 1):
            m = j / float(n) - 0.5
            fr.splat(p["x"] + dx * m * 2.0, p["y"] + dy * m * 2.0,
                     1.25, col, p["gain"] * k * 0.40)
        fr.splat(p["x"], p["y"], 2.0, col, p["gain"] * k * 0.26)

    # ---- edge sparks that crackle along the silhouette --------------------- #
    if edge_pts:
        for p in edge_sparks:
            phase = (f + p["offset"]) % p["period"]
            if phase >= p["life"]:
                continue
            k = 1.0 - phase / float(p["life"])
            k = k * k
            idx = int((p["t"] + t) * len(edge_pts)) % len(edge_pts)
            ex, ey = edge_pts[idx]
            col = aura_color(p["hue"])
            fr.splat(ex + 0.5, ey + 0.5, 1.5 + p["len"] * 0.35, col,
                     p["gain"] * k * 0.48)
            fr.splat(ex + 0.5, ey + 0.5, 0.9, (255, 255, 255),
                     p["gain"] * k * 0.42)

    # ---- pinned gem highlights -------------------------------------------- #
    for gx, gy, grad, gph, ghue, ggain in GEMS:
        beat = 0.5 + 0.5 * math.sin(TAU * (2.0 * t + gph))
        inten = ggain * (0.35 + 0.65 * beat)
        col = aura_color(ghue)
        fr.splat(gx, gy, grad, col, inten * 0.42)
        fr.splat(gx, gy, grad * 0.42, (255, 255, 255), inten * 0.50)
        if beat > 0.66:
            star = (beat - 0.66) / 0.34
            arm = grad * (1.5 + 1.4 * star)
            n = 7
            for j in range(1, n + 1):
                d = arm * j / float(n)
                w = (1.0 - j / float(n + 1)) ** 2
                for ax, ay in ((d, 0.0), (-d, 0.0), (0.0, d), (0.0, -d)):
                    fr.splat(gx + ax, gy + ay, 1.0, col,
                             inten * star * w * 0.38)

    # ---- bloom ------------------------------------------------------------ #
    n = S * S
    br_r = [0.0] * n
    br_g = [0.0] * n
    br_b = [0.0] * n
    for i in range(n):
        lum = 0.299 * fr.r[i] + 0.587 * fr.g[i] + 0.114 * fr.b[i]
        if lum > 224.0:
            w = min(1.0, (lum - 224.0) / 80.0)
            br_r[i] = fr.r[i] * w
            br_g[i] = fr.g[i] * w
            br_b[i] = fr.b[i] * w
    bb_r, bb_g, bb_b = blur_channels([br_r, br_g, br_b], S, S, kernel)

    out = bytearray(n * 4)
    for i in range(n):
        r = fr.r[i] + bb_r[i] * BLOOM_W
        g = fr.g[i] + bb_g[i] * BLOOM_W
        b = fr.b[i] + bb_b[i] * BLOOM_W

        bloom_a = (0.299 * bb_r[i] + 0.587 * bb_g[i] + 0.114 * bb_b[i]) / 200.0
        a = fr.a[i] + bloom_a * BLOOM_W
        if a <= 0.006:
            continue

        # Un-premultiply against the *clamped* coverage: faint glow keeps its
        # true hue at low alpha, while genuinely overlapping light saturates
        # towards a white-hot core instead of averaging itself back down.
        o = i * 4
        div = a if a < 1.0 else 1.0
        if div < 0.02:
            div = 0.02
        out[o] = int(min(255.0, r / div))
        out[o + 1] = int(min(255.0, g / div))
        out[o + 2] = int(min(255.0, b / div))
        out[o + 3] = int(min(1.0, a) * 255.0 + 0.5)

    return bytes(out)


# --------------------------------------------------------------------------- #
# Particle sprites for the totem pop effect
# --------------------------------------------------------------------------- #

def build_particle_sprites():
    """8 sprites: bright four-point star fading to a faint mote."""
    sprites = []
    P = 16
    for k in range(8):
        life = k / 7.0
        arm = 6.4 * (1.0 - life) + 1.4      # star arms retract as it dies
        gain = 1.0 - 0.72 * life
        # Stay in the bright half of the ramp: the fade belongs in alpha, not
        # in the colour, or the last frames read as dirty smudges.
        hue = 0.97 - 0.38 * life
        col = aura_color(hue)
        buf = bytearray(P * P * 4)
        for y in range(P):
            for x in range(P):
                dx = x + 0.5 - P / 2.0
                dy = y + 0.5 - P / 2.0
                d = math.hypot(dx, dy)
                core = math.exp(-(d * d) / (2.0 * (0.45 + arm * 0.16) ** 2))
                # Thin horizontal and vertical bars make the four-point star.
                bar_h = (math.exp(-(dy * dy) / (2.0 * 0.70 ** 2))
                         * math.exp(-(dx * dx) / (2.0 * (arm * 0.55) ** 2)))
                bar_v = (math.exp(-(dx * dx) / (2.0 * 0.70 ** 2))
                         * math.exp(-(dy * dy) / (2.0 * (arm * 0.55) ** 2)))
                star = bar_h if bar_h > bar_v else bar_v
                v = min(1.0, (core + star * 0.85) * gain) ** 1.25
                if v <= 0.012:
                    continue
                w = min(1.0, core * 1.35)   # blow the very centre out to white
                o = (y * P + x) * 4
                buf[o] = int(min(255.0, col[0] * (1.0 - w) + 255.0 * w))
                buf[o + 1] = int(min(255.0, col[1] * (1.0 - w) + 255.0 * w))
                buf[o + 2] = int(min(255.0, col[2] * (1.0 - w) + 255.0 * w))
                buf[o + 3] = int(min(255.0, v * 255.0))
        sprites.append((P, bytes(buf)))
    return sprites


def build_pack_icon(frame_rgba):
    """128x128 pack.png: the hero frame at 2x with a darkened backdrop."""
    W = 128
    buf = bytearray(W * W * 4)
    for y in range(W):
        for x in range(W):
            # Radial vignette backdrop so the icon reads on any launcher theme.
            dx = (x - W / 2.0) / (W / 2.0)
            dy = (y - W / 2.0) / (W / 2.0)
            d = min(1.0, math.hypot(dx, dy))
            bgv = (1.0 - d * d) * 0.55
            br = int(8 + 26 * bgv)
            bg = int(12 + 40 * bgv)
            bb = int(14 + 34 * bgv)

            sx = x // 2
            sy = y // 2
            o = (sy * S + sx) * 4
            sr, sg, sb, sa = frame_rgba[o], frame_rgba[o + 1], frame_rgba[o + 2], frame_rgba[o + 3]
            a = sa / 255.0
            oo = (y * W + x) * 4
            buf[oo] = int(sr * a + br * (1.0 - a))
            buf[oo + 1] = int(sg * a + bg * (1.0 - a))
            buf[oo + 2] = int(sb * a + bb * (1.0 - a))
            buf[oo + 3] = 255
    return bytes(buf)


# --------------------------------------------------------------------------- #
# Pack assembly
# --------------------------------------------------------------------------- #

def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main(source=None):
    print("2660 Legendary Totem - building for MC 1.21.11 (pack_format %d)" % PACK_FORMAT)

    if source:
        base, mask, emis, dark, cell = build_base_from_png(source)
        print("  art       : %s (1 source pixel = %dx%d canvas pixels)"
              % (os.path.relpath(source, ROOT), cell, cell))
    else:
        base, mask, emis, dark = build_base()
        print("  art       : built-in vanilla-derived totem")
    dist_out = dist_to(mask, S, S)
    inv_mask = [not m for m in mask]
    dist_in = dist_to(inv_mask, S, S)

    # Ordered-ish walk of the silhouette boundary so edge sparks travel along it.
    edge_raw = []
    for y in range(S):
        for x in range(S):
            i = y * S + x
            if mask[i] and dist_in[i] < 1.6:
                edge_raw.append((x, y))
    cx, cy = 32.0, 34.0
    edge_pts = sorted(edge_raw, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))

    parts = make_particles()
    kernel = gaussian_kernel(4, 1.7)

    strip = bytearray()
    hero = None
    for f in range(FRAMES):
        rgba = render_frame(
            f, base, mask, emis, dark, dist_out, dist_in, edge_pts, parts, kernel
        )
        strip += rgba
        if f == 6:
            hero = rgba
        sys.stdout.write("\r  frame %2d/%d" % (f + 1, FRAMES))
        sys.stdout.flush()
    print("\r  rendered %d frames            " % FRAMES)

    if os.path.isdir(PACK_DIR):
        shutil.rmtree(PACK_DIR)
    mc = os.path.join(PACK_DIR, "assets", "minecraft")
    item_dir = os.path.join(mc, "textures", "item")
    part_dir = os.path.join(mc, "textures", "particle")
    os.makedirs(item_dir, exist_ok=True)
    os.makedirs(part_dir, exist_ok=True)

    write_rgba(os.path.join(item_dir, "totem_of_undying.png"), S, S * FRAMES, bytes(strip))

    anim = {"animation": {"frametime": 1, "interpolate": False}}
    write_json(os.path.join(item_dir, "totem_of_undying.png.mcmeta"), anim)

    for idx, (p, buf) in enumerate(build_particle_sprites()):
        write_rgba(os.path.join(part_dir, "totem_aura_%d.png" % idx), p, p, buf)

    write_json(
        os.path.join(mc, "particles", "totem_of_undying.json"),
        {"textures": ["minecraft:totem_aura_%d" % i for i in range(8)]},
    )

    write_json(
        os.path.join(PACK_DIR, "pack.mcmeta"),
        {
            "pack": {
                "pack_format": PACK_FORMAT,
                "min_format": PACK_FORMAT_MIN,
                "max_format": PACK_FORMAT_MAX,
                "supported_formats": {
                    "min_inclusive": PACK_FORMAT_MIN,
                    "max_inclusive": PACK_FORMAT_MAX,
                },
                "description": [
                    {"text": "2660", "color": "gold", "bold": True},
                    {"text": " Legendary Totem\n", "color": "yellow"},
                    {"text": "Animated aura ", "color": "green"},
                    {"text": "• 1.21.11", "color": "gray"},
                ],
            }
        },
    )

    write_rgba(os.path.join(PACK_DIR, "pack.png"), 128, 128, build_pack_icon(hero))

    write_text(
        os.path.join(PACK_DIR, "README.txt"),
        README_TXT.format(
            version=PACK_VERSION,
            fmt=PACK_FORMAT,
            frames=FRAMES,
            res="%dx%d" % (S, S),
        ),
    )

    os.makedirs(DIST_DIR, exist_ok=True)
    zip_path = os.path.join(DIST_DIR, "%s-v%s-MC1.21.11.zip" % (PACK_NAME, PACK_VERSION))
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dirpath, _dirs, files in os.walk(PACK_DIR):
            for name in sorted(files):
                full = os.path.join(dirpath, name)
                z.write(full, os.path.relpath(full, PACK_DIR))

    print("  pack tree : %s" % os.path.relpath(PACK_DIR, ROOT))
    print("  zip       : %s (%.1f KB)"
          % (os.path.relpath(zip_path, ROOT), os.path.getsize(zip_path) / 1024.0))
    return zip_path


README_TXT = """2660 LEGENDARY TOTEM  v{version}
=====================================

An animated, aura-wrapped Totem of Undying for Minecraft: Java Edition 1.21.11.

  * {res} per frame ({frames} frames, seamless 2.4 second loop)
  * Energy that visibly flows across the totem's surface
  * Glowing edges, sparks, drifting leaves and floating energy fragments
  * Soft bloom and a mysterious teal-to-gold aura
  * Custom sparkle particles for the moment the totem saves you

INSTALL
-------
  1. Minecraft -> Options -> Resource Packs -> Open Pack Folder
  2. Drop this .zip in (do not unzip it)
  3. Move it to the right-hand column, press Done

COMPATIBILITY
-------------
  Built for pack_format {fmt} (1.21.11). min_format/max_format let the same zip
  load on later releases too.

  100% vanilla: no mods, no OptiFine, no shaders required. The glow is baked
  into the animation frames, so it looks identical for everyone.

WHAT IT TOUCHES
---------------
  assets/minecraft/textures/item/totem_of_undying.png (+ .mcmeta)
  assets/minecraft/textures/particle/totem_aura_0-7.png
  assets/minecraft/particles/totem_of_undying.json

  Nothing else in the game is changed.
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--source", metavar="PNG",
        help="custom totem sprite to use instead of the built-in art; "
             "square PNG sized 16, 32 or 64",
    )
    main(ap.parse_args().source)

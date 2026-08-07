#!/usr/bin/env python3
"""Render review sheets from the built texture strip.

Not part of the pack - this just lets a human (or an agent) eyeball the frames
composited over the kind of backgrounds Minecraft actually draws them on.
"""

import os
import sys
import zlib
import struct

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pnglib import write_rgba  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRIP = os.path.join(ROOT, "pack", "assets", "minecraft", "textures", "item",
                     "totem_of_undying.png")


def read_rgba(path):
    d = open(path, "rb").read()
    assert d[:8] == b"\x89PNG\r\n\x1a\n"
    i = 8
    idat = b""
    w = h = ct = None
    while i < len(d):
        ln = struct.unpack(">I", d[i:i + 4])[0]
        typ = d[i + 4:i + 8]
        data = d[i + 8:i + 8 + ln]
        i += 12 + ln
        if typ == b"IHDR":
            w, h, _bd, ct = struct.unpack(">IIBB", data[:10])
        elif typ == b"IDAT":
            idat += data
        elif typ == b"IEND":
            break
    assert ct == 6, "expected RGBA"
    raw = zlib.decompress(idat)
    bpp = 4
    stride = w * bpp
    out = bytearray()
    prev = bytearray(stride)
    pos = 0
    for _y in range(h):
        f = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if f:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                if f == 1:
                    line[x] = (line[x] + a) & 255
                elif f == 2:
                    line[x] = (line[x] + b) & 255
                elif f == 3:
                    line[x] = (line[x] + (a + b) // 2) & 255
                elif f == 4:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    line[x] = (line[x] + pr) & 255
        out += line
        prev = line
    return w, h, out


BACKDROPS = {
    "night": (10, 12, 20),
    "stone": (104, 104, 104),
    "grass": (58, 96, 44),
    "invgui": (198, 198, 198),
}


def sheet(strip, sw, frames, indices, scale, bg, cols):
    rows = (len(indices) + cols - 1) // cols
    cell = sw * scale
    W = cols * cell
    H = rows * cell
    buf = bytearray(W * H * 4)
    br, bg_, bb = bg
    for i in range(W * H):
        o = i * 4
        buf[o] = br
        buf[o + 1] = bg_
        buf[o + 2] = bb
        buf[o + 3] = 255
    for n, fi in enumerate(indices):
        ox = (n % cols) * cell
        oy = (n // cols) * cell
        base = fi * sw * sw * 4
        for y in range(cell):
            sy = y // scale
            for x in range(cell):
                sx = x // scale
                so = base + (sy * sw + sx) * 4
                a = strip[so + 3] / 255.0
                if a <= 0:
                    continue
                do = ((oy + y) * W + (ox + x)) * 4
                buf[do] = int(strip[so] * a + buf[do] * (1 - a))
                buf[do + 1] = int(strip[so + 1] * a + buf[do + 1] * (1 - a))
                buf[do + 2] = int(strip[so + 2] * a + buf[do + 2] * (1 - a))
    return W, H, bytes(buf)


def box_down(strip, sw, frame_idx, factor):
    """Average-downsample one frame, the way GPU minification will in the GUI."""
    base = frame_idx * sw * sw * 4
    m = sw // factor
    out = []
    for y in range(m):
        for x in range(m):
            r = g = b = a = 0.0
            for dy in range(factor):
                for dx in range(factor):
                    s = base + ((y * factor + dy) * sw + (x * factor + dx)) * 4
                    al = strip[s + 3] / 255.0
                    r += strip[s] * al
                    g += strip[s + 1] * al
                    b += strip[s + 2] * al
                    a += al
            if a > 0:
                out.append((r / a, g / a, b / a, a / (factor * factor) * 255.0))
            else:
                out.append((0.0, 0.0, 0.0, 0.0))
    return m, out


def gui_sheet(strip, sw, indices, factor, bg, cols, zoom):
    """Frames minified to GUI size, then zoomed back up for inspection."""
    m = sw // factor
    cell = m * zoom
    rows = (len(indices) + cols - 1) // cols
    W = cols * cell
    H = rows * cell
    buf = bytearray(W * H * 4)
    for i in range(W * H):
        o = i * 4
        buf[o], buf[o + 1], buf[o + 2], buf[o + 3] = bg[0], bg[1], bg[2], 255
    for n, fi in enumerate(indices):
        mm, fr = box_down(strip, sw, fi, factor)
        ox = (n % cols) * cell
        oy = (n // cols) * cell
        for y in range(cell):
            for x in range(cell):
                r, g, b, a = fr[(y // zoom) * mm + (x // zoom)]
                al = a / 255.0
                if al <= 0:
                    continue
                do = ((oy + y) * W + (ox + x)) * 4
                buf[do] = int(r * al + buf[do] * (1 - al))
                buf[do + 1] = int(g * al + buf[do + 1] * (1 - al))
                buf[do + 2] = int(b * al + buf[do + 2] * (1 - al))
    return W, H, bytes(buf)


def main():
    w, h, px = read_rgba(STRIP)
    frames = h // w
    print("strip %dx%d -> %d frames of %dx%d" % (w, h, frames, w, w))
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "preview")
    os.makedirs(out_dir, exist_ok=True)

    picks = [0, 6, 12, 18, 24, 30, 36, 42]
    for name, bg in BACKDROPS.items():
        W, H, buf = sheet(px, w, frames, picks, 3, bg, 4)
        p = os.path.join(out_dir, "sheet_%s.png" % name)
        write_rgba(p, W, H, buf)
        print("  %s  %dx%d" % (os.path.relpath(p, ROOT), W, H))

    # One big hero frame for detail review.
    W, H, buf = sheet(px, w, frames, [6], 8, BACKDROPS["night"], 1)
    p = os.path.join(out_dir, "hero.png")
    write_rgba(p, W, H, buf)
    print("  %s  %dx%d" % (os.path.relpath(p, ROOT), W, H))

    # Every frame, small, to check the loop reads evenly.
    W, H, buf = sheet(px, w, frames, list(range(frames)), 2, BACKDROPS["night"], 12)
    p = os.path.join(out_dir, "allframes.png")
    write_rgba(p, W, H, buf)
    print("  %s  %dx%d" % (os.path.relpath(p, ROOT), W, H))

    # The one that actually matters: does it still read as a totem once the
    # sprite is minified into an inventory slot?
    for factor, label, zoom in ((w // 16, "gui16", 8), (w // 32, "gui32", 4)):
        if factor < 1:
            continue
        for bgname in ("night", "invgui"):
            W, H, buf = gui_sheet(px, w, picks, factor, BACKDROPS[bgname], 4, zoom)
            p = os.path.join(out_dir, "%s_%s.png" % (label, bgname))
            write_rgba(p, W, H, buf)
            print("  %s  %dx%d  (frames shown at %dx%d)"
                  % (os.path.relpath(p, ROOT), W, H, w // factor, w // factor))


if __name__ == "__main__":
    main()

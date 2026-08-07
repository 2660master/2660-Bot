#!/usr/bin/env python3
"""Write source/totem.png from an editable ASCII sprite.

This is a hand transcription of the reference image, made by reading the chat
rendering - it is a best-effort reading, not the original file. Edit ART or
PAL below and re-run to correct it, or just replace source/totem.png outright
with the real export; build_pack.py --source does not care where it came from.

Run:  python3 tools/make_source.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pnglib import write_rgba  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "source", "totem.png")

#  .  transparent      S  silver frame     K  black
#  C  cream            O  orange           W  white / light grey
#  G  mid grey         D  dark grey
ART = [
    "................",
    ".....S....S.....",
    "....SSSSSSSS....",
    "....SKKKKKKS....",
    "....SKKKKKKS....",
    "....SCCCCCCS....",
    "....SKKKKKKS....",
    "....SKCOOCKS....",
    "....SKCCCCKS....",
    "....SSSSSSSS....",
    ".GGGWWWWWWWWGGG.",
    "..GGWWGGGGWWGG..",
    "....WGGDDGGW....",
    ".....WGDDGW.....",
    ".....WGDDGW.....",
    "......WWWW......",
]

PAL = {
    "S": (0xC6, 0xC6, 0xC6),
    "K": (0x16, 0x16, 0x1A),
    "C": (0xF7, 0xEE, 0xDA),
    "O": (0xE8, 0x91, 0x2A),
    "W": (0xE8, 0xE8, 0xE8),
    "G": (0x9A, 0x9A, 0x9A),
    "D": (0x5E, 0x5E, 0x62),
}


def main():
    n = len(ART)
    if any(len(row) != n for row in ART):
        raise SystemExit("ART must be square; got %d rows of varying width" % n)
    buf = bytearray(n * n * 4)
    for y, row in enumerate(ART):
        for x, ch in enumerate(row):
            if ch == ".":
                continue
            if ch not in PAL:
                raise SystemExit("row %d col %d: '%s' is not in PAL" % (y, x, ch))
            r, g, b = PAL[ch]
            o = (y * n + x) * 4
            buf[o], buf[o + 1], buf[o + 2], buf[o + 3] = r, g, b, 255
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    write_rgba(OUT, n, n, bytes(buf))
    print("wrote %s (%dx%d)" % (os.path.relpath(OUT, ROOT), n, n))


if __name__ == "__main__":
    main()

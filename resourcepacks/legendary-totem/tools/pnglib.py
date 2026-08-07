"""Minimal dependency-free PNG writer (RGBA8).

The build machine has no Pillow, so the pack generator ships its own encoder.
Only what we need: 8-bit truecolour-with-alpha, non-interlaced, zlib level 9.
"""

import struct
import zlib


def write_rgba(path, width, height, pixels):
    """Write an RGBA8 PNG.

    `pixels` is a flat bytes/bytearray of length width * height * 4.
    """
    if len(pixels) != width * height * 4:
        raise ValueError(
            "expected %d bytes, got %d" % (width * height * 4, len(pixels))
        )

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0 (None) - the data is already very flat
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    out = b"\x89PNG\r\n\x1a\n"
    out += chunk(b"IHDR", ihdr)
    out += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    out += chunk(b"IEND", b"")

    with open(path, "wb") as fh:
        fh.write(out)
    return len(out)

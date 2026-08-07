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


def read_rgba(path):
    """Read a PNG and return (width, height, rgba_bytearray).

    Handles the colour types an image editor actually emits for pixel art:
    truecolour, truecolour+alpha, greyscale and palette (with tRNS).
    """
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("%s is not a PNG" % path)

    i = 8
    idat = b""
    width = height = depth = ctype = None
    palette = trns = None
    while i < len(data):
        ln = struct.unpack(">I", data[i:i + 4])[0]
        tag = data[i + 4:i + 8]
        body = data[i + 8:i + 8 + ln]
        i += 12 + ln
        if tag == b"IHDR":
            width, height, depth, ctype, _c, _f, interlace = struct.unpack(
                ">IIBBBBB", body
            )
            if interlace:
                raise ValueError("interlaced PNGs are not supported: %s" % path)
            if depth != 8:
                raise ValueError(
                    "%s is %d-bit; re-export as 8-bit per channel" % (path, depth)
                )
        elif tag == b"IDAT":
            idat += body
        elif tag == b"PLTE":
            palette = body
        elif tag == b"tRNS":
            trns = body
        elif tag == b"IEND":
            break

    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    raw = zlib.decompress(idat)
    stride = width * channels
    flat = bytearray()
    prev = bytearray(stride)
    pos = 0
    for _y in range(height):
        ftype = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if ftype:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                if ftype == 1:
                    line[x] = (line[x] + a) & 255
                elif ftype == 2:
                    line[x] = (line[x] + b) & 255
                elif ftype == 3:
                    line[x] = (line[x] + (a + b) // 2) & 255
                elif ftype == 4:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    line[x] = (line[x] + pr) & 255
        flat += line
        prev = line

    out = bytearray(width * height * 4)
    for n in range(width * height):
        s = n * channels
        o = n * 4
        if ctype == 6:
            out[o:o + 4] = flat[s:s + 4]
        elif ctype == 2:
            out[o:o + 3] = flat[s:s + 3]
            out[o + 3] = 255
        elif ctype == 0:
            v = flat[s]
            out[o] = out[o + 1] = out[o + 2] = v
            out[o + 3] = 255
        elif ctype == 4:
            v = flat[s]
            out[o] = out[o + 1] = out[o + 2] = v
            out[o + 3] = flat[s + 1]
        elif ctype == 3:
            idx = flat[s]
            out[o:o + 3] = palette[idx * 3:idx * 3 + 3]
            out[o + 3] = trns[idx] if trns and idx < len(trns) else 255
    return width, height, out

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the two synthetic example images with the standard library only.

The submission package is text-only, so the example plan references `img/chart_16x9.png`
(800x450) and `img/sample_2x3.png` (600x900); run this script once to materialise them:

    python3 example/make_example_images.py --out-dir example/img

They are placeholders that demonstrate aspect-ratio-preserving placement, not data.
"""
import argparse
import os
import struct
import zlib


def write_png(path, w, h, pixel):
    raw = bytearray()
    for y in range(h):
        raw.append(0)  # filter: none
        for x in range(w):
            raw += bytes(pixel(x, y, w, h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)  # 8-bit RGB
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def chart(x, y, w, h):
    """16:9 placeholder: pale background with blue bars."""
    band = (x * 7 // w) % 3
    if 40 < y < h - 40 and (x // 40 + y // 60) % 2 == 0:
        return (46 + band * 20, 116, 181)
    return (240, 244, 250)


def sample(x, y, w, h):
    """2:3 portrait placeholder: header band + diagonal stripes."""
    if (x + y) % 90 < 12:
        return (31, 56, 100)
    if y < 60:
        return (91, 155, 213)
    return (250, 250, 252)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "img"))
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    a = os.path.join(args.out_dir, "chart_16x9.png")
    b = os.path.join(args.out_dir, "sample_2x3.png")
    write_png(a, 800, 450, chart)
    write_png(b, 600, 900, sample)
    print("wrote %s (%d bytes) and %s (%d bytes)" % (a, os.path.getsize(a), b, os.path.getsize(b)))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
hex2img.py - turn output.hex (dumped by the testbench) back into a PNG
and compare it with the Python reference.

Usage:
    python3 hex2img.py output.hex gray_output.png
"""
import sys
from PIL import Image


def read_hex(path):
    vals = []
    for line in open(path):
        line = line.split("//")[0].strip()
        if not line or line.startswith("@"):
            continue
        for tok in line.split():
            vals.append(int(tok, 16))
    return vals


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "output.hex"
    dst = sys.argv[2] if len(sys.argv) > 2 else "gray_output.png"
    w, h = map(int, open("image_info.txt").read().split())

    vals = read_hex(src)
    if len(vals) != w * h:
        sys.exit(f"expected {w*h} pixels, found {len(vals)} in {src}")

    out = Image.new("L", (w, h))
    out.putdata([v & 0xFF for v in vals])
    out.save(dst)
    print(f"Wrote {dst} ({w}x{h})")

    try:
        ref = list(Image.open("reference_gray.png").convert("L").tobytes())
        bad = sum(1 for a, b in zip(ref, (v & 0xFF for v in vals)) if a != b)
        print("Compare with reference:", "PASS - all pixels match" if bad == 0
              else f"FAIL - {bad} pixels differ")
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    main()

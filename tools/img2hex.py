#!/usr/bin/env python3
"""
img2hex.py - convert an uploaded image (JPG/PNG/BMP...) into image.hex,
the data-memory initialisation file for the RISC-V processor.

Usage:
    python3 img2hex.py my_photo.jpg image.hex [--size 128]

The image is resized so its longest side is --size pixels (max 256 so it fits
the 1 MB data memory) and written as:
    word 0       : N = width*height
    word 1       : 0 (DONE flag)
    word 2, 3    : width, height
    words 4..63  : 0
    words 64..   : pixels 0x00RRGGBB, row by row
Also writes reference_gray.png (what the CPU *should* produce).
"""
import argparse
from PIL import Image


def gray(r, g, b):
    return (77 * r + 150 * g + 29 * b) >> 8   # same integer formula as the CPU


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("out", nargs="?", default="image.hex")
    ap.add_argument("--size", type=int, default=128,
                    help="longest side in pixels (default 128, max 256)")
    args = ap.parse_args()

    size = max(1, min(args.size, 256))
    img = Image.open(args.image).convert("RGB")
    img.thumbnail((size, size), Image.LANCZOS)
    w, h = img.size
    n = w * h
    raw = img.tobytes()
    px = [tuple(raw[i:i + 3]) for i in range(0, len(raw), 3)]

    header = [n, 0, w, h] + [0] * 60          # 64 words -> pixels start at 0x100
    with open(args.out, "w") as f:
        for v in header:
            f.write(f"{v:08x}\n")
        for r, g, b in px:
            f.write(f"{(r << 16) | (g << 8) | b:08x}\n")

    img.save("input_resized.png")
    ref = Image.new("L", (w, h))
    ref.putdata([gray(*p) for p in px])
    ref.save("reference_gray.png")
    with open("image_info.txt", "w") as f:
        f.write(f"{w} {h}\n")

    print(f"{args.image}: {w}x{h} = {n} pixels -> {args.out}")
    print("Also wrote input_resized.png, reference_gray.png, image_info.txt")


if __name__ == "__main__":
    main()

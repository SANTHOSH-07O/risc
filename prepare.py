#!/usr/bin/env python3
"""
prepare.py -- one command to get an image ready for the processor.

Does the two steps you need before any simulation:
  1. your photo            -> build/image.hex    (plus a reference PNG)
  2. sw/grayscale.s        -> build/program.hex

Usage
-----
    python prepare.py my_photo.jpg
    python prepare.py my_photo.jpg --size 128
    python prepare.py my_photo.jpg --size 32 --run     # also run the Python model

--size scales the image so its longest side is that many pixels. The aspect
ratio is kept and the image is never upscaled. Pick by how long you can wait
in a Verilog simulator (pixel counts shown for a square image):

    32   ->  1 024 px   seconds in xsim          good for a first try
    64   ->  4 096 px   under a minute           good for a demo
    128  -> 16 384 px   several minutes
    256  -> 65 536 px   long; fine for the Python model, slow in xsim

The Python model (sim/pipeline_model.py) handles any size in a few seconds,
so --run is cheap no matter what you pick.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")


def run(cmd, cwd):
    printable = " ".join(cmd)
    print(f"  $ {printable}")
    res = subprocess.run(cmd, cwd=cwd)
    if res.returncode != 0:
        sys.exit(f"\nFailed: {printable}")


def main():
    ap = argparse.ArgumentParser(
        description="Prepare image.hex and program.hex for the RV32I pipeline.")
    ap.add_argument("image", help="input photo (jpg/png/bmp/...)")
    ap.add_argument("--size", type=int, default=64,
                    help="scale longest side to SIZE px, max 256 (default 64)")
    ap.add_argument("--asm", default=os.path.join("sw", "grayscale.s"),
                    help="assembly program (default sw/grayscale.s)")
    ap.add_argument("--run", action="store_true",
                    help="also run the Python pipeline model and write the PNG")
    args = ap.parse_args()

    if not os.path.isfile(args.image):
        sys.exit(f"No such image: {args.image}")

    os.makedirs(BUILD, exist_ok=True)
    img = os.path.abspath(args.image)
    py = sys.executable

    print(f"\n[1/2] converting image -> image.hex  ({args.size}x{args.size})")
    run([py, os.path.join(HERE, "tools", "img2hex.py"),
         img, "image.hex", "--size", str(args.size)], cwd=BUILD)

    print("\n[2/2] assembling program -> program.hex")
    run([py, os.path.join(HERE, "sw", "assembler.py"),
         os.path.join(HERE, args.asm), "program.hex"], cwd=BUILD)

    if args.run:
        print("\n[run] cycle-accurate pipeline model")
        run([py, os.path.join(HERE, "sim", "pipeline_model.py"),
             "program.hex", "image.hex", "output.hex"], cwd=BUILD)
        print("\n[run] output.hex -> gray_output.png")
        run([py, os.path.join(HERE, "tools", "hex2img.py"),
             "output.hex", "gray_output.png"], cwd=BUILD)

    print(f"\nReady. Files are in {BUILD}")
    print("\nNext, pick one:")
    print("  Vivado   : Tools -> Run Tcl Script -> vivado/build_vivado.tcl")
    print(f"  Icarus   : {'sh run_sim.sh' } (needs iverilog)")
    if not args.run:
        print(f"  No tools : python sim/pipeline_model.py "
              f"build/program.hex build/image.hex build/output.hex")


if __name__ == "__main__":
    main()

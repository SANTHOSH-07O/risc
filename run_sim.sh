#!/bin/bash
# run_sim.sh - full flow with Icarus Verilog
#   ./run_sim.sh my_photo.jpg [size]
set -e
IMG=${1:?usage: ./run_sim.sh <image> [size]}
SIZE=${2:-64}
ROOT=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$ROOT/build" && cd "$ROOT/build"

echo "== 1. image -> image.hex"
python3 "$ROOT/tools/img2hex.py" "$IMG" image.hex --size "$SIZE"
echo "== 2. assemble grayscale.s -> program.hex"
python3 "$ROOT/sw/assembler.py" "$ROOT/sw/grayscale.s" program.hex
echo "== 3. compile RTL"
iverilog -g2005 -I "$ROOT/rtl" -o cpu_sim "$ROOT"/rtl/*.v "$ROOT/tb/tb_grayscale.v"
echo "== 4. simulate"
vvp cpu_sim
echo "== 5. output.hex -> gray_output.png"
python3 "$ROOT/tools/hex2img.py" output.hex gray_output.png
echo "Results in $ROOT/build/"

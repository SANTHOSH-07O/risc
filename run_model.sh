#!/bin/bash
# run_model.sh - same flow using the Python cycle-accurate model (no Verilog tools needed)
#   ./run_model.sh my_photo.jpg [size]
set -e
IMG=${1:?usage: ./run_model.sh <image> [size]}
SIZE=${2:-128}
ROOT=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$ROOT/build" && cd "$ROOT/build"
python3 "$ROOT/tools/img2hex.py" "$IMG" image.hex --size "$SIZE"
python3 "$ROOT/sw/assembler.py" "$ROOT/sw/grayscale.s" program.hex
python3 "$ROOT/sim/pipeline_model.py" program.hex image.hex output.hex
python3 "$ROOT/tools/hex2img.py" output.hex gray_output.png

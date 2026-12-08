# RV32I 5-Stage Pipelined RISC-V Processor — Image Grayscale Application

A 32-bit RISC-V (RV32I) soft processor with a classic 5-stage pipeline, written in
Verilog, running a grayscale conversion program on an **uploaded image file**
(JPG / PNG / BMP). No camera is involved: the image is converted on your PC into a
memory initialisation file that is preloaded into the CPU's data memory.

```
 your_photo.jpg ──► img2hex.py  ──► image.hex   ─┐
                                                 ├─► [ RV32I 5-stage pipeline ] ─► output.hex ─► hex2img.py ─► gray_output.png
 sw/grayscale.s ──► assembler.py ──► program.hex ┘
```

<p align="center">
  <img src="examples/sample_input_64.png" width="200" alt="input"/>
  &nbsp;&nbsp;&nbsp;
  <img src="examples/sample_output_gray.png" width="200" alt="grayscale output"/>
</p>
<p align="center"><em>left: input (64×64) &nbsp;·&nbsp; right: output produced by the processor</em></p>

**Status:** verified in hardware simulation. Built and simulated in **Vivado 2025.1
(xsim)**, where the RTL retires a 32×32 image in **36,872 cycles** — cycle-for-cycle
identical to the independent Python model. The grayscale output matches a bit-exact
software reference on every pixel, and the pipeline passes an instruction/hazard
self-test against a separate reference ISS.

---

## Quick start

```bash
git clone https://github.com/SANTHOSH-07O/risc
cd risc
pip install pillow

# 1. prepare an image + the program, and run it on the cycle-accurate model
python prepare.py examples/sample_input.png --size 64 --run
```

Expected output:

```
pixels=4096  cycles=147464  instructions=135174  CPI=1.091  load-use stalls=4096  taken-branch flushes=4096
Wrote gray_output.png (64x64)
Compare with reference: PASS - all pixels match
```

`build/gray_output.png` is your grayscale image. That path needs no Verilog
simulator at all — `sim/pipeline_model.py` is a cycle-accurate model of the RTL.
To run the actual Verilog, see **Vivado** or **Icarus Verilog** below.

---

## Unattended batch mode — drop images in, get results out

No paths to edit, no commands to retype, nobody has to be watching:

```bash
python watch.py
```

Leave it running. Drop any number of images into `inbox/` — from Explorer, a
phone transfer, a script — and the grayscale results appear in `outbox/` named
after the originals. Processed files move to `processed/`. Stop with Ctrl+C.

```
[08:19:12] watching  C:\Users\...\risc\inbox
[08:19:19] -> holiday.jpg
[08:19:19]    64x48 = 3072 pixels
[08:19:19]    pixels=3072  cycles=110600  CPI=1.091
[08:19:19]    PASS -> outbox/holiday_gray.png
```

| Option | Effect |
|---|---|
| `--size 128` | bigger images (longest side, max 256) |
| `--engine xsim` | run the **real Verilog** through Vivado for every image, instead of the model |
| `--once` | process what is already in the inbox, then exit |
| `--inbox D:\photos` | watch a different folder |
| `--keep` | leave originals where they are |

It waits for a file to finish copying before reading it, so dropping a large
image over a network share is safe. A file that still will not decode after ten
tries goes to `failed/` rather than blocking the queue.

`--engine xsim` reuses the Vivado project through `vivado/run_once.tcl`, so only
the first image pays the project-creation cost. It needs `vivado` on PATH, or
pass `--vivado "C:/Xilinx/Vivado/2025.1/bin/vivado.bat"`.

### Using the laptop camera instead of a file

```bash
python -m pip install opencv-python
python tools/capture.py --preview      # SPACE to shoot
```

The frame lands in `inbox/`, where `watch.py` picks it up.

This changes only where the *file* comes from. The processor never sees a
camera — there is no camera interface in the RTL, no streaming and no frame
buffer. The captured frame becomes a `.png`, then `image.hex`, exactly as an
uploaded photo does. If your specification says the image must be uploaded
rather than captured, use the upload path and leave this script unused.

---

## Running the Verilog in Vivado (automated)

You do **not** need Synthesis or Implementation. This is a Behavioral Simulation.

```bash
# 1. make the memory images (once per image)
python prepare.py my_photo.jpg --size 64
```

```
# 2. in Vivado:  Tools ─► Run Tcl Script...  ─►  vivado/build_vivado.tcl
```

Or from the Vivado Tcl Console:

```tcl
cd <path-to-repo>/vivado
source build_vivado.tcl
```

That single script does everything: creates the project, adds all RTL sources,
marks `riscv_defs.vh` as a Global Include, sets `tb_grayscale` as the simulation
top, passes the absolute hex paths into the testbench as Verilog defines, and
launches the simulation. It finds the repo from its own location, so there are no
paths to edit.

```bash
# 3. turn the result back into a picture
cd build
python ../tools/hex2img.py output.hex gray_output.png
```

Options at the top of `build_vivado.tcl` if you want them: `PART` (any installed
FPGA part works — it is only a simulation), `PROJ_NAME`, and `RUN_SIM` (set to `0`
to build the project without simulating).

### Doing it by hand instead

<details>
<summary>Click for the manual GUI steps</summary>

1. **Create Project** → RTL Project → *Do not specify sources at this time*.
2. Pick any part, e.g. `xc7a35tcpg236-1`.
3. **Add Sources** → *design sources* → everything in `rtl/` (all `.v` plus `riscv_defs.vh`).
4. **Add Sources** → *simulation sources* → `tb/tb_grayscale.v`.
5. Right-click `riscv_defs.vh` in the Sources pane → **Set Global Include**.
6. Right-click `tb_grayscale` under `sim_1` → **Set as Top**.
7. Either copy `build/program.hex` and `build/image.hex` into
   `<project>.sim/sim_1/behav/xsim/`, or set the defines under
   Settings → Simulation → `verilog_define`:
   ```
   IMEM_HEX="C:/path/to/repo/build/program.hex"
   DMEM_HEX="C:/path/to/repo/build/image.hex"
   OUT_HEX="C:/path/to/repo/build/output.hex"
   ```
8. Settings → Simulation → `xsim.simulate.runtime` = `all`.
9. **Run Simulation** → **Run Behavioral Simulation**, then **Run All** (F3).

</details>

### Watching the pipeline in the waveform

In the **Scope** panel go to `tb_grayscale → dut → u_core` and add:

| Signal | Shows |
|---|---|
| `pc`, `ifid_instr` | fetch and decode |
| `alu_result_ex`, `forward_a`, `forward_b` | execute, and which forwarding path is active |
| `stall` | the load-use hazard — pulses once per pixel |
| `pc_src_ex`, `ifid_flush` | branch taken, pipeline flushed |
| `wb_data`, `memwb_rd`, `memwb_reg_write` | write back |

Right-click → Radix → Hexadecimal, then zoom into the first few hundred ns.
Use a small image (`--size 16`) when capturing waveforms.

---

## Running the Verilog in Icarus Verilog

```bash
./run_sim.sh my_photo.jpg 64
```

Or by hand:

```bash
python prepare.py my_photo.jpg --size 64
cd build
iverilog -g2005 -I ../rtl -o cpu_sim ../rtl/*.v ../tb/tb_grayscale.v
vvp cpu_sim
python ../tools/hex2img.py output.hex gray_output.png
```

Add `-DDUMP` to the `iverilog` line to get `wave.vcd` for GtkWave.

---

## Choosing an image size

`--size N` scales the image so its **longest side** is N pixels. Aspect ratio is
preserved and the image is never upscaled, so a 50×40 photo stays 50×40 whatever
you pass. Pick N by how long you are willing to wait in a Verilog simulator —
the pixel counts below are for a square image:

| `--size` | pixels (square) | xsim | Python model |
|---|---|---|---|
| 16 | 256 | instant — use this for waveforms | instant |
| 32 | 1 024 | seconds | instant |
| **64** | **4 096** | **under a minute — good for a demo** | ~1 s |
| 128 | 16 384 | several minutes | ~3 s |
| 256 | 65 536 | slow | ~12 s |

`--size` is capped at 256. Data memory is 1 MB, so images up to 256×256 fit.

---

## Repository layout

| Path | What it is |
|---|---|
| `rtl/riscv_defs.vh` | Opcodes, ALU codes, mux-select constants |
| `rtl/alu.v` | 32-bit ALU (add, sub, shifts, compare, logic) |
| `rtl/regfile.v` | 32 × 32-bit registers, x0 = 0, write-through bypass |
| `rtl/imm_gen.v` | Immediate generator (I, S, B, U, J formats) |
| `rtl/control_unit.v` | Main decoder + ALU decoder |
| `rtl/forwarding_unit.v` | Data-hazard bypass (EX/MEM → EX, MEM/WB → EX) |
| `rtl/hazard_unit.v` | Load-use stall + branch flush |
| `rtl/imem.v` | Instruction memory, loads `program.hex` |
| `rtl/dmem.v` | Data memory, byte/half/word access, loads `image.hex` |
| `rtl/riscv_core.v` | **The 5-stage pipeline** (IF, ID, EX, MEM, WB) |
| `rtl/riscv_soc.v` | Top level: core + imem + dmem |
| `tb/tb_grayscale.v` | Testbench: runs the program, dumps `output.hex`, prints cycles and CPI |
| `sw/grayscale.s` | RGB → gray program in RISC-V assembly |
| `sw/test_all.s` | Test program covering every instruction class and hazard |
| `sw/assembler.py` | Small RV32I assembler — no RISC-V GCC needed |
| `tools/img2hex.py` | Uploaded image → `image.hex` (+ a reference answer) |
| `tools/hex2img.py` | `output.hex` → PNG, and compares against the reference |
| `sim/pipeline_model.py` | Cycle-accurate Python model of the same pipeline |
| `sim/selftest.py` | Checks the pipeline against a reference ISS on `test_all.s` |
| `vivado/build_vivado.tcl` | One-shot Vivado project + simulation script |
| `vivado/run_once.tcl` | Re-simulate without rebuilding the project (used by `watch.py --engine xsim`) |
| `tools/capture.py` | Optional: grab a webcam frame as an image source |
| `prepare.py` | image + program → `build/` in one command |
| `watch.py` | Unattended: watches `inbox/`, writes results to `outbox/` |
| `docs/STAGES.md` | **Which RTL file implements which pipeline stage** |
| `run_sim.sh` | Whole flow with Icarus Verilog |
| `run_model.sh` | Whole flow with the Python model |

---

## Processor architecture

```
        IF                ID                   EX                  MEM              WB
   ┌─────────┐  IF/ID ┌──────────┐  ID/EX ┌──────────────┐ EX/MEM ┌────────┐ MEM/WB ┌──────┐
PC─► imem    ├──║──►──┤ decode   ├──║──►──┤ fwd muxes    ├──║──►──┤ dmem   ├──║──►──┤ mux  ├─► regfile
 ▲ └─────────┘  ║     │ regfile  │  ║     │ ALU          │  ║     │ ld/st  │  ║     └──────┘
 │              ║     │ imm_gen  │  ║     │ branch cmp   │  ║     └────────┘  ║
 │              ║     │ control  │  ║     │ target addr  │  ║                 ║
 │              ║     └──────────┘  ║     └──────┬───────┘  ║                 ║
 └──────── branch/jump target (pc_src) ──────────┘          ║                 ║
                    ▲ forwarding: EX/MEM ──► EX, MEM/WB ──► EX ◄──────────────┘
```

All five stages live in `rtl/riscv_core.v`; the other RTL files are components
the stages use. **[docs/STAGES.md](docs/STAGES.md) maps every stage to its exact
line range and every file to the stage it serves.**

| Stage | Lines in `riscv_core.v` | Work done |
|---|---|---|
| **IF** | 37–50 | `PC → imem`, `PC+4`, or the branch target when `pc_src = 1` |
| **ID** | 67–100 | Split instruction fields, read rs1/rs2, build the immediate, generate control signals |
| **EX** | 134–180 | Forwarding muxes, ALU, branch comparison, branch/JAL/JALR target |
| **MEM** | 201–208 | Load/store to data memory (LB, LH, LW, LBU, LHU, SB, SH, SW) |
| **WB** | 227–233 | Choose ALU result, memory data or PC+4 and write it to `rd` |

### Hazard handling

| Hazard | Solution | Cost |
|---|---|---|
| ALU result needed by the next instruction | Forward from EX/MEM | 0 cycles |
| Result needed 2 instructions later | Forward from MEM/WB | 0 cycles |
| Result needed 3 instructions later | Regfile write-through bypass | 0 cycles |
| **Load-use** (`lw x6` then `srli x7, x6`) | Stall PC and IF/ID, bubble into ID/EX | 1 cycle |
| **Taken branch / JAL / JALR** | Resolved in EX, flush IF/ID and ID/EX | 2 cycles |

Branch prediction is static predict-not-taken.

### Supported instructions

All 37 RV32I user instructions:

`LUI AUIPC JAL JALR BEQ BNE BLT BGE BLTU BGEU LB LH LW LBU LHU SB SH SW ADDI SLTI
SLTIU XORI ORI ANDI SLLI SRLI SRAI ADD SUB SLL SLT SLTU XOR SRL SRA OR AND`

`FENCE`, `ECALL` and `EBREAK` are decoded as NOPs.

---

## The grayscale application

Formula — ITU-R BT.601, integer form:

```
Y = (77·R + 150·G + 29·B) >> 8
```

RV32I has no multiply instruction, so each multiply is done with shifts and adds:
`77 = 64+8+4+1`, `150 = 128+16+4+2`, `29 = 16+8+4+1`. See `sw/grayscale.s` —
33 instructions per pixel, 41 machine instructions in total.

### Data memory map

| Byte address | Contents |
|---|---|
| `0x000` | N = number of pixels |
| `0x004` | DONE flag — the program writes 1 when finished, and the testbench then stops |
| `0x008`, `0x00C` | width, height |
| `0x100` | N input pixels, one word each: `0x00RRGGBB` |
| `0x100 + 4N` | N output pixels, one word each: `0x000000YY` |

---

## Verifying the processor

```bash
python sim/selftest.py
```

```
cycles=76  instructions=52  stalls=2  flushes=10
SELFTEST PASS
```

`sw/test_all.s` covers every instruction class, both forwarding paths, load-use
stalls, store-after-load, all six branch types taken and not taken, and a
JAL/JALR call-return. The pipeline is checked against a non-pipelined reference
ISS — all 32 registers and all of data memory must agree.

To run the same test on the RTL, assemble `test_all.s` to `program.hex` and
simulate. Memory word `0x210` should hold **111** when it finishes.

---

## Performance

| Metric | 64×64 (4 096 px) | 128×128 (16 384 px) |
|---|---|---|
| Instructions per pixel | 33 | 33 |
| Cycles | 147 464 | 589 832 |
| Instructions retired | 135 174 | 540 678 |
| **CPI** | **1.091** | **1.091** |
| Time at 100 MHz | 1.5 ms | 5.9 ms |

The CPI of 1.091 is exactly 1 load-use stall + 2 flush cycles per pixel
iteration, which is what the loop in `sw/grayscale.s` should cost.

---

## Ideas for extending it

- Add the **M extension** (`MUL`) and replace the shift-add multiplies.
- Move branch resolution into ID to cut the taken-branch penalty to 1 cycle.
- Add a branch predictor, so the loop branch costs 0 cycles.
- Pack 4 gray pixels per word with `SB` to save memory.
- Other filters: inversion, threshold, brightness, 3×3 blur, Sobel edge detection.
- **FPGA:** change `dmem` to a synchronous read so it maps to Block RAM, and add
  a UART that streams the image in and out from the PC.

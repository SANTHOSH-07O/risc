#!/usr/bin/env python3
"""
selftest.py - assemble sw/test_all.s, run it on the cycle-accurate pipeline
model AND on a simple one-instruction-at-a-time reference ISS, and check
that registers and memory agree (proves forwarding / stall / flush logic).

Usage:  python3 sim/selftest.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "sw"))
from assembler import assemble                       # noqa: E402
from pipeline_model import (Pipeline, imm_gen, control, alu, s32, M32)  # noqa: E402


def iss(prog, dmem_words=4096, max_steps=100000):
    """Plain single-cycle reference: no pipeline, no hazards."""
    p = Pipeline(prog, [0] * dmem_words, dmem_words)   # reuse its memory helpers
    regs, pc = [0] * 32, 0
    for _ in range(max_steps):
        i = p.imem[pc >> 2]
        c = control(i)
        rd, f3 = (i >> 7) & 31, (i >> 12) & 7
        a1, a2 = regs[(i >> 15) & 31], regs[(i >> 20) & 31]
        imm = imm_gen(i)
        a = {"PC": pc, "ZERO": 0}.get(c["a_src"], a1)
        res = alu(a, imm if c["b_imm"] else a2, c["alu"])
        nxt = (pc + 4) & M32
        if c["branch"]:
            cond = {0: a1 == a2, 1: a1 != a2, 4: s32(a1) < s32(a2), 5: s32(a1) >= s32(a2),
                    6: a1 < a2, 7: a1 >= a2}[f3]
            if cond: nxt = (pc + imm) & M32
        if c["jump"]: nxt = (pc + imm) & M32
        if c["jalr"]: nxt = (a1 + imm) & M32 & ~1
        if c["mem_write"]:
            p.dmem_write(res, a2, f3)
            if res == 4 and a2 == 1:
                return regs, p.dmem
        val = {"MEM": p.dmem_read(res, f3) if c["mem_read"] else 0,
               "PC4": (pc + 4) & M32}.get(c["wb_sel"], res)
        if c["reg_write"] and rd:
            regs[rd] = val
        pc = nxt
    raise SystemExit("ISS timeout")


def main():
    src = open(os.path.join(HERE, "..", "sw", "test_all.s")).read()
    prog, _ = assemble(src)
    ref_regs, ref_mem = iss(prog)

    pipe = Pipeline(prog, [0] * 4096, 4096)
    while not pipe.step():
        if pipe.cycles > 100000:
            raise SystemExit("pipeline timeout")
    # let the last instructions in flight reach WB
    for _ in range(4):
        pipe.step()

    ok = True
    for r in range(32):
        if pipe.regs[r] != ref_regs[r]:
            ok = False
            print(f"x{r}: pipeline={pipe.regs[r]:08x}  reference={ref_regs[r]:08x}")
    if pipe.dmem[:4096] != ref_mem[:4096]:
        ok = False
        print("data memory differs")
    marker = ref_mem[0x210 >> 2]
    if s32(marker) != 111:
        ok = False
        print(f"branch/jump path marker = {s32(marker)}, expected 111")

    print(f"cycles={pipe.cycles}  instructions={pipe.instret}  stalls={pipe.stalls}  flushes={pipe.flushes}")
    print("SELFTEST PASS" if ok else "SELFTEST FAIL")
    for r in (2, 3, 4, 24, 25, 26, 27, 28, 29, 30):
        print(f"  x{r:<2} = {s32(pipe.regs[r]):>11}  (0x{pipe.regs[r]:08x})")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

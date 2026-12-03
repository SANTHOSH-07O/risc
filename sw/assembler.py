#!/usr/bin/env python3
"""
assembler.py - tiny two-pass RV32I assembler (no toolchain needed).

Usage:
    python3 assembler.py grayscale.s program.hex

Supports all RV32I base instructions, labels, comments (#), x0..x31 and ABI
register names, decimal / hex immediates, and a few pseudo-instructions:
    nop, mv rd,rs, li rd,imm, j label, beqz/bnez rs,label, ret
Output: one 32-bit hex word per line, for $readmemh.
"""
import re
import sys

ABI = {"zero": 0, "ra": 1, "sp": 2, "gp": 3, "tp": 4, "t0": 5, "t1": 6, "t2": 7,
       "s0": 8, "fp": 8, "s1": 9, "a0": 10, "a1": 11, "a2": 12, "a3": 13, "a4": 14,
       "a5": 15, "a6": 16, "a7": 17, "s2": 18, "s3": 19, "s4": 20, "s5": 21,
       "s6": 22, "s7": 23, "s8": 24, "s9": 25, "s10": 26, "s11": 27, "t3": 28,
       "t4": 29, "t5": 30, "t6": 31}

R_TYPE = {  # name: (funct7, funct3)
    "add": (0x00, 0), "sub": (0x20, 0), "sll": (0x00, 1), "slt": (0x00, 2),
    "sltu": (0x00, 3), "xor": (0x00, 4), "srl": (0x00, 5), "sra": (0x20, 5),
    "or": (0x00, 6), "and": (0x00, 7)}
I_ALU = {"addi": 0, "slti": 2, "sltiu": 3, "xori": 4, "ori": 6, "andi": 7}
SHIFT_I = {"slli": (0x00, 1), "srli": (0x00, 5), "srai": (0x20, 5)}
LOADS = {"lb": 0, "lh": 1, "lw": 2, "lbu": 4, "lhu": 5}
STORES = {"sb": 0, "sh": 1, "sw": 2}
BRANCH = {"beq": 0, "bne": 1, "blt": 4, "bge": 5, "bltu": 6, "bgeu": 7}


def reg(tok):
    tok = tok.strip().lower()
    if tok in ABI:
        return ABI[tok]
    m = re.fullmatch(r"x(\d+)", tok)
    if not m or int(m.group(1)) > 31:
        raise ValueError(f"bad register '{tok}'")
    return int(m.group(1))


def num(tok):
    return int(tok.strip(), 0)


def check(val, bits, signed=True, what="imm"):
    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if not lo <= val <= hi:
        raise ValueError(f"{what} {val} out of range [{lo}, {hi}]")
    return val & ((1 << bits) - 1)


def enc_r(f7, rs2, rs1, f3, rd, op):
    return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def enc_i(imm, rs1, f3, rd, op):
    return (check(imm, 12) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def enc_s(imm, rs2, rs1, f3, op):
    imm = check(imm, 12)
    return ((imm >> 5) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((imm & 0x1F) << 7) | op


def enc_b(off, rs2, rs1, f3):
    if off % 2:
        raise ValueError("branch offset must be even")
    o = check(off, 13, what="branch offset")
    return (((o >> 12) & 1) << 31) | (((o >> 5) & 0x3F) << 25) | (rs2 << 20) | (rs1 << 15) | \
           (f3 << 12) | (((o >> 1) & 0xF) << 8) | (((o >> 11) & 1) << 7) | 0x63


def enc_u(imm20, rd, op):
    return ((imm20 & 0xFFFFF) << 12) | (rd << 7) | op


def enc_j(off, rd):
    if off % 2:
        raise ValueError("jump offset must be even")
    o = check(off, 21, what="jump offset")
    return (((o >> 20) & 1) << 31) | (((o >> 1) & 0x3FF) << 21) | (((o >> 11) & 1) << 20) | \
           (((o >> 12) & 0xFF) << 12) | (rd << 7) | 0x6F


def mem_operand(tok):
    m = re.fullmatch(r"\s*(-?\w*)\s*\(\s*(\w+)\s*\)\s*", tok)
    if not m:
        raise ValueError(f"bad memory operand '{tok}'")
    return (num(m.group(1)) if m.group(1) else 0), reg(m.group(2))


def expand_pseudo(op, args):
    """Return a list of (op, args) real instructions."""
    if op == "nop":
        return [("addi", ["x0", "x0", "0"])]
    if op == "mv":
        return [("addi", [args[0], args[1], "0"])]
    if op == "j":
        return [("jal", ["x0", args[0]])]
    if op == "ret":
        return [("jalr", ["x0", "0(x1)"])]
    if op == "beqz":
        return [("beq", [args[0], "x0", args[1]])]
    if op == "bnez":
        return [("bne", [args[0], "x0", args[1]])]
    if op == "li":
        v = num(args[1])
        if -2048 <= v <= 2047:
            return [("addi", [args[0], "x0", str(v)])]
        v &= 0xFFFFFFFF
        lo = v & 0xFFF
        if lo >= 0x800:
            lo -= 0x1000
        hi = ((v - lo) >> 12) & 0xFFFFF
        return [("lui", [args[0], str(hi)]), ("addi", [args[0], args[0], str(lo)])]
    return [(op, args)]


def parse(src):
    """Pass 1: strip comments, collect labels, expand pseudo-ops."""
    labels, prog = {}, []
    for lineno, raw in enumerate(src.splitlines(), 1):
        line = raw.split("#")[0].strip()
        while ":" in line:
            lab, line = line.split(":", 1)
            labels[lab.strip()] = 4 * len(prog)
            line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        op = parts[0].lower()
        args = [a.strip() for a in parts[1].split(",")] if len(parts) > 1 else []
        for real in expand_pseudo(op, args):
            prog.append((lineno, raw.strip(), real[0], real[1]))
    return labels, prog


def target(tok, labels, pc):
    tok = tok.strip()
    if tok in labels:
        return labels[tok] - pc
    return num(tok)


def assemble_one(op, a, pc, labels):
    if op in R_TYPE:
        f7, f3 = R_TYPE[op]
        return enc_r(f7, reg(a[2]), reg(a[1]), f3, reg(a[0]), 0x33)
    if op in I_ALU:
        return enc_i(num(a[2]), reg(a[1]), I_ALU[op], reg(a[0]), 0x13)
    if op in SHIFT_I:
        f7, f3 = SHIFT_I[op]
        sh = check(num(a[2]), 5, signed=False, what="shamt")
        return enc_r(f7, sh, reg(a[1]), f3, reg(a[0]), 0x13)
    if op in LOADS:
        imm, rs1 = mem_operand(a[1])
        return enc_i(imm, rs1, LOADS[op], reg(a[0]), 0x03)
    if op in STORES:
        imm, rs1 = mem_operand(a[1])
        return enc_s(imm, reg(a[0]), rs1, STORES[op], 0x23)
    if op in BRANCH:
        return enc_b(target(a[2], labels, pc), reg(a[1]), reg(a[0]), BRANCH[op])
    if op == "jal":
        if len(a) == 1:
            a = ["x1", a[0]]
        return enc_j(target(a[1], labels, pc), reg(a[0]))
    if op == "jalr":
        if len(a) == 2:
            imm, rs1 = mem_operand(a[1])
        else:
            imm, rs1 = num(a[2]), reg(a[1])
        return enc_i(imm, rs1, 0, reg(a[0]), 0x67)
    if op == "lui":
        return enc_u(num(a[1]), reg(a[0]), 0x37)
    if op == "auipc":
        return enc_u(num(a[1]), reg(a[0]), 0x17)
    if op == "ecall":
        return 0x00000073
    if op == "ebreak":
        return 0x00100073
    if op == "fence":
        return 0x0000000F
    raise ValueError(f"unknown instruction '{op}'")


def assemble(src):
    labels, prog = parse(src)
    words, listing = [], []
    for i, (lineno, raw, op, args) in enumerate(prog):
        pc = 4 * i
        try:
            w = assemble_one(op, args, pc, labels)
        except Exception as e:
            raise SystemExit(f"line {lineno}: {raw}\n  error: {e}")
        words.append(w)
        listing.append(f"{pc:08x}:  {w:08x}    {raw}")
    return words, listing


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    src = open(sys.argv[1]).read()
    words, listing = assemble(src)
    with open(sys.argv[2], "w") as f:
        for w in words:
            f.write(f"{w:08x}\n")
    lst = sys.argv[2].rsplit(".", 1)[0] + ".lst"
    with open(lst, "w") as f:
        f.write("\n".join(listing) + "\n")
    print(f"Assembled {len(words)} instructions -> {sys.argv[2]} (listing: {lst})")


if __name__ == "__main__":
    main()

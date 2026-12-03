#!/usr/bin/env python3
"""
pipeline_model.py - cycle-accurate Python model of rtl/riscv_core.v.

It mirrors the RTL register by register (IF/ID, ID/EX, EX/MEM, MEM/WB), with the
same forwarding, load-use stall and branch-flush rules. Use it as a golden
model / quick simulator when no Verilog simulator is available.

Usage (from the folder holding program.hex and image.hex):
    python3 pipeline_model.py [program.hex] [image.hex] [output.hex]
"""
import sys

M32 = 0xFFFFFFFF
NOP = 0x00000013


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def s32(v):
    return sx(v, 32)


def read_hex(path):
    out = []
    for line in open(path):
        line = line.split("//")[0].strip()
        if line and not line.startswith("@"):
            out += [int(t, 16) for t in line.split()]
    return out


def imm_gen(i):
    op = i & 0x7F
    if op in (0x13, 0x03, 0x67):
        return sx(i >> 20, 12) & M32
    if op == 0x23:
        return sx(((i >> 25) << 5) | ((i >> 7) & 0x1F), 12) & M32
    if op == 0x63:
        v = (((i >> 31) & 1) << 12) | (((i >> 7) & 1) << 11) | (((i >> 25) & 0x3F) << 5) | (((i >> 8) & 0xF) << 1)
        return sx(v, 13) & M32
    if op in (0x37, 0x17):
        return i & 0xFFFFF000
    if op == 0x6F:
        v = (((i >> 31) & 1) << 20) | (((i >> 12) & 0xFF) << 12) | (((i >> 20) & 1) << 11) | (((i >> 21) & 0x3FF) << 1)
        return sx(v, 21) & M32
    return 0


def control(i):
    """Same truth table as control_unit.v"""
    op, f3, f7b5 = i & 0x7F, (i >> 12) & 7, (i >> 30) & 1
    c = dict(reg_write=0, mem_read=0, mem_write=0, wb_sel="ALU", a_src="RS1",
             b_imm=0, branch=0, jump=0, jalr=0, alu="ADD")
    if op == 0x33: c.update(reg_write=1)
    elif op == 0x13: c.update(reg_write=1, b_imm=1)
    elif op == 0x03: c.update(reg_write=1, b_imm=1, mem_read=1, wb_sel="MEM")
    elif op == 0x23: c.update(mem_write=1, b_imm=1)
    elif op == 0x63: c.update(branch=1)
    elif op == 0x6F: c.update(reg_write=1, jump=1, wb_sel="PC4")
    elif op == 0x67: c.update(reg_write=1, jalr=1, wb_sel="PC4", b_imm=1)
    elif op == 0x37: c.update(reg_write=1, a_src="ZERO", b_imm=1)
    elif op == 0x17: c.update(reg_write=1, a_src="PC", b_imm=1)
    if op in (0x33, 0x13):
        c["alu"] = {0: "SUB" if (op == 0x33 and f7b5) else "ADD", 1: "SLL", 2: "SLT", 3: "SLTU",
                    4: "XOR", 5: "SRA" if f7b5 else "SRL", 6: "OR", 7: "AND"}[f3]
    elif op == 0x37:
        c["alu"] = "PASSB"
    return c


def alu(a, b, op):
    sh = b & 31
    return {"ADD": a + b, "SUB": a - b, "SLL": a << sh, "SLT": int(s32(a) < s32(b)),
            "SLTU": int(a < b), "XOR": a ^ b, "SRL": a >> sh, "SRA": s32(a) >> sh,
            "OR": a | b, "AND": a & b, "PASSB": b}[op] & M32


BUBBLE_IDEX = dict(c=control(NOP) | dict(reg_write=0), pc=0, rd1=0, rd2=0, imm=0,
                   rs1=0, rs2=0, rd=0, f3=0, valid=0)


class Pipeline:
    def __init__(self, prog, data, dmem_words=262144):
        self.imem = prog + [NOP] * (4096 - len(prog))
        self.dmem = data + [0] * (dmem_words - len(data))
        self.regs = [0] * 32
        self.pc = 0
        self.ifid = dict(pc=0, instr=NOP, valid=0)
        self.idex = dict(BUBBLE_IDEX)
        self.exmem = dict(reg_write=0, mem_read=0, mem_write=0, rd=0, wb_sel="ALU",
                          alu=0, pc4=0, store=0, f3=0, valid=0)
        self.memwb = dict(reg_write=0, rd=0, wb_sel="ALU", alu=0, mem=0, pc4=0, valid=0)
        self.cycles = self.instret = self.stalls = self.flushes = 0

    def dmem_read(self, addr, f3):
        word = self.dmem[(addr >> 2) % len(self.dmem)]
        b = (word >> (8 * (addr & 3))) & 0xFF
        h = (word >> (16 * ((addr >> 1) & 1))) & 0xFFFF
        return {0: sx(b, 8) & M32, 1: sx(h, 16) & M32, 4: b, 5: h}.get(f3, word)

    def dmem_write(self, addr, data, f3):
        i = (addr >> 2) % len(self.dmem)
        if f3 == 0:
            s = 8 * (addr & 3); self.dmem[i] = (self.dmem[i] & ~(0xFF << s) & M32) | ((data & 0xFF) << s)
        elif f3 == 1:
            s = 16 * ((addr >> 1) & 1); self.dmem[i] = (self.dmem[i] & ~(0xFFFF << s) & M32) | ((data & 0xFFFF) << s)
        else:
            self.dmem[i] = data & M32

    def step(self):
        ifid, idex, exmem, memwb = self.ifid, self.idex, self.exmem, self.memwb

        # ---------- WB ----------
        wb_data = {"MEM": memwb["mem"], "PC4": memwb["pc4"]}.get(memwb["wb_sel"], memwb["alu"])
        if memwb["valid"]:
            self.instret += 1

        # ---------- ID ----------
        ins = ifid["instr"]
        rd_id, f3_id = (ins >> 7) & 31, (ins >> 12) & 7
        rs1_id, rs2_id = (ins >> 15) & 31, (ins >> 20) & 31

        def rf(r):  # regfile with write-through bypass
            if r == 0: return 0
            if memwb["reg_write"] and memwb["rd"] == r: return wb_data
            return self.regs[r]
        ctrl_id = control(ins)

        # ---------- EX ----------
        exmem_fwd = exmem["pc4"] if exmem["wb_sel"] == "PC4" else exmem["alu"]

        def fwd(rs, regval):
            if exmem["reg_write"] and exmem["rd"] != 0 and exmem["rd"] == rs: return exmem_fwd
            if memwb["reg_write"] and memwb["rd"] != 0 and memwb["rd"] == rs: return wb_data
            return regval
        c = idex["c"]
        fa, fb = fwd(idex["rs1"], idex["rd1"]), fwd(idex["rs2"], idex["rd2"])
        a = {"PC": idex["pc"], "ZERO": 0}.get(c["a_src"], fa)
        b = idex["imm"] if c["b_imm"] else fb
        alu_res = alu(a, b, c["alu"])
        f3 = idex["f3"]
        cond = {0: fa == fb, 1: fa != fb, 4: s32(fa) < s32(fb), 5: s32(fa) >= s32(fb),
                6: fa < fb, 7: fa >= fb}.get(f3, False)
        pc_src = (c["branch"] and cond) or c["jump"] or c["jalr"]
        target = ((fa + idex["imm"]) & M32 & ~1) if c["jalr"] else (idex["pc"] + idex["imm"]) & M32

        # ---------- MEM ----------
        mem_rdata = self.dmem_read(exmem["alu"], exmem["f3"])

        # ---------- hazard unit ----------
        load_use = c["mem_read"] and idex["rd"] != 0 and idex["rd"] in (rs1_id, rs2_id)
        stall = load_use and not pc_src
        bubble = load_use or pc_src
        self.stalls += int(stall)
        self.flushes += int(bool(pc_src))

        # ================= clock edge =================
        if memwb["reg_write"] and memwb["rd"] != 0:
            self.regs[memwb["rd"]] = wb_data
        if exmem["mem_write"]:
            self.dmem_write(exmem["alu"], exmem["store"], exmem["f3"])
        done = exmem["mem_write"] and exmem["alu"] == 4 and exmem["store"] == 1

        self.memwb = dict(reg_write=exmem["reg_write"], rd=exmem["rd"], wb_sel=exmem["wb_sel"],
                          alu=exmem["alu"], mem=mem_rdata, pc4=exmem["pc4"], valid=exmem["valid"])
        self.exmem = dict(reg_write=c["reg_write"], mem_read=c["mem_read"], mem_write=c["mem_write"],
                          rd=idex["rd"], wb_sel=c["wb_sel"], alu=alu_res, pc4=(idex["pc"] + 4) & M32,
                          store=fb, f3=f3, valid=idex["valid"])
        if bubble:
            self.idex = dict(BUBBLE_IDEX)
        else:
            self.idex = dict(c=ctrl_id, pc=ifid["pc"], rd1=rf(rs1_id), rd2=rf(rs2_id),
                             imm=imm_gen(ins), rs1=rs1_id, rs2=rs2_id, rd=rd_id, f3=f3_id,
                             valid=ifid["valid"])
        if pc_src:
            self.ifid = dict(pc=0, instr=NOP, valid=0)
        elif not stall:
            self.ifid = dict(pc=self.pc, instr=self.imem[(self.pc >> 2) % 4096], valid=1)
        if not stall:
            self.pc = target if pc_src else (self.pc + 4) & M32
        self.cycles += 1
        return done


def main():
    prog = read_hex(sys.argv[1] if len(sys.argv) > 1 else "program.hex")
    data = read_hex(sys.argv[2] if len(sys.argv) > 2 else "image.hex")
    out = sys.argv[3] if len(sys.argv) > 3 else "output.hex"
    p = Pipeline(prog, data)
    n = data[0]
    while not p.step():
        if p.cycles > 50_000_000:
            sys.exit("timeout")
    with open(out, "w") as f:
        for v in p.dmem[64 + n: 64 + 2 * n]:
            f.write(f"{v:08x}\n")
    print(f"pixels={n}  cycles={p.cycles}  instructions={p.instret}  "
          f"CPI={p.cycles / p.instret:.3f}  load-use stalls={p.stalls}  taken-branch flushes={p.flushes}")
    print(f"Output written to {out}")


if __name__ == "__main__":
    main()

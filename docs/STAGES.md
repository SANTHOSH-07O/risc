# Which RTL file is which pipeline stage

A common expectation is five files named `if.v`, `id.v`, `ex.v`, `mem.v`, `wb.v`.
This design is not built that way, and the reason matters.

**All five stages live inside one file: `rtl/riscv_core.v`.** The other RTL files
are *components* that one or more stages use — an ALU is not a stage, it is a
block of combinational logic that the EX stage drives.

This is how real pipelined cores are written. The stages are not independent
blocks that could be instantiated separately: they are separated by **pipeline
registers**, and every stage reads signals that belong to other stages
(forwarding paths, the branch target, the stall signal). Splitting them into five
modules means routing dozens of wires back and forth through the hierarchy for no
gain. Keeping the datapath in one file and factoring out the reusable logic is the
standard arrangement.

---

## The map

`rtl/riscv_core.v` is 242 lines, divided by banner comments:

| Stage | Lines in `riscv_core.v` | Components it instantiates |
|---|---|---|
| **IF** — Instruction Fetch | 37 – 50 | drives `imem.v` (instantiated up in `riscv_soc.v`) |
| *IF/ID pipeline register* | 51 – 66 | — |
| **ID** — Instruction Decode | 67 – 100 | `control_unit.v`, `regfile.v`, `imm_gen.v` |
| *ID/EX pipeline register* | 101 – 133 | — |
| **EX** — Execute | 134 – 180 | `alu.v`, `forwarding_unit.v` |
| *EX/MEM pipeline register* | 181 – 200 | — |
| **MEM** — Memory Access | 201 – 208 | drives `dmem.v` (instantiated in `riscv_soc.v`) |
| *MEM/WB pipeline register* | 209 – 226 | — |
| **WB** — Write Back | 227 – 233 | — (writes back into `regfile.v`) |
| Hazard control | 234 – 241 | `hazard_unit.v` |

Open `rtl/riscv_core.v` and search for `=====` — each banner marks a boundary.

---

## Every file, and where it belongs

| File | Stage it serves | What it does |
|---|---|---|
| `riscv_core.v` | **all five** | The pipeline itself: the five stages, the four pipeline registers, the forwarding muxes |
| `imem.v` | IF | Instruction memory. Async read, so the fetched word is back in the same cycle |
| `control_unit.v` | ID | Decodes the opcode into control signals, and funct3/funct7 into an ALU operation |
| `regfile.v` | ID (read) + WB (write) | 32 registers. Read in ID, written in WB — one module spanning two stages |
| `imm_gen.v` | ID | Builds the immediate for all five instruction formats (I, S, B, U, J) |
| `alu.v` | EX | Add, sub, shifts, comparisons, logic |
| `forwarding_unit.v` | EX | Decides whether each ALU operand comes from the register file, EX/MEM, or MEM/WB |
| `dmem.v` | MEM | Data memory. Byte, halfword and word access for the load/store instructions |
| `hazard_unit.v` | spans IF, ID, EX | Produces `stall`, `idex_bubble` and `ifid_flush` — it has to see several stages at once, which is exactly why it cannot live inside any one of them |
| `riscv_defs.vh` | — | Shared constants: opcodes, ALU codes, mux selects |
| `riscv_soc.v` | — | Top level. Wires `riscv_core` to `imem` and `dmem` |

Note the two entries that span stages. `regfile.v` is read in ID and written in
WB. `hazard_unit.v` watches ID/EX while controlling IF and ID. Neither fits in a
single box — which is the practical reason a strict five-file split does not work.

---

## The four pipeline registers

These are what make it a pipeline rather than a single-cycle CPU. Each is a block
of flip-flops holding everything the next stage needs:

```
 IF  │ IF/ID │  ID  │ ID/EX │  EX  │ EX/MEM │ MEM │ MEM/WB │  WB
     └───────┘      └───────┘      └────────┘     └────────┘
```

In `riscv_core.v` the registers are named by what they hold: `ifid_pc`,
`ifid_instr`, `idex_rs1_data`, `idex_alu_ctrl`, `exmem_alu`, `memwb_rd`, and so
on. The prefix tells you which register a signal lives in, so you can read any
line and know which stage you are looking at.

Three control signals act on these registers:

| Signal | Effect | Raised when |
|---|---|---|
| `stall` | PC and IF/ID hold their values | load-use hazard |
| `idex_bubble` | ID/EX control signals forced to zero (a NOP enters EX) | load-use hazard |
| `ifid_flush` | IF/ID turned into a NOP | branch or jump taken |

---

## Pointing at this in a viva

If asked *"where is the EX stage?"* — `rtl/riscv_core.v`, line 134, under the
banner `3. EX - Execute`. The ALU it uses is `rtl/alu.v`.

If asked *"why isn't each stage its own module?"* — because the stages are
separated by registers rather than by interfaces, and the forwarding paths,
branch target and hazard signals all cross stage boundaries. Five modules would
mean passing those signals up and down the hierarchy to build the identical
circuit.

If asked to *show* the pipeline running, open the waveform and add `pc`,
`ifid_instr`, `alu_result_ex`, `exmem_alu` and `wb_data`. One instruction's
value appears in each in turn, one cycle apart — that is the pipeline, visible.

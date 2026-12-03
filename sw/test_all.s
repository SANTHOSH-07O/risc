# test_all.s - exercises every RV32I instruction class and every hazard path.
# Run with sim/selftest.py (compares pipeline vs. reference ISS) or on the RTL.
    addi  x1, x0, 5
    addi  x2, x1, 7          # EX/MEM forward  -> 12
    add   x3, x1, x2         # EX/MEM + MEM/WB forward -> 17
    sub   x4, x1, x2         # -7
    sll   x5, x2, x1         # 12<<5 = 384
    slt   x6, x4, x1         # 1
    sltu  x7, x4, x1         # 0 (unsigned -7 is huge)
    xor   x8, x2, x3
    srl   x9, x4, x1
    sra   x10, x4, x1
    or    x11, x1, x2
    and   x12, x2, x3
    slti  x13, x4, -1        # 1
    sltiu x14, x1, 6         # 1
    xori  x15, x1, -1
    ori   x16, x1, 0x70
    andi  x17, x3, 0x0F
    slli  x18, x1, 3
    srli  x19, x4, 28
    srai  x20, x4, 1
    lui   x21, 0x12345
    auipc x22, 1
    # ---- memory: word / half / byte ----
    addi  x23, x0, 0x200
    sw    x4, 0(x23)
    lw    x24, 0(x23)
    addi  x24, x24, 1        # load-use stall -> -6
    sb    x1, 5(x23)
    sh    x2, 10(x23)
    lb    x25, 0(x23)        # 0xF9 sign-extended -> -7
    lbu   x26, 0(x23)        # 249
    lh    x27, 2(x23)        # 0xFFFF -> -1
    lhu   x28, 2(x23)        # 65535
    lw    x29, 4(x23)        # 0x00000500
    lw    x30, 8(x23)        # 0x000C0000
    sw    x30, 12(x23)       # store-data forward from a load (stall)
    # ---- branches (taken and not taken) ----
    addi  x31, x0, 0
    beq   x1, x2, bad
    bne   x1, x2, t1
    jal   x0, bad
t1: blt   x4, x1, t2
    jal   x0, bad
t2: bge   x1, x4, t3
    jal   x0, bad
t3: bltu  x1, x4, t4
    jal   x0, bad
t4: bgeu  x4, x1, t5
    jal   x0, bad
t5: addi  x31, x31, 1
    # ---- JAL / JALR call-return, link forwarding ----
    jal   x1, func
    addi  x31, x31, 100      # executed after return
    jal   x0, end
func:
    addi  x31, x31, 10
    jalr  x0, 0(x1)          # return (uses link from JAL, forwarded)
bad:
    addi  x31, x0, -1
end:
    sw    x31, 16(x23)
    addi  x2, x0, 1
    sw    x2, 4(x0)          # DONE
halt:
    jal   x0, halt

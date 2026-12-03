# grayscale.s - RGB -> grayscale on RV32I (no multiply instruction needed)
#
#   Y = (77*R + 150*G + 29*B) >> 8        (ITU-R BT.601 weights x 256)
#
#   77  = 64 + 8 + 4 + 1
#   150 = 128 + 16 + 4 + 2
#   29  = 16 + 8 + 4 + 1          -> all done with shifts and adds
#
# Data memory map (filled by img2hex.py):
#   0x000 : N (pixel count)        0x004 : DONE flag
#   0x100 : N input words 0x00RRGGBB, followed directly by N output words 0x000000YY
#
# Registers:
#   x1 = pixels left   x2 = input pointer   x3 = output pointer
#   x6 = pixel   x7 = R   x8 = G   x9 = B   x10 = sum   x11 = temp

_start:
    lw    x1, 0(x0)          # N
    addi  x2, x0, 0x100      # input base
    slli  x5, x1, 2          # 4*N
    add   x3, x2, x5         # output base = input base + 4*N
    beq   x1, x0, done

loop:
    lw    x6, 0(x2)          # x6 = 0x00RRGGBB   (load-use stall on next line)
    srli  x7, x6, 16
    andi  x7, x7, 0xFF       # R
    srli  x8, x6, 8
    andi  x8, x8, 0xFF       # G
    andi  x9, x6, 0xFF       # B

    # ---- 77*R ----
    slli  x10, x7, 6
    slli  x11, x7, 3
    add   x10, x10, x11
    slli  x11, x7, 2
    add   x10, x10, x11
    add   x10, x10, x7

    # ---- + 150*G ----
    slli  x11, x8, 7
    add   x10, x10, x11
    slli  x11, x8, 4
    add   x10, x10, x11
    slli  x11, x8, 2
    add   x10, x10, x11
    slli  x11, x8, 1
    add   x10, x10, x11

    # ---- + 29*B ----
    slli  x11, x9, 4
    add   x10, x10, x11
    slli  x11, x9, 3
    add   x10, x10, x11
    slli  x11, x9, 2
    add   x10, x10, x11
    add   x10, x10, x9

    srli  x10, x10, 8        # Y = sum >> 8   (0..255)
    sw    x10, 0(x3)         # store gray pixel

    addi  x2, x2, 4
    addi  x3, x3, 4
    addi  x1, x1, -1
    bne   x1, x0, loop

done:
    addi  x12, x0, 1
    sw    x12, 4(x0)         # DONE flag -> testbench stops simulation
halt:
    jal   x0, halt           # spin forever

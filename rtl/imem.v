// imem.v - instruction memory (ROM), word-organised, asynchronous read.
// Loaded from a hex file (one 32-bit word per line) produced by the assembler.

`timescale 1ns/1ps
module imem #(
    parameter DEPTH     = 4096,              // words (16 KB)
    parameter INIT_FILE = "program.hex"
)(
    input  wire [31:0] addr,                 // byte address (PC)
    output wire [31:0] instr
);
    localparam AW = $clog2(DEPTH);
    reg [31:0] mem [0:DEPTH-1];
    integer i;

    initial begin
        for (i = 0; i < DEPTH; i = i + 1) mem[i] = 32'h00000013; // fill with NOPs
        $readmemh(INIT_FILE, mem);
    end

    assign instr = mem[addr[AW+1:2]];
endmodule

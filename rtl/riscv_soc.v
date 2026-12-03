// riscv_soc.v - top level: core + instruction memory + data memory

`timescale 1ns/1ps

module riscv_soc #(
    parameter IMEM_DEPTH = 4096,
    parameter DMEM_DEPTH = 262144,
    parameter IMEM_FILE  = "program.hex",
    parameter DMEM_FILE  = "image.hex"
)(
    input  wire clk,
    input  wire rst,
    output wire retire
);
    wire [31:0] imem_addr, imem_rdata;
    wire [31:0] dmem_addr, dmem_wdata, dmem_rdata;
    wire        dmem_we;
    wire [2:0]  dmem_funct3;

    riscv_core u_core (
        .clk(clk), .rst(rst),
        .imem_addr(imem_addr), .imem_rdata(imem_rdata),
        .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata), .dmem_we(dmem_we),
        .dmem_funct3(dmem_funct3), .dmem_rdata(dmem_rdata),
        .retire(retire)
    );

    imem #(.DEPTH(IMEM_DEPTH), .INIT_FILE(IMEM_FILE)) u_imem (
        .addr(imem_addr), .instr(imem_rdata)
    );

    dmem #(.DEPTH(DMEM_DEPTH), .INIT_FILE(DMEM_FILE)) u_dmem (
        .clk(clk), .we(dmem_we), .funct3(dmem_funct3),
        .addr(dmem_addr), .wdata(dmem_wdata), .rdata(dmem_rdata)
    );
endmodule

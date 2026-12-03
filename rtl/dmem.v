// dmem.v - data memory, byte-addressed, word-organised.
// Synchronous write, asynchronous read. Supports LB/LH/LW/LBU/LHU and SB/SH/SW.
// The uploaded image is preloaded here from image.hex.
//
// Memory map used by the grayscale program (byte addresses):
//   0x0000_0000 : N  = number of pixels
//   0x0000_0004 : DONE flag (program writes 1 when finished)
//   0x0000_0008 : image width   (info only)
//   0x0000_000C : image height  (info only)
//   0x0000_0100 : input  pixels, one word each, 0x00RRGGBB      (N words)
//   0x100 + 4*N : output pixels, one word each, 0x000000YY      (N words)

`timescale 1ns/1ps
module dmem #(
    parameter DEPTH     = 262144,            // words (1 MB) - enough for 256x256
    parameter INIT_FILE = "image.hex"
)(
    input  wire        clk,
    input  wire        we,
    input  wire [2:0]  funct3,
    input  wire [31:0] addr,
    input  wire [31:0] wdata,
    output reg  [31:0] rdata
);
    localparam AW = $clog2(DEPTH);
    reg [31:0] mem [0:DEPTH-1];
    integer i;

    initial begin
        for (i = 0; i < DEPTH; i = i + 1) mem[i] = 32'd0;
        $readmemh(INIT_FILE, mem);
    end

    wire [AW-1:0] widx = addr[AW+1:2];
    wire [31:0]   word = mem[widx];
    reg  [7:0]    byte_sel;
    reg  [15:0]   half_sel;

    // ---------------- read ----------------
    always @(*) begin
        case (addr[1:0])
            2'd0: byte_sel = word[7:0];
            2'd1: byte_sel = word[15:8];
            2'd2: byte_sel = word[23:16];
            default: byte_sel = word[31:24];
        endcase
        half_sel = addr[1] ? word[31:16] : word[15:0];

        case (funct3)
            3'b000:  rdata = {{24{byte_sel[7]}},  byte_sel};   // LB
            3'b001:  rdata = {{16{half_sel[15]}}, half_sel};   // LH
            3'b100:  rdata = {24'd0, byte_sel};                // LBU
            3'b101:  rdata = {16'd0, half_sel};                // LHU
            default: rdata = word;                             // LW
        endcase
    end

    // ---------------- write ----------------
    always @(posedge clk) begin
        if (we) begin
            case (funct3)
                3'b000: begin // SB
                    case (addr[1:0])
                        2'd0: mem[widx][7:0]   <= wdata[7:0];
                        2'd1: mem[widx][15:8]  <= wdata[7:0];
                        2'd2: mem[widx][23:16] <= wdata[7:0];
                        default: mem[widx][31:24] <= wdata[7:0];
                    endcase
                end
                3'b001: begin // SH
                    if (addr[1]) mem[widx][31:16] <= wdata[15:0];
                    else         mem[widx][15:0]  <= wdata[15:0];
                end
                default: mem[widx] <= wdata; // SW
            endcase
        end
    end
endmodule

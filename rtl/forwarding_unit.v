// forwarding_unit.v - resolves RAW data hazards by bypassing results
// from EX/MEM and MEM/WB back into the EX stage.
//   2'b00 : use value read from the register file (ID/EX)
//   2'b10 : forward from EX/MEM  (instruction 1 ahead)
//   2'b01 : forward from MEM/WB  (instruction 2 ahead)

`timescale 1ns/1ps
module forwarding_unit (
    input  wire [4:0] idex_rs1,
    input  wire [4:0] idex_rs2,
    input  wire       exmem_reg_write,
    input  wire [4:0] exmem_rd,
    input  wire       memwb_reg_write,
    input  wire [4:0] memwb_rd,
    output reg  [1:0] forward_a,
    output reg  [1:0] forward_b
);
    always @(*) begin
        // operand A
        if (exmem_reg_write && (exmem_rd != 5'd0) && (exmem_rd == idex_rs1))
            forward_a = 2'b10;
        else if (memwb_reg_write && (memwb_rd != 5'd0) && (memwb_rd == idex_rs1))
            forward_a = 2'b01;
        else
            forward_a = 2'b00;

        // operand B
        if (exmem_reg_write && (exmem_rd != 5'd0) && (exmem_rd == idex_rs2))
            forward_b = 2'b10;
        else if (memwb_reg_write && (memwb_rd != 5'd0) && (memwb_rd == idex_rs2))
            forward_b = 2'b01;
        else
            forward_b = 2'b00;
    end
endmodule

// control_unit.v - main decoder + ALU decoder (used in the ID stage)

`timescale 1ns/1ps
`include "riscv_defs.vh"

module control_unit (
    input  wire [6:0] opcode,
    input  wire [2:0] funct3,
    input  wire       funct7_b5,     // instr[30]
    output reg        reg_write,
    output reg        mem_read,
    output reg        mem_write,
    output reg  [1:0] wb_sel,
    output reg  [1:0] alu_src_a,
    output reg        alu_src_b,     // 0 = rs2, 1 = immediate
    output reg        branch,
    output reg        jump,          // JAL
    output reg        jalr,          // JALR
    output reg  [3:0] alu_ctrl
);
    // ---------- main decoder ----------
    always @(*) begin
        reg_write = 1'b0; mem_read = 1'b0; mem_write = 1'b0;
        wb_sel    = `WB_ALU; alu_src_a = `A_RS1; alu_src_b = 1'b0;
        branch    = 1'b0; jump = 1'b0; jalr = 1'b0;

        case (opcode)
            `OP_R     : begin reg_write = 1'b1; end
            `OP_I_ALU : begin reg_write = 1'b1; alu_src_b = 1'b1; end
            `OP_LOAD  : begin reg_write = 1'b1; alu_src_b = 1'b1;
                              mem_read  = 1'b1; wb_sel = `WB_MEM; end
            `OP_STORE : begin mem_write = 1'b1; alu_src_b = 1'b1; end
            `OP_BRANCH: begin branch    = 1'b1; end
            `OP_JAL   : begin reg_write = 1'b1; jump = 1'b1; wb_sel = `WB_PC4; end
            `OP_JALR  : begin reg_write = 1'b1; jalr = 1'b1; wb_sel = `WB_PC4;
                              alu_src_b = 1'b1; end
            `OP_LUI   : begin reg_write = 1'b1; alu_src_a = `A_ZERO; alu_src_b = 1'b1; end
            `OP_AUIPC : begin reg_write = 1'b1; alu_src_a = `A_PC;   alu_src_b = 1'b1; end
            default   : ; // FENCE / ECALL / unknown -> behaves as NOP
        endcase
    end

    // ---------- ALU decoder ----------
    always @(*) begin
        case (opcode)
            `OP_R, `OP_I_ALU: begin
                case (funct3)
                    3'b000: alu_ctrl = (opcode == `OP_R && funct7_b5) ? `ALU_SUB : `ALU_ADD;
                    3'b001: alu_ctrl = `ALU_SLL;
                    3'b010: alu_ctrl = `ALU_SLT;
                    3'b011: alu_ctrl = `ALU_SLTU;
                    3'b100: alu_ctrl = `ALU_XOR;
                    3'b101: alu_ctrl = funct7_b5 ? `ALU_SRA : `ALU_SRL;
                    3'b110: alu_ctrl = `ALU_OR;
                    default:alu_ctrl = `ALU_AND;   // 3'b111
                endcase
            end
            `OP_LUI : alu_ctrl = `ALU_PASSB;
            default : alu_ctrl = `ALU_ADD;  // loads, stores, AUIPC, JALR address
        endcase
    end
endmodule

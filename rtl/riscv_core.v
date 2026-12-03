// riscv_core.v - 32-bit RISC-V (RV32I) 5-stage pipelined processor
//
//   IF  -> ID  -> EX  -> MEM -> WB
//
//   * Full forwarding (EX/MEM -> EX, MEM/WB -> EX) + regfile write-through
//   * Load-use hazard: 1-cycle stall
//   * Branches / JAL / JALR resolved in EX: 2-cycle flush when taken
//     (static predict-not-taken)

`timescale 1ns/1ps
`include "riscv_defs.vh"

module riscv_core (
    input  wire        clk,
    input  wire        rst,
    // instruction memory
    output wire [31:0] imem_addr,
    input  wire [31:0] imem_rdata,
    // data memory
    output wire [31:0] dmem_addr,
    output wire [31:0] dmem_wdata,
    output wire        dmem_we,
    output wire [2:0]  dmem_funct3,
    input  wire [31:0] dmem_rdata,
    // debug
    output wire        retire          // 1 when an instruction completes WB
);
    // =====================================================================
    // Hazard / forwarding wires (declared early, driven later)
    // =====================================================================
    wire        stall, idex_bubble, ifid_flush;
    wire        pc_src_ex;
    wire [31:0] target_ex;
    wire [1:0]  forward_a, forward_b;
    wire [31:0] wb_data;

    // =====================================================================
    // 1. IF - Instruction Fetch
    // =====================================================================
    reg  [31:0] pc;
    wire [31:0] pc_plus4_if = pc + 32'd4;
    wire [31:0] pc_next     = pc_src_ex ? target_ex : pc_plus4_if;

    always @(posedge clk) begin
        if (rst)        pc <= 32'd0;
        else if (!stall) pc <= pc_next;
    end

    assign imem_addr = pc;

    // ---------------- IF/ID pipeline register ----------------
    reg [31:0] ifid_pc, ifid_instr;
    reg        ifid_valid;

    always @(posedge clk) begin
        if (rst || ifid_flush) begin
            ifid_pc    <= 32'd0;
            ifid_instr <= `NOP_INSTR;
            ifid_valid <= 1'b0;
        end else if (!stall) begin
            ifid_pc    <= pc;
            ifid_instr <= imem_rdata;
            ifid_valid <= 1'b1;
        end
    end

    // =====================================================================
    // 2. ID - Instruction Decode / Register Read
    // =====================================================================
    wire [6:0] opcode_id = ifid_instr[6:0];
    wire [4:0] rd_id     = ifid_instr[11:7];
    wire [2:0] funct3_id = ifid_instr[14:12];
    wire [4:0] rs1_id    = ifid_instr[19:15];
    wire [4:0] rs2_id    = ifid_instr[24:20];
    wire       f7b5_id   = ifid_instr[30];

    wire        reg_write_id, mem_read_id, mem_write_id, alu_src_b_id;
    wire        branch_id, jump_id, jalr_id;
    wire [1:0]  wb_sel_id, alu_src_a_id;
    wire [3:0]  alu_ctrl_id;
    wire [31:0] imm_id, rd1_id, rd2_id;

    // write-back signals (from MEM/WB, declared below)
    reg        memwb_reg_write;
    reg [4:0]  memwb_rd;

    control_unit u_ctrl (
        .opcode(opcode_id), .funct3(funct3_id), .funct7_b5(f7b5_id),
        .reg_write(reg_write_id), .mem_read(mem_read_id), .mem_write(mem_write_id),
        .wb_sel(wb_sel_id), .alu_src_a(alu_src_a_id), .alu_src_b(alu_src_b_id),
        .branch(branch_id), .jump(jump_id), .jalr(jalr_id), .alu_ctrl(alu_ctrl_id)
    );

    regfile u_rf (
        .clk(clk), .we(memwb_reg_write), .rs1(rs1_id), .rs2(rs2_id),
        .rd(memwb_rd), .wd(wb_data), .rd1(rd1_id), .rd2(rd2_id)
    );

    imm_gen u_imm (.instr(ifid_instr), .imm(imm_id));

    // ---------------- ID/EX pipeline register ----------------
    reg [31:0] idex_pc, idex_rd1, idex_rd2, idex_imm;
    reg [4:0]  idex_rs1, idex_rs2, idex_rd;
    reg [2:0]  idex_funct3;
    reg        idex_reg_write, idex_mem_read, idex_mem_write, idex_alu_src_b;
    reg        idex_branch, idex_jump, idex_jalr, idex_valid;
    reg [1:0]  idex_wb_sel, idex_alu_src_a;
    reg [3:0]  idex_alu_ctrl;

    always @(posedge clk) begin
        if (rst || idex_bubble) begin
            // bubble: keep datapath fields harmless, kill all side effects
            idex_reg_write <= 1'b0; idex_mem_read <= 1'b0; idex_mem_write <= 1'b0;
            idex_branch    <= 1'b0; idex_jump     <= 1'b0; idex_jalr      <= 1'b0;
            idex_valid     <= 1'b0;
            idex_rd        <= 5'd0; idex_rs1      <= 5'd0; idex_rs2       <= 5'd0;
            idex_wb_sel    <= `WB_ALU; idex_alu_src_a <= `A_RS1; idex_alu_src_b <= 1'b0;
            idex_alu_ctrl  <= `ALU_ADD; idex_funct3 <= 3'd0;
            idex_pc <= 32'd0; idex_rd1 <= 32'd0; idex_rd2 <= 32'd0; idex_imm <= 32'd0;
        end else begin
            idex_reg_write <= reg_write_id; idex_mem_read <= mem_read_id;
            idex_mem_write <= mem_write_id; idex_branch   <= branch_id;
            idex_jump      <= jump_id;      idex_jalr     <= jalr_id;
            idex_valid     <= ifid_valid;
            idex_rd        <= rd_id;  idex_rs1 <= rs1_id; idex_rs2 <= rs2_id;
            idex_wb_sel    <= wb_sel_id; idex_alu_src_a <= alu_src_a_id;
            idex_alu_src_b <= alu_src_b_id; idex_alu_ctrl <= alu_ctrl_id;
            idex_funct3    <= funct3_id;
            idex_pc  <= ifid_pc;  idex_rd1 <= rd1_id;
            idex_rd2 <= rd2_id;   idex_imm <= imm_id;
        end
    end

    // =====================================================================
    // 3. EX - Execute (ALU, branch compare, target address)
    // =====================================================================
    reg [31:0] exmem_alu, exmem_pc4;
    reg [1:0]  exmem_wb_sel;
    reg        exmem_reg_write;
    reg [4:0]  exmem_rd;
    // value that EX/MEM can forward (JAL/JALR forward their link address)
    wire [31:0] exmem_fwd = (exmem_wb_sel == `WB_PC4) ? exmem_pc4 : exmem_alu;

    wire [31:0] fwd_a = (forward_a == 2'b10) ? exmem_fwd :
                        (forward_a == 2'b01) ? wb_data   : idex_rd1;
    wire [31:0] fwd_b = (forward_b == 2'b10) ? exmem_fwd :
                        (forward_b == 2'b01) ? wb_data   : idex_rd2;

    wire [31:0] alu_a = (idex_alu_src_a == `A_PC)   ? idex_pc :
                        (idex_alu_src_a == `A_ZERO) ? 32'd0   : fwd_a;
    wire [31:0] alu_b = idex_alu_src_b ? idex_imm : fwd_b;
    wire [31:0] alu_result_ex;

    alu u_alu (.a(alu_a), .b(alu_b), .alu_ctrl(idex_alu_ctrl), .result(alu_result_ex));

    forwarding_unit u_fwd (
        .idex_rs1(idex_rs1), .idex_rs2(idex_rs2),
        .exmem_reg_write(exmem_reg_write), .exmem_rd(exmem_rd),
        .memwb_reg_write(memwb_reg_write), .memwb_rd(memwb_rd),
        .forward_a(forward_a), .forward_b(forward_b)
    );

    // branch comparator
    reg br_cond;
    always @(*) begin
        case (idex_funct3)
            3'b000:  br_cond = (fwd_a == fwd_b);                    // BEQ
            3'b001:  br_cond = (fwd_a != fwd_b);                    // BNE
            3'b100:  br_cond = ($signed(fwd_a) <  $signed(fwd_b));  // BLT
            3'b101:  br_cond = ($signed(fwd_a) >= $signed(fwd_b));  // BGE
            3'b110:  br_cond = (fwd_a <  fwd_b);                    // BLTU
            3'b111:  br_cond = (fwd_a >= fwd_b);                    // BGEU
            default: br_cond = 1'b0;
        endcase
    end

    assign pc_src_ex = (idex_branch && br_cond) || idex_jump || idex_jalr;
    assign target_ex = idex_jalr ? ((fwd_a + idex_imm) & 32'hFFFF_FFFE)
                                 : (idex_pc + idex_imm);

    // ---------------- EX/MEM pipeline register ----------------
    reg [31:0] exmem_store;
    reg [2:0]  exmem_funct3;
    reg        exmem_mem_read, exmem_mem_write, exmem_valid;

    always @(posedge clk) begin
        if (rst) begin
            exmem_reg_write <= 1'b0; exmem_mem_read <= 1'b0; exmem_mem_write <= 1'b0;
            exmem_valid <= 1'b0; exmem_rd <= 5'd0; exmem_wb_sel <= `WB_ALU;
            exmem_alu <= 32'd0; exmem_pc4 <= 32'd0; exmem_store <= 32'd0;
            exmem_funct3 <= 3'd0;
        end else begin
            exmem_reg_write <= idex_reg_write; exmem_mem_read  <= idex_mem_read;
            exmem_mem_write <= idex_mem_write; exmem_valid     <= idex_valid;
            exmem_rd        <= idex_rd;        exmem_wb_sel    <= idex_wb_sel;
            exmem_alu       <= alu_result_ex;  exmem_pc4       <= idex_pc + 32'd4;
            exmem_store     <= fwd_b;          exmem_funct3    <= idex_funct3;
        end
    end

    // =====================================================================
    // 4. MEM - Data memory access
    // =====================================================================
    assign dmem_addr   = exmem_alu;
    assign dmem_wdata  = exmem_store;
    assign dmem_we     = exmem_mem_write;
    assign dmem_funct3 = exmem_funct3;

    // ---------------- MEM/WB pipeline register ----------------
    reg [31:0] memwb_alu, memwb_mem, memwb_pc4;
    reg [1:0]  memwb_wb_sel;
    reg        memwb_valid;

    always @(posedge clk) begin
        if (rst) begin
            memwb_reg_write <= 1'b0; memwb_rd <= 5'd0; memwb_wb_sel <= `WB_ALU;
            memwb_alu <= 32'd0; memwb_mem <= 32'd0; memwb_pc4 <= 32'd0;
            memwb_valid <= 1'b0;
        end else begin
            memwb_reg_write <= exmem_reg_write; memwb_rd  <= exmem_rd;
            memwb_wb_sel    <= exmem_wb_sel;    memwb_alu <= exmem_alu;
            memwb_mem       <= dmem_rdata;      memwb_pc4 <= exmem_pc4;
            memwb_valid     <= exmem_valid;
        end
    end

    // =====================================================================
    // 5. WB - Write back
    // =====================================================================
    assign wb_data = (memwb_wb_sel == `WB_MEM) ? memwb_mem :
                     (memwb_wb_sel == `WB_PC4) ? memwb_pc4 : memwb_alu;
    assign retire  = memwb_valid;

    // =====================================================================
    // Hazard unit
    // =====================================================================
    hazard_unit u_haz (
        .idex_mem_read(idex_mem_read), .idex_rd(idex_rd),
        .ifid_rs1(rs1_id), .ifid_rs2(rs2_id), .pc_src(pc_src_ex),
        .stall(stall), .idex_bubble(idex_bubble), .ifid_flush(ifid_flush)
    );
endmodule

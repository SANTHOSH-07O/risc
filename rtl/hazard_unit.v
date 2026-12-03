// hazard_unit.v - load-use stall detection and control-hazard flush
//
// Load-use : a load in EX whose rd is needed by the instruction in ID.
//            -> freeze PC and IF/ID, insert a bubble into ID/EX (1 cycle).
// Control  : branch taken / JAL / JALR resolved in EX (pc_src = 1).
//            -> flush IF/ID and ID/EX (2-cycle penalty).

`timescale 1ns/1ps
module hazard_unit (
    input  wire       idex_mem_read,
    input  wire [4:0] idex_rd,
    input  wire [4:0] ifid_rs1,
    input  wire [4:0] ifid_rs2,
    input  wire       pc_src,          // redirect from EX stage
    output wire       stall,           // hold PC and IF/ID
    output wire       idex_bubble,     // zero control signals in ID/EX
    output wire       ifid_flush       // turn IF/ID into a NOP
);
    wire load_use = idex_mem_read && (idex_rd != 5'd0) &&
                    ((idex_rd == ifid_rs1) || (idex_rd == ifid_rs2));

    // A taken branch in EX has priority: the instruction in ID is wrong-path
    // anyway, so we flush instead of stalling.
    assign stall       = load_use && !pc_src;
    assign idex_bubble = load_use || pc_src;
    assign ifid_flush  = pc_src;
endmodule

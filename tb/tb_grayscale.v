// tb_grayscale.v - testbench: runs the grayscale program on the pipeline
// and dumps the output pixels to output.hex when the program signals DONE.
`timescale 1ns/1ps

// Hex file paths. Defaults are relative to the simulator's working directory.
// Override from the command line / tool settings, e.g.
//   iverilog -DIMEM_HEX="\"/abs/path/program.hex\"" ...
//   Vivado  : set_property verilog_define {IMEM_HEX="/abs/path/program.hex"} ...
// The supplied build_vivado.tcl does this for you.
`ifndef IMEM_HEX
  `define IMEM_HEX "program.hex"
`endif
`ifndef DMEM_HEX
  `define DMEM_HEX "image.hex"
`endif
`ifndef OUT_HEX
  `define OUT_HEX  "output.hex"
`endif

module tb_grayscale;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;                 // 100 MHz clock

    wire retire;

    riscv_soc #(
        .IMEM_FILE(`IMEM_HEX),
        .DMEM_FILE(`DMEM_HEX)
    ) dut (
        .clk(clk), .rst(rst), .retire(retire)
    );

    localparam IN_WORD  = 64;              // 0x100 / 4
    localparam TIMEOUT  = 50_000_000;      // cycles

    integer cycles = 0;
    integer instret = 0;
    integer n;

`ifdef DUMP
    initial begin
        $dumpfile("wave.vcd");
        $dumpvars(0, tb_grayscale);
    end
`endif

    initial begin
        #1;                                // let $readmemh in dmem finish first
        n = dut.u_dmem.mem[0];
        $display("--------------------------------------------------");
        $display(" RV32I 5-stage pipeline : grayscale conversion");
        $display(" pixels = %0d  (%0d x %0d)", n,
                 dut.u_dmem.mem[2], dut.u_dmem.mem[3]);
        $display("--------------------------------------------------");
        repeat (3) @(posedge clk);
        #1 rst = 1'b0;
    end

    always @(posedge clk) begin
        if (!rst) begin
            cycles = cycles + 1;
            if (retire) instret = instret + 1;

            // program stores 1 to address 0x4 when finished
            if (dut.dmem_we && dut.dmem_addr == 32'h4 && dut.dmem_wdata == 32'd1) begin
                n = dut.u_dmem.mem[0];
                $writememh(`OUT_HEX, dut.u_dmem.mem, IN_WORD + n, IN_WORD + 2*n - 1);
                $display(" DONE after %0d cycles, %0d instructions retired", cycles, instret);
                $display(" CPI = %0d.%02d", cycles / instret, (cycles * 100 / instret) % 100);
                $display(" Output written to %0s", `OUT_HEX);
                $finish;
            end

            if (cycles > TIMEOUT) begin
                $display(" ERROR: timeout after %0d cycles", cycles);
                $finish;
            end
        end
    end
endmodule

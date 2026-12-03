################################################################################
# build_vivado.tcl -- one-shot Vivado project setup + behavioral simulation
#                     for the RV32I 5-stage pipeline grayscale demo.
#
# HOW TO RUN
# ----------
#   Option 1 (GUI):     Vivado -> Tools -> Run Tcl Script... -> pick this file
#   Option 2 (console): open Vivado Tcl Console and type
#                           cd <repo>/vivado
#                           source build_vivado.tcl
#   Option 3 (batch):   vivado -mode batch -source build_vivado.tcl
#
# The script finds the repo root from its own location, so it works wherever
# you cloned the repo. No paths to edit.
#
# It expects build/program.hex and build/image.hex to exist. Create them with:
#   cd <repo>/build
#   python ../tools/img2hex.py <your_photo.jpg> image.hex --size 64
#   python ../sw/assembler.py ../sw/grayscale.s program.hex
################################################################################

# ---------------------------------------------------------------- user options
# FPGA part. Irrelevant for simulation -- any installed part works.
set PART        "xc7a35tcpg236-1"
# Project name and where it gets created (default: <repo>/vivado/<name>)
set PROJ_NAME   "riscv_pipeline"
# Set to 0 if you only want the project built, without running the sim.
set RUN_SIM     1
# Simulation runtime. "all" runs until the program calls $finish by itself.
set SIM_TIME    "all"

# ------------------------------------------------------------- locate the repo
# [info script] is this file; the repo root is its parent's parent.
set THIS_DIR  [file normalize [file dirname [info script]]]
set REPO      [file normalize "$THIS_DIR/.."]
set RTL_DIR   "$REPO/rtl"
set TB_DIR    "$REPO/tb"
set BUILD_DIR "$REPO/build"
set PROJ_DIR  "$THIS_DIR/$PROJ_NAME"

puts "================================================================"
puts " RV32I 5-stage pipeline -- Vivado project builder"
puts "================================================================"
puts " repo        : $REPO"
puts " project dir : $PROJ_DIR"
puts " part        : $PART"

# ------------------------------------------------------------- sanity checks
foreach d [list $RTL_DIR $TB_DIR] {
    if {![file isdirectory $d]} {
        error "Missing directory: $d -- is the repo complete?"
    }
}

set IMEM_HEX "$BUILD_DIR/program.hex"
set DMEM_HEX "$BUILD_DIR/image.hex"
set OUT_HEX  "$BUILD_DIR/output.hex"

set missing {}
foreach f [list $IMEM_HEX $DMEM_HEX] {
    if {![file exists $f]} { lappend missing $f }
}
if {[llength $missing] > 0} {
    puts ""
    puts "ERROR: required memory image(s) not found:"
    foreach f $missing { puts "   $f" }
    puts ""
    puts "Generate them first:"
    puts "   cd [file nativename $BUILD_DIR]"
    puts "   python ../tools/img2hex.py <your_photo.jpg> image.hex --size 64"
    puts "   python ../sw/assembler.py ../sw/grayscale.s program.hex"
    puts ""
    error "memory images missing"
}

# Report the image size so you know what you are about to simulate.
# Word 0 of image.hex is the pixel count, written as plain hex.
set fh [open $DMEM_HEX r]
set first_line [string trim [gets $fh]]
close $fh
set npix 0
if {![scan $first_line {%x} npix]} { set npix 0 }
puts " image       : $npix pixels"
if {$npix > 16384} {
    puts ""
    puts " NOTE: $npix pixels is large for xsim and may take many minutes."
    puts "       Consider regenerating image.hex with a smaller --size."
}

# ------------------------------------------------------- create a fresh project
if {[file isdirectory $PROJ_DIR]} {
    puts " removing previous project at $PROJ_DIR"
    catch {close_project}
    file delete -force $PROJ_DIR
}

create_project $PROJ_NAME $PROJ_DIR -part $PART -force
set_property target_language Verilog [current_project]
# Let Vivado work out the hierarchy itself.
set_property source_mgmt_mode All [current_project]

# ------------------------------------------------------------ add design files
set rtl_files [lsort [glob -nocomplain "$RTL_DIR/*.v"]]
if {[llength $rtl_files] == 0} { error "no .v files found in $RTL_DIR" }
add_files -norecurse -fileset sources_1 $rtl_files
puts " added [llength $rtl_files] RTL source files"

# The shared header must be a Global Include so every module can find it.
set vh "$RTL_DIR/riscv_defs.vh"
if {[file exists $vh]} {
    add_files -norecurse -fileset sources_1 $vh
    set_property file_type   "Verilog Header"       [get_files $vh]
    set_property is_global_include true             [get_files $vh]
    puts " riscv_defs.vh set as Global Include"
} else {
    puts " WARNING: $vh not found"
}

# Belt and braces: also put rtl/ on the include path.
set_property include_dirs [list $RTL_DIR] [get_filesets sources_1]
set_property include_dirs [list $RTL_DIR] [get_filesets sim_1]

set_property top riscv_soc [get_filesets sources_1]

# -------------------------------------------------------- add simulation files
set tb "$TB_DIR/tb_grayscale.v"
if {![file exists $tb]} { error "testbench not found: $tb" }
add_files -norecurse -fileset sim_1 $tb
set_property top tb_grayscale [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]
puts " testbench tb_grayscale set as simulation top"

# ------------------------------- hand the hex paths to the testbench as defines
# file normalize already yields forward slashes, including on Windows, so these
# are safe to drop straight into Verilog string literals.
set defs [list \
    "IMEM_HEX=\"$IMEM_HEX\"" \
    "DMEM_HEX=\"$DMEM_HEX\"" \
    "OUT_HEX=\"$OUT_HEX\""  ]
set_property verilog_define $defs [get_filesets sim_1]
puts " hex paths passed as Verilog defines:"
foreach d $defs { puts "   $d" }

# Give the simulator plenty of room and keep all signals visible for debug.
set_property -name {xsim.elaborate.debug_level} -value {all}      -objects [get_filesets sim_1]
set_property -name {xsim.simulate.runtime}      -value $SIM_TIME  -objects [get_filesets sim_1]

update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

puts ""
puts "----------------------------------------------------------------"
puts " project created successfully"
puts "----------------------------------------------------------------"

# ------------------------------------------------------------ run the simulation
if {$RUN_SIM} {
    # Clear any output from a previous run so its presence afterwards is proof
    # that *this* run produced it.
    file delete -force $OUT_HEX

    puts " launching behavioral simulation (runtime: $SIM_TIME) ..."
    puts " the program stops itself when the DONE flag is written."
    puts ""
    launch_simulation

    # launch_simulation honours xsim.simulate.runtime, so the program has
    # normally already hit $finish by now. Only nudge it along if it has not:
    # issuing 'run all' on a finished simulation RESTARTS it, and the program
    # then sits in its halt loop until the 50M-cycle timeout -- minutes wasted
    # for nothing.
    if {![file exists $OUT_HEX]} {
        puts " simulation has not finished yet -- running '$SIM_TIME' ..."
        if {[catch {run $SIM_TIME} e]} {
            puts " (run $SIM_TIME returned: $e)"
        }
    }
    puts ""
    if {[file exists $OUT_HEX]} {
        puts "----------------------------------------------------------------"
        puts " SUCCESS -- output written to:"
        puts "   [file nativename $OUT_HEX]"
        puts ""
        puts " Turn it back into a PNG:"
        puts "   cd [file nativename $BUILD_DIR]"
        puts "   python ../tools/hex2img.py output.hex gray_output.png"
        puts "----------------------------------------------------------------"
    } else {
        puts "----------------------------------------------------------------"
        puts " Simulation ran but $OUT_HEX was not produced."
        puts " Check the Tcl Console above: if 'pixels = 0' then image.hex"
        puts " was not read -- confirm the path in the defines listed above."
        puts "----------------------------------------------------------------"
    }
} else {
    puts " RUN_SIM is 0 -- project built but not simulated."
    puts " Run it with:  launch_simulation"
}

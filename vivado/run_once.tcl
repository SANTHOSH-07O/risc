################################################################################
# run_once.tcl -- re-run the simulation on whatever is currently in
#                 build/image.hex, without rebuilding the project.
#
# build_vivado.tcl creates the project; that takes half a minute and only needs
# doing once. This script reuses it, so each extra image costs only the
# simulation itself. watch.py --engine xsim calls this for every image.
#
#   vivado -mode batch -source run_once.tcl
#
# If the project does not exist yet, this creates it by sourcing
# build_vivado.tcl, so a first run still works with no extra steps.
################################################################################

set THIS_DIR  [file normalize [file dirname [info script]]]
set REPO      [file normalize "$THIS_DIR/.."]
set PROJ_NAME "riscv_pipeline"
set PROJ_DIR  "$THIS_DIR/$PROJ_NAME"
set XPR       "$PROJ_DIR/$PROJ_NAME.xpr"
set OUT_HEX   "$REPO/build/output.hex"

if {![file exists $XPR]} {
    puts " no project yet -- creating it with build_vivado.tcl"
    source "$THIS_DIR/build_vivado.tcl"
    return
}

open_project $XPR

# A simulation left open from a previous run holds the old memory contents.
catch {close_sim}

file delete -force $OUT_HEX

launch_simulation

# launch_simulation honours xsim.simulate.runtime = all, so the program has
# normally hit $finish already. Only push it along if the output is missing --
# running a finished simulation restarts it, and the program then spins in its
# halt loop until the cycle timeout.
if {![file exists $OUT_HEX]} {
    catch {run all}
}

if {[file exists $OUT_HEX]} {
    puts " output written to $OUT_HEX"
} else {
    puts " ERROR: simulation produced no output"
}

close_project

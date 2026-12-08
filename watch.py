#!/usr/bin/env python3
"""
watch.py -- unattended batch grayscale conversion on the RISC-V processor.

Drop images into  inbox/  and the grayscale results appear in  outbox/.
No paths to edit, no commands to retype, nobody has to be sitting there.

    python watch.py

Leave it running. Every few seconds it looks in inbox/ for new images,
runs each one through the processor, writes the result to outbox/ and
moves the original into processed/. Stop it with Ctrl+C.

Engines
-------
    --engine model   (default)  the cycle-accurate Python model of the RTL.
                                A 64x64 image takes about a second.
    --engine xsim               the real Verilog, through Vivado in batch mode.
                                Slower (Vivado startup dominates) but this is
                                your actual hardware design doing the work.

Both produce identical pixels. The model is a faithful cycle-level model of
the same pipeline -- it reports the same cycle count the RTL does.

Examples
--------
    python watch.py                        # default: inbox/ -> outbox/, 64 px
    python watch.py --size 128             # bigger images
    python watch.py --engine xsim          # run the real Verilog each time
    python watch.py --once                 # process what is there, then exit
    python watch.py --inbox D:\\photos      # watch somewhere else
"""
import argparse
import datetime
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
PY = sys.executable


# ----------------------------------------------------------------- utilities
def log(msg):
    stamp = datetime.datetime.now().strftime("%H:%M:%S")
    line = f"[{stamp}] {msg}"
    print(line, flush=True)
    try:
        with open(os.path.join(HERE, "watch.log"), "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def run(cmd, cwd, quiet=True):
    """Run a command. Returns (ok, combined_output)."""
    res = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    if not quiet or res.returncode != 0:
        for ln in res.stdout.splitlines():
            log("    " + ln)
    return res.returncode == 0, res.stdout


def settled(path, checks=3, gap=0.5):
    """True once the file has stopped growing.

    A file copied or downloaded into inbox/ appears before it is complete.
    """
    try:
        last = os.path.getsize(path)
    except OSError:
        return False
    for _ in range(checks):
        time.sleep(gap)
        try:
            now = os.path.getsize(path)
        except OSError:
            return False
        if now != last:
            return False
        last = now
    return last > 0


def complete_image(path):
    """True if the file decodes as a whole image.

    A stable size is not proof that a copy has finished: a slow transfer can
    pause for seconds, and the file then looks settled while still truncated.
    Decoding it is the only real test, so that is the gate -- a file that
    fails here is simply retried on the next pass.
    """
    try:
        from PIL import Image
    except ImportError:
        return True                   # img2hex will report it properly
    try:
        with Image.open(path) as im:
            im.load()
        return True
    except Exception:
        return False


def unique(path):
    """Return a path that does not exist yet, adding _1, _2 ... if needed."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(f"{stem}_{n}{ext}"):
        n += 1
    return f"{stem}_{n}{ext}"


# ------------------------------------------------------------------- engines
def engine_model():
    """Run the cycle-accurate Python model. Returns (ok, stats_line)."""
    ok, out = run([PY, os.path.join(HERE, "sim", "pipeline_model.py"),
                   "program.hex", "image.hex", "output.hex"], cwd=BUILD)
    stats = ""
    for ln in out.splitlines():
        if ln.startswith("pixels="):
            stats = ln.strip()
    return ok, stats


def engine_xsim(vivado):
    """Run the real Verilog through Vivado in batch mode."""
    tcl = os.path.join(HERE, "vivado", "run_once.tcl")
    out_hex = os.path.join(BUILD, "output.hex")
    if os.path.exists(out_hex):
        os.remove(out_hex)
    ok, out = run([vivado, "-mode", "batch", "-notrace", "-nojournal",
                   "-nolog", "-source", tcl],
                  cwd=os.path.join(HERE, "vivado"))
    stats = ""
    for ln in out.splitlines():
        s = ln.strip()
        if s.startswith("DONE after"):
            stats = s
    if not os.path.exists(out_hex):
        return False, stats
    return True, stats


def find_vivado(explicit):
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    found = shutil.which("vivado") or shutil.which("vivado.bat")
    return found


# ------------------------------------------------------------- the real work
def process(img_path, args, engine):
    name = os.path.basename(img_path)
    log(f"-> {name}")

    ok, out = run([PY, os.path.join(HERE, "tools", "img2hex.py"),
                   img_path, "image.hex", "--size", str(args.size)], cwd=BUILD)
    if not ok:
        log(f"   FAILED to read {name} -- is it a real image?")
        return False
    dims = ""
    for ln in out.splitlines():
        if "pixels ->" in ln:
            dims = ln.split(":")[-1].split("->")[0].strip()
    if dims:
        log(f"   {dims}")

    ok, stats = engine()
    if not ok:
        log("   FAILED during simulation")
        return False
    if stats:
        log(f"   {stats}")

    stem = os.path.splitext(name)[0]
    out_png = unique(os.path.join(args.outbox, f"{stem}_gray.png"))
    ok, out = run([PY, os.path.join(HERE, "tools", "hex2img.py"),
                   "output.hex", out_png], cwd=BUILD)
    if not ok:
        log("   FAILED writing the PNG")
        return False

    verdict = "PASS" if "PASS" in out else "MISMATCH"
    log(f"   {verdict} -> {os.path.relpath(out_png, HERE)}")
    return True


def main():
    ap = argparse.ArgumentParser(
        description="Watch a folder and grayscale every image through the "
                    "RISC-V processor.")
    ap.add_argument("--inbox", default=os.path.join(HERE, "inbox"),
                    help="folder to watch (default: ./inbox)")
    ap.add_argument("--outbox", default=os.path.join(HERE, "outbox"),
                    help="where results go (default: ./outbox)")
    ap.add_argument("--size", type=int, default=64,
                    help="scale longest side to this, max 256 (default 64)")
    ap.add_argument("--interval", type=float, default=3.0,
                    help="seconds between checks (default 3)")
    ap.add_argument("--engine", choices=["model", "xsim"], default="model",
                    help="model = Python cycle-accurate model (fast); "
                         "xsim = the real Verilog via Vivado batch")
    ap.add_argument("--vivado", default=None,
                    help="path to vivado.bat if it is not on PATH")
    ap.add_argument("--once", action="store_true",
                    help="process whatever is already there, then exit")
    ap.add_argument("--keep", action="store_true",
                    help="leave originals in inbox instead of moving them")
    args = ap.parse_args()

    args.inbox = os.path.abspath(args.inbox)
    args.outbox = os.path.abspath(args.outbox)
    done_dir = os.path.join(HERE, "processed")
    for d in (args.inbox, args.outbox, BUILD, done_dir):
        os.makedirs(d, exist_ok=True)

    # The program is the same for every image, so assemble it once up front.
    log("assembling sw/grayscale.s")
    ok, _ = run([PY, os.path.join(HERE, "sw", "assembler.py"),
                 os.path.join(HERE, "sw", "grayscale.s"), "program.hex"],
                cwd=BUILD, quiet=False)
    if not ok:
        sys.exit("could not assemble the program")

    if args.engine == "xsim":
        viv = find_vivado(args.vivado)
        if not viv:
            sys.exit("Vivado not found on PATH. Either open a Vivado command "
                     "prompt, or pass --vivado \"C:/Xilinx/Vivado/2025.1/bin/"
                     "vivado.bat\". Or use the default --engine model.")
        log(f"engine: xsim via {viv}")
        engine = lambda: engine_xsim(viv)
    else:
        log("engine: cycle-accurate Python model")
        engine = engine_model

    log(f"watching  {args.inbox}")
    log(f"results   {args.outbox}")
    log(f"size      longest side {args.size} px")
    if not args.once:
        log("Ctrl+C to stop. Drop images into the inbox folder.")

    seen = set()
    pending = {}                      # filename -> how many times it failed to decode
    fail_dir = os.path.join(HERE, "failed")
    MAX_RETRIES = 10
    try:
        while True:
            try:
                entries = sorted(os.listdir(args.inbox))
            except OSError as e:
                log(f"cannot read inbox: {e}")
                entries = []

            work = [f for f in entries
                    if os.path.splitext(f)[1].lower() in IMAGE_EXTS
                    and f not in seen]

            for fname in work:
                path = os.path.join(args.inbox, fname)
                if not os.path.isfile(path) or not settled(path):
                    continue          # still being written; catch it next pass

                if not complete_image(path):
                    # Still arriving, or genuinely corrupt. Retry a few passes
                    # before giving up, so a slow copy is never mistaken for a
                    # bad file.
                    pending[fname] = pending.get(fname, 0) + 1
                    if pending[fname] == 1:
                        log(f"   {fname} is incomplete, waiting for the copy "
                            f"to finish")
                    elif pending[fname] >= MAX_RETRIES:
                        log(f"   {fname} will not decode after "
                            f"{MAX_RETRIES} tries -- moving to failed/")
                        os.makedirs(fail_dir, exist_ok=True)
                        try:
                            shutil.move(path,
                                        unique(os.path.join(fail_dir, fname)))
                        except OSError as e:
                            log(f"   could not move it: {e}")
                        seen.add(fname)
                        pending.pop(fname, None)
                    continue

                pending.pop(fname, None)
                ok = process(path, args, engine)
                seen.add(fname)
                if ok and not args.keep:
                    try:
                        shutil.move(path, unique(os.path.join(done_dir, fname)))
                        seen.discard(fname)
                    except OSError as e:
                        log(f"   could not move the original: {e}")

            if args.once:
                log("done (--once)")
                return
            time.sleep(args.interval)

    except KeyboardInterrupt:
        print()
        log("stopped")


if __name__ == "__main__":
    main()

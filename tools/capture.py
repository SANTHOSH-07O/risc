#!/usr/bin/env python3
"""
capture.py -- grab a frame from the laptop camera as an image source.

    python tools/capture.py                     # save into inbox/ for watch.py
    python tools/capture.py --out photo.jpg     # save somewhere specific
    python tools/capture.py --preview           # show a window, SPACE to shoot

This needs OpenCV:

    python -m pip install opencv-python

IMPORTANT -- what this does and does not change
-----------------------------------------------
This only replaces the *source of the file*. The processor never sees a
camera. The flow is unchanged:

    camera -> a .png on disk -> img2hex.py -> image.hex -> RISC-V -> output.hex

That is the same path an uploaded photo takes. There is no camera interface
in the RTL, no streaming, no frame buffer, no live video: the Verilog reads a
preloaded memory file exactly as before.

If your project specification says "image is uploaded, not captured from a
camera", then this script is outside that specification -- the upload path
(prepare.py or watch.py with a file you chose) is the one that meets it.
Keep this as a convenience for producing test images, or leave it unused.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser(
        description="Capture one frame from the webcam to a file.")
    ap.add_argument("--out", default=None,
                    help="output file (default: inbox/cam_<timestamp>.png)")
    ap.add_argument("--camera", type=int, default=0,
                    help="camera index, try 1 or 2 if 0 is the wrong one")
    ap.add_argument("--warmup", type=int, default=15,
                    help="frames to discard while exposure settles (default 15)")
    ap.add_argument("--preview", action="store_true",
                    help="show a live window; SPACE captures, ESC cancels")
    args = ap.parse_args()

    try:
        import cv2
    except ImportError:
        sys.exit("OpenCV is not installed. Run:\n"
                 "    python -m pip install opencv-python\n\n"
                 "Or skip the camera entirely and just put an image file in "
                 "the inbox folder -- that is the normal path.")

    if args.out is None:
        inbox = os.path.join(REPO, "inbox")
        os.makedirs(inbox, exist_ok=True)
        args.out = os.path.join(inbox,
                                f"cam_{time.strftime('%Y%m%d_%H%M%S')}.png")

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {args.camera}. Is another app using "
                 f"it, or is the privacy shutter closed? Try --camera 1.")

    try:
        frame = None
        if args.preview:
            print("SPACE to capture, ESC to cancel")
            while True:
                ok, f = cap.read()
                if not ok:
                    sys.exit("Lost the camera feed.")
                cv2.imshow("capture - SPACE to shoot, ESC to cancel", f)
                key = cv2.waitKey(1) & 0xFF
                if key == 27:
                    print("cancelled")
                    return
                if key == 32:
                    frame = f
                    break
            cv2.destroyAllWindows()
        else:
            # Early frames are dark while the sensor adjusts, so throw some away.
            for _ in range(args.warmup):
                cap.read()
            ok, frame = cap.read()
            if not ok:
                sys.exit("Camera opened but returned no frame.")

        # Write with imencode so non-ASCII paths work on Windows, where
        # cv2.imwrite silently fails on them.
        ext = os.path.splitext(args.out)[1] or ".png"
        ok, buf = cv2.imencode(ext, frame)
        if not ok:
            sys.exit(f"Could not encode the frame as {ext}")
        with open(args.out, "wb") as fh:
            fh.write(buf.tobytes())

        h, w = frame.shape[:2]
        print(f"captured {w}x{h} -> {args.out}")
        if os.path.basename(os.path.dirname(args.out)) == "inbox":
            print("watch.py will pick it up on its next pass.")
        else:
            print(f"Now run:  python prepare.py {args.out} --size 64")
    finally:
        cap.release()
        if args.preview:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

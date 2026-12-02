#!/usr/bin/env python3
"""
pipeline/vision/anonymize.py: clean CCTV copy of a clip: heads pixelated, nothing else drawn.

The cockpit shows plain camera video and adds the detection layer only while an alert is active.
This writes that plain layer without exposing faces. People are detected on every frame (no tracking,
no events, nothing feeds the rules); each head box is held for a few frames so a missed detection
does not unmask a face for a frame.

  python pipeline/vision/anonymize.py IN.mp4 OUT.mp4 [--width 1280] [--hold 8] [--model yolo26s.pt]
"""
import argparse
import os
import subprocess
import sys
from collections import deque

import cv2

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from detect import open_video, pick_device, pixelate  # noqa: E402


def heads(result, pad=0.06):
    out = []
    for x1, y1, x2, y2 in result.boxes.xyxy.tolist():
        w, h = x2 - x1, y2 - y1
        # same head region as detect.py, a little wider so a held box still covers a moving head
        out.append((int(x1 + (0.18 - pad) * w), int(y1 - pad * h), int(x2 - (0.18 - pad) * w), int(y1 + (0.2 + pad) * h)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--hold", type=int, default=8, help="frames a head box stays pixelated after its last detection")
    ap.add_argument("--model", default="yolo26s.pt")
    ap.add_argument("--conf", type=float, default=0.2)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--device", default="auto")
    a = ap.parse_args()

    from ultralytics import YOLO
    device = pick_device(a.device)
    cap, fps, _, (W, H) = open_video(a.src, a.width)
    os.makedirs(os.path.dirname(os.path.abspath(a.dst)), exist_ok=True)
    writer = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps:.3f}",
         "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", a.dst],
        stdin=subprocess.PIPE)
    model = YOLO(a.model)
    recent = deque(maxlen=max(1, a.hold))
    n = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame.shape[1] != W:
            frame = cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA)
        r = model.predict(frame, classes=[0], conf=a.conf, imgsz=a.imgsz, device=device, verbose=False)[0]
        recent.append(heads(r))
        for boxes in recent:
            for x1, y1, x2, y2 in boxes:
                pixelate(frame, x1, y1, x2, y2)
        writer.stdin.write(frame.tobytes())
        n += 1
    cap.release()
    writer.stdin.close()
    writer.wait()
    print(f"wrote {a.dst}  ({n / fps:.1f}s, {W}x{H}, device {device})")


if __name__ == "__main__":
    main()

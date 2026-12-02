#!/usr/bin/env python3
"""
Stage V: run the vision pipeline (detect.py) on every incident clip in case_study/site_config.json.

  python pipeline/vision/run_incidents.py               # all incidents
  python pipeline/vision/run_incidents.py INC-2         # one incident
  python pipeline/vision/run_incidents.py --snapshot    # grid snapshots with the zone drawn, to check polygons

Writes work/vision/<INC>/{annotated.mp4, vision_events.json, thumbs/}
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import CASE, ROOT, load, vision_dir  # noqa: E402

DETECT = os.path.join(os.path.dirname(__file__), "detect.py")


def main():
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    snapshot = "--snapshot" in sys.argv
    cfg = load(os.path.join(CASE, "site_config.json"))
    v = cfg.get("vision", {})
    for inc in cfg["incidents"]:
        if args and inc["id"] not in args:
            continue
        zone = cfg["zones"][inc["zone"]]
        poly = " ".join(f"{x},{y}" for x, y in inc["zone_polygon"])
        out = vision_dir(inc["id"])
        os.makedirs(out, exist_ok=True)
        clip = os.path.join(ROOT, inc["clip"])
        if snapshot:
            cmd = [sys.executable, DETECT, "snapshot", "--video", clip, "--at", "1", "--zone", poly,
                   "--out", os.path.join(out, "zone_check.jpg")]
        else:
            cmd = [sys.executable, DETECT, "run", "--video", clip, "--zone", poly,
                   "--zone-name", inc["zone"], "--zone-he", zone["label_he"], "--cam", cfg["camera"],
                   "--clock-start", inc["clock_start"], "--model", v.get("model", "yolo26s.pt"),
                   "--imgsz", str(v.get("imgsz", 1280)), "--conf", str(v.get("conf", 0.3)),
                   "--debounce", str(v.get("debounce_s", 0.4)), "--lost-after", str(v.get("lost_after_s", 1.0)),
                   "--out", out]
        print(f"== {inc['id']}  {inc['clip']}  zone={inc['zone']}")
        subprocess.run(cmd, check=True, cwd=ROOT)


if __name__ == "__main__":
    main()

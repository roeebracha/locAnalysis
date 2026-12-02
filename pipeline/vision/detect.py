#!/usr/bin/env python3
"""
pipeline/vision/detect.py: offline vision pass (people detection, tracking, zones, occupancy, face pixelation).

Takes a recorded clip from a FIXED camera, detects and tracks people, and raises events for:
  - a person entering a zone polygon                 (--zone)
  - a person inside a vehicle's danger area          (--vehicle "forklift")
  - a person without a hard hat (zero-shot, optional) (--ppe)
Heads are pixelated. Writes:
  <out>/annotated.mp4       H.264, browser-playable, original audio kept if present
  <out>/vision_events.json  events on the scenario clock (feeds scenario.json "vision")
  <out>/thumbs/*.jpg        annotated frame at each event, for the alert cards

Setup (Mac):
  brew install ffmpeg
  pip install ultralytics lap
  pip install "git+https://github.com/ultralytics/CLIP.git"   # only for --vehicle / --ppe

Workflow:
  # 1) grab a frame with a coordinate grid (only needed for --zone)
  python pipeline/vision/detect.py snapshot --video clip.mp4 --at 2
  # 2) zone case
  python pipeline/vision/detect.py run --video clip.mp4 --zone "820,420 1260,420 1300,1000 760,1000" \
      --zone-name "UNIT 3" --zone-he "יחידה 3" --cam CAM-02 --clock-start 14:04:00
  # 3) pedestrian / forklift case (no zone needed)
  python pipeline/vision/detect.py run --video forklift.mp4 --vehicle forklift --cam CAM-07 --clock-start 09:12:00
  Add --max-seconds 10 for a quick test first.

Clock: --clock-start is the wall-clock time shown at the first frame. Event "t" values are
seconds from --scenario-zero (default 14:00:00), the same clock scenario.json uses.

Licensing note: Ultralytics models (YOLO26, YOLOE) are AGPL-3.0. Fine for a demo;
for a shipped product, buy a commercial license or move to an Apache-2.0 detector (RF-DETR).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from collections import defaultdict, deque

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# BGR colors
BLUE = (255, 169, 90)      # #5AA9FF  person, normal
ORANGE = (61, 138, 255)    # #FF8A3D  person in zone / occupied zone
AMBER = (78, 193, 242)     # #F2C14E  empty zone, vehicle
RED = (77, 77, 255)        # #FF4D4D  PPE violation, person in vehicle danger area
INK = (20, 15, 11)         # #0B0F14

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def load_font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def parse_hms(s):
    parts = [int(p) for p in s.split(":")]
    while len(parts) < 3:
        parts.append(0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def fmt_hms(sec):
    sec = int(round(sec))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def parse_zone(s):
    pts = [tuple(float(v) for v in p.split(",")) for p in s.split()]
    if len(pts) < 3:
        sys.exit("--zone needs at least 3 points: \"x1,y1 x2,y2 x3,y3 ...\"")
    return pts


def zone_to_pixels(pts, w, h):
    # Accept normalized (0..1) or pixel coordinates.
    if all(x <= 1.0 and y <= 1.0 for x, y in pts):
        pts = [(x * w, y * h) for x, y in pts]
    return np.array(pts, dtype=np.int32)


def open_video(path, max_width):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        sys.exit(f"Cannot open video: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if fps <= 0 or fps > 240:
        fps = 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    scale = min(1.0, max_width / float(w)) if max_width else 1.0
    out_w, out_h = int(round(w * scale / 2) * 2), int(round(h * scale / 2) * 2)
    return cap, fps, (w, h), (out_w, out_h)


def resize(frame, size):
    if (frame.shape[1], frame.shape[0]) == size:
        return frame
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA)


def has_audio(path):
    if not shutil.which("ffprobe"):
        return False
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path],
        capture_output=True, text=True,
    )
    return bool(r.stdout.strip())


def pick_device(name):
    if name != "auto":
        return name
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


# ---------------------------------------------------------------- drawing

def blend_poly(frame, poly, color, alpha):
    overlay = frame.copy()
    cv2.fillPoly(overlay, [poly], color)
    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)


def dashed_poly(frame, poly, color, thickness=2):
    pts = list(poly) + [poly[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        a, b = np.array(a, float), np.array(b, float)
        n = max(1, int(np.linalg.norm(b - a) // 14))
        for i in range(0, n, 2):
            p = a + (b - a) * i / n
            q = a + (b - a) * min(i + 1, n) / n
            cv2.line(frame, tuple(p.astype(int)), tuple(q.astype(int)), color, thickness, cv2.LINE_AA)


def draw_zone(frame, poly, occupied):
    color = ORANGE if occupied else AMBER
    blend_poly(frame, poly, color, 0.20 if occupied else 0.10)
    if occupied:
        cv2.polylines(frame, [poly], True, color, 3, cv2.LINE_AA)
    else:
        dashed_poly(frame, poly, color)


def rect_poly(x1, y1, x2, y2):
    return np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.int32)


def pixelate(frame, x1, y1, x2, y2, blocks=7):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 4 or y2 - y1 < 4:
        return
    roi = frame[y1:y2, x1:x2]
    small = cv2.resize(roi, (blocks, blocks), interpolation=cv2.INTER_LINEAR)
    frame[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)


def draw_box(frame, x1, y1, x2, y2, color, s):
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, max(1, int(2 * s)), cv2.LINE_AA)
    L, t = int(min(18 * s, (x2 - x1) / 3, (y2 - y1) / 3)), max(2, int(4 * s))
    for (cx, cy, dx, dy) in [(x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)]:
        cv2.line(frame, (cx, cy), (cx + dx * L, cy), color, t, cv2.LINE_AA)
        cv2.line(frame, (cx, cy), (cx, cy + dy * L), color, t, cv2.LINE_AA)


def draw_trace(frame, pts, color, s):
    pts = list(pts)
    for i in range(1, len(pts)):
        cv2.line(frame, pts[i - 1], pts[i], color, max(1, int(2 * s * i / len(pts)) + 1), cv2.LINE_AA)


class Hud:
    """Text via PIL (anti-aliased TTF); shapes via OpenCV."""

    def __init__(self, h):
        self.s = h / 720.0
        self.f_small = load_font(int(15 * self.s))
        self.f_mid = load_font(int(18 * self.s))
        self.f_big = load_font(int(22 * self.s))

    def pill(self, draw, xy, text, font, fg, bg, pad=None, anchor="lt"):
        pad = pad or int(6 * self.s)
        x, y = xy
        l, t, r, b = draw.textbbox((0, 0), text, font=font)
        w, h = r - l, b - t
        if anchor == "rt":
            x = x - w - 2 * pad
        if anchor == "lb":
            y = y - h - 2 * pad
        draw.rounded_rectangle([x, y, x + w + 2 * pad, y + h + 2 * pad], radius=int(5 * self.s), fill=bg)
        draw.text((x + pad - l, y + pad - t), text, font=font, fill=fg)
        return w + 2 * pad, h + 2 * pad


def rgb(bgr):
    return (bgr[2], bgr[1], bgr[0])


class Debounced:
    """Per-track in/out state with a minimum number of consecutive frames before a change."""

    def __init__(self, frames):
        self.frames = frames
        self.run_in = defaultdict(int)
        self.run_out = defaultdict(int)
        self.active = set()

    def update(self, tid, inside):
        """Returns 'enter', 'exit' or None."""
        if inside:
            self.run_in[tid] += 1
            self.run_out[tid] = 0
            if tid not in self.active and self.run_in[tid] >= self.frames:
                self.active.add(tid)
                return "enter"
        else:
            self.run_out[tid] += 1
            self.run_in[tid] = 0
            if tid in self.active and self.run_out[tid] >= self.frames:
                self.active.discard(tid)
                return "exit"
        return None


# ---------------------------------------------------------------- commands

def cmd_snapshot(a):
    cap, fps, _, size = open_video(a.video, a.max_width)
    cap.set(cv2.CAP_PROP_POS_MSEC, a.at * 1000)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        sys.exit("Could not read a frame at that time.")
    frame = resize(frame, size)
    w, h = size
    step = 100 if w <= 2000 else 200
    for x in range(0, w, step):
        cv2.line(frame, (x, 0), (x, h), (255, 255, 255), 1)
        cv2.putText(frame, str(x), (x + 3, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    for y in range(0, h, step):
        cv2.line(frame, (0, y), (w, y), (255, 255, 255), 1)
        cv2.putText(frame, str(y), (3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    if a.zone:
        draw_zone(frame, zone_to_pixels(parse_zone(a.zone), w, h), True)
    out = a.out or "snapshot.png"
    cv2.imwrite(out, frame)
    print(f"Saved {out}  ({w}x{h}, coordinates match what 'run' uses)")


def cmd_run(a):
    from ultralytics import YOLO

    if not a.zone and not a.vehicle and not a.ppe:
        sys.exit("Give at least one of --zone, --vehicle, --ppe")
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found (Mac: brew install ffmpeg)")
    device = pick_device(a.device)
    cap, fps, _, size = open_video(a.video, a.max_width)
    W, H = size
    poly = zone_to_pixels(parse_zone(a.zone), W, H) if a.zone else None
    clock0 = parse_hms(a.clock_start)
    # Clip that starts before the scenario clock (e.g. a standalone case study): count from the clip start.
    t_offset = max(0, clock0 - parse_hms(a.scenario_zero))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    limit = int(a.max_seconds * fps) if a.max_seconds else total

    os.makedirs(os.path.join(a.out, "thumbs"), exist_ok=True)
    out_mp4 = os.path.join(a.out, "annotated.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{W}x{H}", "-r", f"{fps:.3f}", "-i", "-"]
    keep_audio = not a.no_audio and has_audio(a.video)
    if keep_audio:
        cmd += ["-i", a.video, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", out_mp4]
    writer = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    model = YOLO(a.model)
    vehicle_names = [v.strip() for v in a.vehicle.split(",")] if a.vehicle else []
    ov_names = (["hard hat"] if a.ppe else []) + vehicle_names
    ov = None
    if ov_names:
        from ultralytics import YOLOE
        ov = YOLOE(a.ov_model)
        ov.set_classes(ov_names)

    hud = Hud(H)
    s = hud.s
    debounce = max(1, int(a.debounce * fps))
    zone_state, near_state = Debounced(debounce), Debounced(debounce)
    traces = defaultdict(lambda: deque(maxlen=int(fps * 1.5)))
    helmet_hist = defaultdict(lambda: deque(maxlen=int(fps * 1.0)))
    exposure = defaultdict(int)        # frames inside a vehicle danger area, per track
    prev_vehicle_centers = []
    motion_hist = deque(maxlen=max(3, int(fps * 0.5)))
    flagged_ppe = set()
    events, seen_tracks = [], set()
    banner = None                      # (text, until_frame, color)
    occupancy = []                     # [start_video_t, end_video_t, people_in_zone]
    last_seen, last_foot = {}, {}      # per track: last frame index / foot point it was detected at
    lost_frames = max(1, int(a.lost_after * fps))
    handover_px = 0.08 * W             # a new track starting this close to a just-lost one is the same person
    i = 0

    print(f"Processing {W}x{H} @ {fps:.1f} fps on {device} ... ({limit or '?'} frames)")
    while True:
        ok, frame = cap.read()
        if not ok or (limit and i >= limit):
            break
        frame = resize(frame, size)
        vt = i / fps

        r = model.track(frame, persist=True, tracker="bytetrack.yaml", classes=[0], conf=a.conf,
                        imgsz=a.imgsz, device=device, verbose=False)[0]
        boxes = r.boxes
        xyxy = boxes.xyxy.cpu().numpy().astype(int) if len(boxes) else np.zeros((0, 4), int)
        confs = boxes.conf.cpu().numpy() if len(boxes) else np.zeros(0)
        ids = boxes.id.int().cpu().tolist() if boxes.id is not None else [None] * len(xyxy)

        # --- open-vocabulary pass: hard hats and vehicles
        helmets, vehicles = [], []
        if ov is not None:
            pr = ov.predict(frame, conf=min(a.ppe_conf, a.vehicle_conf), imgsz=a.imgsz, device=device,
                            verbose=False)[0]
            for b, c, cf in zip(pr.boxes.xyxy.cpu().numpy(), pr.boxes.cls.cpu().numpy().astype(int),
                                pr.boxes.conf.cpu().numpy()):
                name = pr.names[c]
                if name == "hard hat" and cf >= a.ppe_conf:
                    helmets.append(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
                elif name in vehicle_names and cf >= a.vehicle_conf:
                    vehicles.append([int(v) for v in b] + [float(cf)])
        # danger area around each vehicle; motion from nearest-centre matching to the previous frame
        danger, centers, moved = [], [], 0.0
        for x1, y1, x2, y2, cf in vehicles:
            # floor-level ellipse around the vehicle footprint (perspective-flattened)
            vw, vh = x2 - x1, y2 - y1
            ax = int(vw / 2 * (1 + a.margin))
            ay = int(max(vh * 0.25, ax * 0.42))
            centre = (int((x1 + x2) / 2), int(y2 - 0.12 * vh))
            danger.append(cv2.ellipse2Poly(centre, (ax, ay), 0, 0, 360, 10).astype(np.int32))
            c = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
            centers.append(c)
            if prev_vehicle_centers:
                moved = max(moved, min(np.linalg.norm(c - p) for p in prev_vehicle_centers))
        prev_vehicle_centers = centers
        motion_hist.append(moved)
        vehicle_moving = bool(vehicles) and bool((sum(motion_hist) / len(motion_hist)) > 1.2 * (W / 1280))

        # --- people: zone, proximity, PPE
        people = []
        for (x1, y1, x2, y2), c, tid in zip(xyxy, confs, ids):
            foot = (int((x1 + x2) / 2), int(y2))
            in_zone = poly is not None and cv2.pointPolygonTest(poly, foot, False) >= 0
            near = any(cv2.pointPolygonTest(d, foot, False) >= 0 for d in danger)
            people.append([x1, y1, x2, y2, float(c), tid, foot, False])
            if tid is None:
                continue
            seen_tracks.add(tid)
            traces[tid].append(foot)
            last_seen[tid], last_foot[tid] = i, foot
            if poly is not None:
                change = zone_state.update(tid, in_zone)
                t_evt = round(vt - (debounce - 1) / fps, 2)
                if change == "enter":
                    # tracker ID switch: a zone track that dropped out a moment ago, right where this one starts
                    prev = [o for o in zone_state.active if o != tid and last_seen.get(o, i) < i
                            and np.hypot(last_foot[o][0] - foot[0], last_foot[o][1] - foot[1]) < handover_px]
                    if prev:
                        for o in prev:
                            zone_state.active.discard(o)
                        events.append({"event": "track_handover", "track": tid, "from": prev, "video_t": t_evt})
                    else:
                        events.append({"event": "zone_entry", "track": tid, "video_t": t_evt})
                        banner = (f"ZONE ENTRY  ·  {a.zone_name}  ·  {fmt_hms(clock0 + t_evt)}", i + int(fps * 3), ORANGE)
                elif change == "exit":
                    events.append({"event": "zone_exit", "track": tid, "video_t": t_evt})
            if danger:
                change = near_state.update(tid, near)
                t_evt = round(vt - (debounce - 1) / fps, 2)
                if change == "enter":
                    events.append({"event": "vehicle_proximity", "track": tid, "video_t": t_evt,
                                   "vehicle_moving": vehicle_moving})
                    banner = (f"PEDESTRIAN / {a.vehicle_label} PROXIMITY  ·  {fmt_hms(clock0 + t_evt)}",
                              i + int(fps * 3), RED)
            else:
                near_state.update(tid, False)
            if tid in near_state.active:
                exposure[tid] += 1
            if a.ppe:
                h = y2 - y1
                has = any(x1 <= hx <= x2 and y1 - 0.1 * h <= hy <= y1 + 0.3 * h for hx, hy in helmets)
                helmet_hist[tid].append(has)
                hist = helmet_hist[tid]
                no_helmet = len(hist) >= int(fps * 0.6) and (sum(hist) / len(hist)) < 0.25
                people[-1][7] = no_helmet
                if no_helmet and tid not in flagged_ppe:
                    flagged_ppe.add(tid)
                    events.append({"event": "ppe_no_hard_hat", "track": tid, "video_t": round(vt, 2)})

        # tracks inside the zone that the tracker has lost for longer than --lost-after leave the zone
        for o in list(zone_state.active):
            if i - last_seen.get(o, i) > lost_frames:
                zone_state.active.discard(o)
                zone_state.run_in[o] = 0
                events.append({"event": "zone_exit", "track": o, "video_t": round(last_seen[o] / fps, 2), "reason": "lost"})

        # --- draw: zone, danger areas, vehicles, faces, traces, boxes
        zc = len(zone_state.active)    # people in the zone, held through short detection gaps
        zone_occupied = zc > 0
        if poly is not None:
            if occupancy and occupancy[-1][2] == zc:
                occupancy[-1][1] = round(vt + 1.0 / fps, 2)
            else:
                occupancy.append([round(vt, 2), round(vt + 1.0 / fps, 2), zc])
        if poly is not None:
            draw_zone(frame, poly, zone_occupied)
        anyone_near = any(p[5] in near_state.active for p in people)
        for d in danger:
            if anyone_near:
                blend_poly(frame, d, RED, 0.18)
                cv2.polylines(frame, [d], True, RED, 3, cv2.LINE_AA)
            else:
                blend_poly(frame, d, AMBER, 0.07)
                dashed_poly(frame, d, AMBER)
        for x1, y1, x2, y2, cf in vehicles:
            draw_box(frame, x1, y1, x2, y2, AMBER, s)
        for x1, y1, x2, y2, c, tid, foot, _ in people:
            w, h = x2 - x1, y2 - y1
            pixelate(frame, int(x1 + 0.18 * w), int(y1), int(x2 - 0.18 * w), int(y1 + 0.2 * h))
        label_jobs = []
        for x1, y1, x2, y2, cf in vehicles:
            label_jobs.append(((x1, y1), f"{a.vehicle_label} {int(cf * 100)}%  ·  "
                               + ("MOVING" if vehicle_moving else "STOPPED"), AMBER))
        for x1, y1, x2, y2, c, tid, foot, no_helmet in people:
            if tid in near_state.active or no_helmet:
                color = RED
            elif tid in zone_state.active:
                color = ORANGE
            else:
                color = BLUE
            if tid is not None:
                draw_trace(frame, traces[tid], color, s)
            draw_box(frame, x1, y1, x2, y2, color, s)
            text = (f"#{tid}  " if tid is not None else "") + f"PERSON {int(c * 100)}%"
            if tid in near_state.active:
                text += f"  ·  IN {a.vehicle_label} AREA"
            if no_helmet:
                text += "  ·  NO HARD HAT"
            label_jobs.append(((x1, y1), text, color))

        # --- text layer
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(img)
        for (x, y), text, color in label_jobs:
            hud.pill(d, (x, y - int(4 * s)), text, hud.f_small, rgb(INK), rgb(color), anchor="lb")
        if poly is not None:
            zx, zy = int(poly[:, 0].max()), int(poly[:, 1].min())
            hud.pill(d, (zx, zy + int(6 * s)), f"ZONE: {a.zone_name}  ·  {zc} INSIDE", hud.f_small,
                     rgb(INK), rgb(ORANGE if zone_occupied else AMBER), anchor="rt")
        m = int(16 * s)
        pw, ph = hud.pill(d, (m, m), f"     {a.cam}   {fmt_hms(clock0 + vt)}", hud.f_mid, (230, 237, 243), (11, 15, 20))
        d.ellipse([m + int(9 * s), m + ph / 2 - int(5 * s), m + int(19 * s), m + ph / 2 + int(5 * s)], fill=(255, 77, 77))
        caps = ["people detection", "tracking", "face anonymization"]
        if vehicle_names:
            caps.append(f"{a.vehicle_label.lower()} proximity")
        if a.ppe:
            caps.append("PPE")
        hud.pill(d, (m, H - m), "AI ON-PREM  ·  " + "  ·  ".join(caps), hud.f_small, (154, 167, 180),
                 (11, 15, 20), anchor="lb")
        if banner and i <= banner[1]:
            hud.pill(d, (W - m, m), banner[0], hud.f_big, rgb(INK), rgb(banner[2]), pad=int(10 * s), anchor="rt")
        frame = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        # thumbnails for events raised on this frame
        for e in events:
            if "thumb" not in e and abs(e["video_t"] - vt) < 1.0 / fps + (debounce / fps):
                name = f"{e['event']}_{e['track']}_{fmt_hms(clock0 + e['video_t']).replace(':', '-')}.jpg"
                cv2.imwrite(os.path.join(a.out, "thumbs", name), frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
                e["thumb"] = f"thumbs/{name}"

        writer.stdin.write(frame.tobytes())
        i += 1
        if i % int(fps * 5) == 0:
            print(f"  {vt:6.1f}s  people={len(people)}  vehicles={len(vehicles)}  events={len(events)}")

    cap.release()
    writer.stdin.close()
    writer.wait()

    duration = i / fps
    for e in events:
        e["t"] = round(t_offset + e["video_t"], 2)
        e["clock"] = fmt_hms(clock0 + e["video_t"])
        e["zone"] = a.zone_he if e["event"].startswith("zone") else None
        e["clip"] = [round(max(t_offset, e["t"] - 4), 2), round(min(t_offset + duration, e["t"] + 8), 2)]
    meta = {
        "video": "annotated.mp4", "camera": a.cam, "fps": round(fps, 3), "duration": round(duration, 2),
        "t_offset": t_offset, "scenario_zero": a.scenario_zero, "clock_start": a.clock_start,
        "zone": ({"name": a.zone_he, "label": a.zone_name, "polygon": poly.tolist(), "frame": [W, H]}
                 if poly is not None else None),
        "vehicle": ({"prompts": vehicle_names, "label": a.vehicle_label, "margin": a.margin} if vehicle_names else None),
        "exposure_seconds": {str(k): round(v / fps, 2) for k, v in exposure.items()},
        "tracks_seen": len(seen_tracks), "events": events,
        "zone_occupancy": [{"video_t0": a0, "video_t1": a1, "people": n} for a0, a1, n in occupancy],
    }
    with open(os.path.join(a.out, "vision_events.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Done: {out_mp4}  ({duration:.1f}s, audio={'yes' if keep_audio else 'no'})")
    print(f"      {os.path.join(a.out, 'vision_events.json')}  ({len(events)} events, {len(seen_tracks)} tracks)")
    for e in events:
        print(f"      {e['clock']}  {e['event']:<18} track #{e['track']}  t={e['t']}")
    if exposure:
        print("      exposure (s): " + ", ".join(f"#{k}={v / fps:.1f}" for k, v in exposure.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("snapshot", help="save a frame with a coordinate grid (and the zone, if given)")
    sp.add_argument("--video", required=True)
    sp.add_argument("--at", type=float, default=1.0, help="seconds into the clip")
    sp.add_argument("--zone", help='"x1,y1 x2,y2 ..." pixels, or 0..1 normalized')
    sp.add_argument("--max-width", type=int, default=1920)
    sp.add_argument("--out")

    rp = sub.add_parser("run", help="process the clip")
    rp.add_argument("--video", required=True)
    rp.add_argument("--zone", help='"x1,y1 x2,y2 ..." pixels, or 0..1 normalized')
    rp.add_argument("--zone-name", default="UNIT 3", help="label drawn on the video")
    rp.add_argument("--zone-he", default="יחידה 3", help="zone name written to the JSON")
    rp.add_argument("--vehicle", help='open-vocabulary prompt(s), e.g. "forklift" or "forklift,truck"')
    rp.add_argument("--vehicle-label", default="FORKLIFT")
    rp.add_argument("--vehicle-conf", type=float, default=0.25)
    rp.add_argument("--lost-after", type=float, default=1.0, help="seconds a zone track may go undetected before it counts as gone")
    rp.add_argument("--margin", type=float, default=0.5, help="danger area around the vehicle, x box width")
    rp.add_argument("--cam", default="CAM-02")
    rp.add_argument("--clock-start", default="14:04:00", help="wall clock at the first frame")
    rp.add_argument("--scenario-zero", default="14:00:00", help="clock time of scenario t=0")
    rp.add_argument("--model", default="yolo26s.pt")
    rp.add_argument("--conf", type=float, default=0.35)
    rp.add_argument("--imgsz", type=int, default=960)
    rp.add_argument("--device", default="auto", help="auto | mps | cpu | cuda")
    rp.add_argument("--debounce", type=float, default=0.4, help="seconds inside/outside before an event")
    rp.add_argument("--ppe", action="store_true", help="also flag missing hard hats (zero-shot)")
    rp.add_argument("--ov-model", "--ppe-model", dest="ov_model", default="yoloe-26s-seg.pt",
                    help="open-vocabulary model used for --vehicle and --ppe")
    rp.add_argument("--ppe-conf", type=float, default=0.2)
    rp.add_argument("--max-width", type=int, default=1920)
    rp.add_argument("--max-seconds", type=float, default=0, help="process only the first N seconds")
    rp.add_argument("--no-audio", action="store_true")
    rp.add_argument("--out", default="out")

    a = p.parse_args()
    cmd_snapshot(a) if a.cmd == "snapshot" else cmd_run(a)


if __name__ == "__main__":
    main()

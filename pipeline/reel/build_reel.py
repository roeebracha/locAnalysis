#!/usr/bin/env python3
"""
Stage E: assemble the demo reel: title cards + annotated camera clips + the radio channel audio.

Reads   work/timeline.json, work/vision/<INC>/annotated.mp4, work/audio/radio_mix.wav (optional)
Writes  work/reel/reel.mp4 (1280x720, H.264 + AAC, web-ready), work/reel/poster.jpg

  --clean   plain camera layer for the cockpit's camera wall: work/clean/<INC>.mp4 (heads pixelated,
            nothing drawn, from pipeline/vision/anonymize.py); title cards become a still of the camera.
            Same timing and audio as reel.mp4, so the two can be stacked and kept in sync.
            Writes work/reel/reel_clean.mp4
"""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import CASE, ROOT, WORK, load  # noqa: E402

W, H, FPS = 1280, 720, 25
FONTS = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"]
FONTS_B = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]


def font(size, bold=False):
    for p in (FONTS_B if bold else FONTS):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def rtl(text):
    """Pillow with libraqm lays out RTL itself; without it, reorder Hebrew for display."""
    from PIL import features
    if features.check("raqm"):
        return text
    try:
        from bidi.algorithm import get_display
        return get_display(text)
    except ImportError:
        return text


def card_png(path, lines):
    img = Image.new("RGB", (W, H), (11, 15, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(90, 169, 255))
    y = H // 2 - sum(sz + 18 for _, sz, _, _ in lines) // 2
    for text, size, bold, color in lines:
        f = font(size, bold)
        t = rtl(text)
        w = d.textlength(t, font=f)
        d.text(((W - w) / 2, y), t, font=f, fill=color)
        y += size + 18
    img.save(path)


def run(cmd):
    subprocess.run(cmd, check=True)


def clean_src(seg):
    p = os.path.join(WORK, "clean", f"{seg['incident']}.mp4")
    if not os.path.exists(p):
        sys.exit(f"Missing {p}. Run: make cctv")
    return p


def still(src, png, last=False):
    """One frame of a clip (first, or last) as a PNG, for a card that should look like the camera."""
    pos = ["-sseof", "-0.2"] if last else []
    run(["ffmpeg", "-y", "-loglevel", "error"] + pos + ["-i", src, "-frames:v", "1", png])


def main():
    clean = "--clean" in sys.argv
    tl = load(os.path.join(WORK, "timeline.json"))
    cfg = load(os.path.join(CASE, "site_config.json"))
    out = os.path.join(WORK, "reel")
    os.makedirs(out, exist_ok=True)
    parts = []
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]
    for k, seg in enumerate(tl["segments"]):
        part = os.path.join(out, f"part{k:02d}.mp4")
        dur = round(seg["end"] - seg["start"], 3)
        if seg["type"] == "card" and clean:
            png = os.path.join(out, f"card{k:02d}.png")
            segs = tl["segments"]
            nxt = next((x for x in segs[k + 1:] if x["type"] == "clip"), None)
            prv = next((x for x in reversed(segs[:k]) if x["type"] == "clip"), None)
            src_seg, last = (nxt, False) if (seg["incident"] and nxt) else (prv, True)
            still(clean_src(src_seg), png, last=last)
            run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-t", str(dur),
                 "-vf", f"scale={W}:{H},format=yuv420p"] + enc + [part])
        elif seg["type"] == "card":
            png = os.path.join(out, f"card{k:02d}.png")
            if seg["incident"]:
                inc = tl["incidents"][seg["incident"]]
                lines = [(seg["text"], 54, True, (230, 237, 243)), (seg.get("text_he") or "", 40, False, (154, 167, 180)),
                         (f"{cfg['camera']} · {cfg['site']}", 24, False, (133, 147, 163))]
            else:
                lines = [("Real CCTV footage. Radio, permits and isolations reconstructed for illustration.", 26, False, (230, 237, 243)),
                         ("וידאו אמיתי ממצלמת אבטחה. קשר, היתרים ובידודים שוחזרו להמחשה.", 30, False, (230, 237, 243)),
                         ("Footage: Önal & Dandıl, Safe and Unsafe Behaviours dataset (Mendeley Data), CC BY 4.0", 20, False, (133, 147, 163)),
                         ("Rules: IOGP Life-Saving Rules (Report 459) + illustrative site rules", 20, False, (133, 147, 163))]
            card_png(png, lines)
            run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-t", str(dur),
                 "-vf", f"scale={W}:{H},format=yuv420p"] + enc + [part])
        else:
            src = clean_src(seg) if clean else os.path.join(ROOT, seg["video"])
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-t", str(dur),
                 "-vf", f"scale={W}:{H}:flags=lanczos,fps={FPS}"] + enc + [part])
        parts.append(part)
    lst = os.path.join(out, "parts.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{os.path.basename(p)}'\n" for p in parts)
    video = os.path.join(out, "video_only.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video])
    reel = os.path.join(out, "reel_clean.mp4" if clean else "reel.mp4")
    audio = os.path.join(WORK, "audio", "radio_mix.wav")
    if os.path.exists(audio):
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
             "-af", f"apad,atrim=0:{tl['duration']}", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k",
             "-movflags", "+faststart", reel])
    else:
        print("  ! no work/audio/radio_mix.wav: reel without radio audio")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-c", "copy", "-movflags", "+faststart", reel])
    first_clip = next(s for s in tl["segments"] if s["type"] == "clip")
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(first_clip["start"] + 2), "-i", reel, "-frames:v", "1",
         "-q:v", "3", os.path.join(out, "poster_clean.jpg" if clean else "poster.jpg")])
    for p in parts + [lst, video]:
        os.remove(p)
    for f in os.listdir(out):
        if f.startswith("card") and f.endswith(".png"):
            os.remove(os.path.join(out, f))
    size = os.path.getsize(reel) / 1e6
    print(f"wrote {reel}  ({tl['duration']:.1f}s, {size:.1f} MB)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Stage A: build the reel timeline and place the radio lines on it.

Reads   case_study/site_config.json, case_study/radio_script.json, work/vision/<INC>/vision_events.json
Writes  work/timeline.json   (segments, incidents, placed radio lines with reel time, clock time and channel)

Radio lines are anchored to what the camera saw ("entry" = first zone entry in that clip), so the
audio stays in sync with the real video whatever the clip timing turns out to be.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import CASE, WORK, load, save, hms_to_s, s_to_hms, est_speech_s, vision_dir  # noqa: E402


def first_entry(v):
    entries = [e["video_t"] for e in v["events"] if e["event"] == "zone_entry"]
    return min(entries) if entries else None


def build():
    cfg = load(os.path.join(CASE, "site_config.json"))
    radio = load(os.path.join(CASE, "radio_script.json"))
    r = cfg["reel"]
    reel, segs, incidents = 0.0, [], {}
    for i, inc in enumerate(cfg["incidents"]):
        card = r["title_card_s"] if i == 0 else r["between_card_s"]
        segs.append({"type": "card", "incident": inc["id"], "text": inc["title"], "text_he": inc.get("title_he"),
                     "start": round(reel, 2), "end": round(reel + card, 2)})
        reel += card
        vpath = os.path.join(vision_dir(inc["id"]), "vision_events.json")
        if not os.path.exists(vpath):
            sys.exit(f"Missing {vpath}. Run the vision stage for {inc['id']} first.")
        v = load(vpath)
        dur = float(v["duration"])
        entry = first_entry(v)
        segs.append({"type": "clip", "incident": inc["id"], "video": f"work/vision/{inc['id']}/annotated.mp4",
                     "start": round(reel, 2), "end": round(reel + dur, 2)})
        incidents[inc["id"]] = {"id": inc["id"], "zone": inc["zone"], "title": inc["title"], "title_he": inc.get("title_he"),
                                "clock_start": inc["clock_start"], "reel_start": round(reel, 2), "duration": dur,
                                "card_s": card, "first_entry_video_t": entry}
        reel += dur
    segs.append({"type": "card", "incident": None, "text": "end", "start": round(reel, 2), "end": round(reel + r["end_card_s"], 2)})
    total = reel + r["end_card_s"]

    lines = []
    for ln in radio["lines"]:
        inc = incidents[ln["incident"]]
        if ln["anchor"] == "entry":
            anchor = inc["first_entry_video_t"]
            if anchor is None:
                anchor = inc["duration"] / 2
                print(f"  ! {ln['id']}: no zone entry in {ln['incident']}; anchored to the middle of the clip")
        else:
            anchor = 0.0
        clip_t = max(anchor + ln["offset_s"], -inc["card_s"] + 0.3)
        reel_t = round(inc["reel_start"] + clip_t, 2)
        clock = hms_to_s(inc["clock_start"]) + clip_t
        lines.append({**ln, "clip_t": round(clip_t, 2), "reel_t": reel_t, "clock": s_to_hms(clock), "clock_s": round(clock, 2),
                      "channel": "L" if ln["role"] == "control" else "R", "approx_s": est_speech_s(ln["text"])})
    lines.sort(key=lambda x: x["reel_t"])
    overlaps = [(a["id"], b["id"]) for a, b in zip(lines, lines[1:])
                if a["channel"] == b["channel"] and a["reel_t"] + a["approx_s"] > b["reel_t"]]
    tl = {"duration": round(total, 2), "segments": segs, "incidents": incidents, "radio_lines": lines,
          "warnings": [f"radio lines may overlap: {a} / {b}" for a, b in overlaps]}
    save(tl, os.path.join(WORK, "timeline.json"))
    print(f"timeline: {total:.1f} s, {len(lines)} radio lines")
    for x in lines:
        print(f"  {x['reel_t']:6.1f}s  [{x['clock']}] {x['channel']} {x['speaker']}: {x['text']}")
    for w in tl["warnings"]:
        print("  ! " + w)


if __name__ == "__main__":
    build()

#!/usr/bin/env python3
"""
Static build: web/dist + data/ + the media it needs, playable without the server
(chat answers from the data only; the report narrative is the deterministic one).

  python pipeline/export_static.py      -> web/dist is self-contained (open with any static file server)
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "server")))
from pipeline.common import ROOT, WORK, load  # noqa: E402
import report as reportlib  # noqa: E402

DIST = os.path.join(ROOT, "web", "dist")


def main():
    if not os.path.isdir(DIST):
        sys.exit("web/dist not found: run `npm run build` in web/ first")
    sc = load(os.path.join(WORK, "scenario.json"))
    os.makedirs(os.path.join(DIST, "data"), exist_ok=True)
    rep = reportlib.build(sc)
    rep["narrative"] = reportlib.fallback_narrative(rep)
    rep["narrative_source"] = "data"
    for name, obj in (("scenario.json", sc), ("report.json", rep)):
        with open(os.path.join(DIST, "data", name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
    media = {sc["media"]["reel"], "work/reel/poster.jpg"}
    media |= {e["thumb"] for e in sc["vision_events"] if e.get("thumb")}
    for rel in sorted(media):
        src = os.path.join(ROOT, rel)
        dst = os.path.join(DIST, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(DIST) for f in fs)
    print(f"static build ready in web/dist ({len(media)} media files, {total / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()

"""Shared helpers for the locAnalysis pipeline."""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CASE = os.path.join(ROOT, "case_study")
WORK = os.path.join(ROOT, "work")


def path(*parts):
    return os.path.join(ROOT, *parts)


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save(obj, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def hms_to_s(s):
    h, m, sec = (s.split(":") + ["0", "0"])[:3]
    return int(h) * 3600 + int(m) * 60 + float(sec)


def s_to_hms(x):
    x = int(round(x))
    return f"{x // 3600:02d}:{x % 3600 // 60:02d}:{x % 60:02d}"


def est_speech_s(text, wps=2.6):
    """Rough spoken duration of a radio line, used only to avoid overlaps when placing lines."""
    return round(len(text.split()) / wps + 0.4, 1)


def vision_dir(incident_id):
    return os.path.join(WORK, "vision", incident_id)

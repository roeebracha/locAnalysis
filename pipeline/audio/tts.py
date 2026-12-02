#!/usr/bin/env python3
"""
Stage B1: render each radio line to a WAV file (work/tts/<id>.wav).

Uses macOS `say` (offline, built in). Elsewhere: espeak-ng with MBROLA voices if installed
(apt install espeak-ng mbrola mbrola-us2 mbrola-us3), plain espeak-ng otherwise.
If a file already exists (for example a line you recorded or generated elsewhere), it is kept.

  python pipeline/audio/tts.py            # render missing lines
  python pipeline/audio/tts.py --force    # re-render all
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import WORK, load  # noqa: E402

VOICES = {
    "control": ["Daniel", "Samantha", "Alex"],
    "field": ["Fred", "Rishi", "Tom", "Alex", "Karen"],
}


def mac_voices():
    try:
        out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
        return {line.split()[0] for line in out.splitlines() if line.strip()}
    except Exception:
        return set()


def render(text, role, out_wav, available):
    tmp = out_wav + ".aiff"
    if shutil.which("say"):
        voice = next((v for v in VOICES[role] if v in available), None)
        cmd = ["say", "-o", tmp, "-r", "185"] + (["-v", voice] if voice else []) + [text]
        subprocess.run(cmd, check=True)
    elif shutil.which("espeak-ng") or shutil.which("espeak"):
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        mb = {"control": "mb-us2", "field": "mb-us3"}[role]
        has_mb = os.path.exists(f"/usr/share/mbrola/{mb[3:]}")
        voice = mb if has_mb else ("en-us+m3" if role == "control" else "en-us+m7")
        subprocess.run([exe, "-v", voice, "-s", "150" if has_mb else "165", "-w", tmp, text], check=True)
    else:
        sys.exit("No TTS engine found. On a Mac `say` is built in; elsewhere install espeak-ng, "
                 "or drop your own WAVs into work/tts/<id>.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-ac", "1", "-ar", "16000", out_wav], check=True)
    os.remove(tmp)
    return voice


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    tl = load(os.path.join(WORK, "timeline.json"))
    os.makedirs(os.path.join(WORK, "tts"), exist_ok=True)
    available = mac_voices()
    for ln in tl["radio_lines"]:
        out = os.path.join(WORK, "tts", f"{ln['id']}.wav")
        if os.path.exists(out) and not a.force:
            print(f"  keep   {ln['id']}  {ln['text']}")
            continue
        v = render(ln["text"], ln["role"], out, available)
        print(f"  render {ln['id']}  [{v}]  {ln['text']}")


if __name__ == "__main__":
    main()

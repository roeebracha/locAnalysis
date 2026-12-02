#!/usr/bin/env python3
"""
Stage B2: turn the rendered lines into a radio channel recording, aligned to the reel.

Each line gets a radio chain (band-pass 300-3000 Hz, drive, level, key-up click, hiss while
transmitting, squelch tail) and is placed at its reel time:
  control lines -> LEFT channel   (control-room console TX tap)
  field lines   -> RIGHT channel  (field radio RX tap)
This mirrors the recording architecture: separate TX/RX taps give the speaker role for free.

Writes  work/audio/radio_stereo.wav  (16 kHz, 2 ch: input to ASR)
        work/audio/radio_mix.wav     (16 kHz, mono: soundtrack for the reel)
"""
import os
import subprocess
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import WORK, load  # noqa: E402

SR = 16000
RNG = np.random.default_rng(7)


def read_mono(p):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", p, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def noise(n, level_db):
    x = RNG.standard_normal(n).astype(np.float32)
    x = sosfilt(butter(2, [400, 3200], btype="band", fs=SR, output="sos"), x).astype(np.float32)
    return x / (np.max(np.abs(x)) + 1e-9) * (10 ** (level_db / 20))


def radio_fx(x):
    band = butter(4, [300, 3000], btype="band", fs=SR, output="sos")
    y = sosfilt(band, x).astype(np.float32)
    y = y / (np.max(np.abs(y)) + 1e-9)
    y = np.tanh(2.2 * y) / np.tanh(2.2)                 # drive / soft clip, like a small radio amp
    y *= 10 ** (-4 / 20)
    click = noise(int(0.025 * SR), -14)                 # key-up
    tail = noise(int(0.18 * SR), -18) * np.linspace(1, 0, int(0.18 * SR), dtype=np.float32)   # squelch tail
    pad = np.zeros(int(0.06 * SR), dtype=np.float32)
    body = np.concatenate([click, pad, y, pad])
    body += noise(len(body), -34)                       # hiss while transmitting
    return np.concatenate([body, tail])


def main():
    tl = load(os.path.join(WORK, "timeline.json"))
    n = int((tl["duration"] + 1) * SR)
    stereo = np.zeros((n, 2), dtype=np.float32)
    for ln in tl["radio_lines"]:
        src = os.path.join(WORK, "tts", f"{ln['id']}.wav")
        if not os.path.exists(src):
            sys.exit(f"Missing {src}. Run pipeline/audio/tts.py first.")
        y = radio_fx(read_mono(src))
        start = max(0, int(ln["reel_t"] * SR))
        end = min(n, start + len(y))
        ch = 0 if ln["channel"] == "L" else 1
        stereo[start:end, ch] += y[: end - start]
        ln["audio_s"] = round(len(y) / SR, 2)
        print(f"  {ln['id']}  {ln['channel']}  {ln['reel_t']:6.2f}s  {len(y) / SR:4.1f}s  {ln['text']}")
    stereo += np.stack([noise(n, -52), noise(n, -52)], axis=1)   # line hum/hiss floor on both taps
    stereo = np.clip(stereo, -1, 1)
    os.makedirs(os.path.join(WORK, "audio"), exist_ok=True)
    wavfile.write(os.path.join(WORK, "audio", "radio_stereo.wav"), SR, (stereo * 32767).astype(np.int16))
    mix = np.clip(stereo.sum(axis=1) * 0.8, -1, 1)
    wavfile.write(os.path.join(WORK, "audio", "radio_mix.wav"), SR, (mix * 32767).astype(np.int16))
    print("wrote work/audio/radio_stereo.wav and radio_mix.wav")


if __name__ == "__main__":
    main()

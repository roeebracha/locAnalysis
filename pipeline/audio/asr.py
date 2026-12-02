#!/usr/bin/env python3
"""
Stage C: speech recognition on the radio recording (real ASR, runs locally).

Engine: faster-whisper (CTranslate2), with Silero VAD to cut silence and word-level timestamps.
Each channel is transcribed on its own, so the speaker role comes from the tap, not from guessing:
  left = control room console (TX), right = field radio (RX).

  python pipeline/audio/asr.py                                  # English, model small.en
  python pipeline/audio/asr.py --model distil-large-v3          # better English
  python pipeline/audio/asr.py --model ivrit-ai/whisper-large-v3-turbo-ct2 --language he   # Hebrew

Writes work/transcript.json:
  {engine, model, language, segments: [{start, end, text, channel, role, confidence, words: [...]}]}
Times are reel seconds.
"""
import argparse
import math
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import WORK, save  # noqa: E402

SR = 16000
GLOSSARY = {
    "en": "Radio log. Control, Mike, Line two. Close valve two-oh-five. Use the walkway. Read back. "
          "Press three is running. Keep out of the press area. Copy.",
    "he": "קשר. חדר בקרה, שטח. סגור את שסתום. חזור על ההוראה. קיבלתי. מכבש שלוש. מעבר.",
}


def read_channel(path, ch):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-af", f"pan=mono|c0=c{ch}", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def channel_count(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    return int(out or 1)


def transcribe(model, audio, language, prompt):
    segments, info = model.transcribe(
        audio, language=language, beam_size=5, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300, "speech_pad_ms": 150},
        word_timestamps=True, condition_on_previous_text=False, initial_prompt=prompt)
    out = []
    for s in segments:
        words = [{"w": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2), "p": round(w.probability, 3)}
                 for w in (s.words or [])]
        out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                    "confidence": round(math.exp(s.avg_logprob), 3), "no_speech_prob": round(s.no_speech_prob, 3),
                    "words": words})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audio", default=os.path.join(WORK, "audio", "radio_stereo.wav"))
    ap.add_argument("--model", default="small.en")
    ap.add_argument("--language", default="en")
    ap.add_argument("--device", default="auto", help="auto | cpu | cuda (Apple Silicon runs on cpu with int8)")
    ap.add_argument("--compute-type", default="int8")
    ap.add_argument("--roles", default="control,field", help="role per channel, left first")
    ap.add_argument("--out", default=os.path.join(WORK, "transcript.json"))
    a = ap.parse_args()

    from faster_whisper import WhisperModel
    t0 = time.time()
    model = WhisperModel(a.model, device=a.device, compute_type=a.compute_type)
    print(f"model {a.model} loaded in {time.time() - t0:.1f}s")

    roles = a.roles.split(",")
    n_ch = channel_count(a.audio)
    segs = []
    for ch in range(n_ch):
        role = roles[ch] if ch < len(roles) else f"ch{ch}"
        audio = read_channel(a.audio, ch)
        t1 = time.time()
        res = transcribe(model, audio, a.language, GLOSSARY.get(a.language))
        for s in res:
            s.update({"channel": "LR"[ch] if n_ch == 2 else str(ch), "role": role})
        segs += res
        print(f"  channel {ch} ({role}): {len(res)} segments in {time.time() - t1:.1f}s")
    segs.sort(key=lambda s: s["start"])
    save({"engine": "faster-whisper", "model": a.model, "language": a.language, "vad": "silero",
          "audio": os.path.relpath(a.audio, os.path.dirname(a.out)), "segments": segs}, a.out)
    for s in segs:
        print(f"  {s['start']:6.2f}-{s['end']:6.2f}  {s['role']:7}  ({s['confidence']:.2f})  {s['text']}")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()

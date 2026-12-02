#!/usr/bin/env python3
"""
Stage C: speech recognition on the radio recording (real ASR, runs locally).

Engine: faster-whisper (CTranslate2), with word-level timestamps.
Each channel is transcribed on its own, so the speaker role comes from the tap, not from guessing:
  left = control room console (TX), right = field radio (RX).

Segmentation (--segment):
  ptt  (default) each transmission is found from the signal itself (carrier/squelch: energy above the
       line's noise floor), then decoded on its own. One key-up = one transmission, like a real radio tap
       with carrier detect. Decoding a whole channel at once merges transmissions and drops short ones
       ("Copy."), which breaks read-back checks.
  vad  whole channel through Silero VAD (fallback for recordings without a clean noise floor).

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


def find_transmissions(x, frame_s=0.02, rise_db=12.0, min_db=-50.0, min_gap_s=0.25, min_len_s=0.25):
    """Key-up to squelch tail, from the signal: frames whose energy rises well above the line's noise floor.
    Returns [(start_s, end_s)]."""
    hop = int(frame_s * SR)
    n = len(x) // hop
    if n == 0:
        return []
    db = 20 * np.log10(np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-9)
    thr = max(np.percentile(db, 20) + rise_db, min_db)
    act = db > thr
    runs, i = [], 0
    while i < n:
        if act[i]:
            j = i
            while j < n and act[j]:
                j += 1
            if runs and i * frame_s - runs[-1][1] < min_gap_s:
                runs[-1][1] = j * frame_s
            else:
                runs.append([i * frame_s, j * frame_s])
            i = j
        else:
            i += 1
    return [(round(a, 2), round(b, 2)) for a, b in runs if b - a >= min_len_s]


def transcribe_ptt(model, audio, language, prompt, pad_s=0.3):
    """Decode each transmission on its own. One output segment per transmission (times in channel seconds)."""
    out = []
    pad = np.zeros(int(pad_s * SR), dtype=np.float32)
    for a, b in find_transmissions(audio):
        clip = np.concatenate([pad, audio[int(a * SR): int(b * SR)], pad])
        segments, _ = model.transcribe(clip, language=language, beam_size=5, vad_filter=False,
                                       word_timestamps=True, condition_on_previous_text=False, initial_prompt=prompt)
        segments = list(segments)
        text = " ".join(s.text.strip() for s in segments).strip()
        if not text:
            print(f"    {a:6.2f}-{b:6.2f}  transmission with no words decoded")
            continue
        off = a - pad_s
        words = [{"w": w.word.strip(), "start": round(w.start + off, 2), "end": round(w.end + off, 2),
                  "p": round(w.probability, 3)} for s in segments for w in (s.words or [])]
        out.append({"start": a, "end": b, "text": text,
                    "confidence": round(math.exp(min(s.avg_logprob for s in segments)), 3),
                    "no_speech_prob": round(max(s.no_speech_prob for s in segments), 3),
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
    ap.add_argument("--segment", default="ptt", choices=["ptt", "vad"],
                    help="ptt: one decode per transmission found in the signal (default); vad: whole channel")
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
        decode = transcribe_ptt if a.segment == "ptt" else transcribe
        res = decode(model, audio, a.language, GLOSSARY.get(a.language))
        for s in res:
            s.update({"channel": "LR"[ch] if n_ch == 2 else str(ch), "role": role})
        segs += res
        print(f"  channel {ch} ({role}): {len(res)} segments in {time.time() - t1:.1f}s")
    segs.sort(key=lambda s: s["start"])
    save({"engine": "faster-whisper", "model": a.model, "language": a.language,
          "segmentation": "ptt (carrier/energy)" if a.segment == "ptt" else "silero vad",
          "audio": os.path.relpath(a.audio, os.path.dirname(a.out)), "segments": segs}, a.out)
    for s in segs:
        print(f"  {s['start']:6.2f}-{s['end']:6.2f}  {s['role']:7}  ({s['confidence']:.2f})  {s['text']}")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()

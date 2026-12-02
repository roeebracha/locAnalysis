# LocAnalysis: control-room radio × CCTV × permits × procedures

On-prem demo of a safety assistant for the control room and the safety shift manager / EHS manager.
It listens to the control ↔ field radio channel, watches CCTV, and cross-checks both against the
permit-to-work register and the site procedures. When they disagree, it raises an alert. Every alert
carries the evidence behind it: radio quotes with times, the video window, permit records and the rule.

Session notes, decisions, the meeting runbook and open items: [`docs/SESSION_2026-12-02.md`](docs/SESSION_2026-12-02.md).

**What is real and what is reconstructed**

| Part | Status |
|---|---|
| CCTV footage | Real security-camera clips: Önal & Dandıl, *Video Dataset for Safe and Unsafe Behaviours* (Mendeley Data, DOI 10.17632/xjmtb22pff.1), CC BY 4.0 |
| People detection, tracking, zones, people count | Real: YOLO26 + ByteTrack, run on the clips (`pipeline/vision/detect.py`) |
| Speech recognition | Real: faster-whisper, run locally on the radio audio. Each transmission is found from the signal (carrier/squelch) and decoded on its own (`pipeline/audio/asr.py`) |
| Radio parsing and rules engine | Real: deterministic parser + rules (`pipeline/fusion/fuse.py`) |
| Chat and report | Real: local LLM through Ollama, grounded only in the fused data (`server/`) |
| Radio conversation, permits, isolations, equipment register | Reconstructed for illustration (`case_study/*.json`); voices synthesised by TTS |
| Procedures | IOGP Life-Saving Rules (Report 459) + illustrative site rules (SR-xx, SOP-xx) |

## The case study

| Time | Source | What happens | Alert |
|---|---|---|---|
| 10:41:02 | radio | Control: "Mike, close valve two-oh-five. Use the walkway." | |
| 10:41:06 | radio | Mike: "Copy." (no read-back) | **AL-01** no read-back (SR-COM-1) → resolved at 10:41:11 |
| 10:41:11 | radio + register | Mike: "Closing valve two-oh-five. On the walkway." V-205 is a listed isolation point and no active permit covers it | **AL-02** valve operated without a permit (IOGP Work Authorisation, Energy Isolation) |
| 10:41:16 | camera | A person crosses the forklift lane (in lane 1.7 s), 5 s after "on the walkway" | **AL-03** radio ≠ camera (SR-XCHK-1) + IOGP Line of Fire |
| 14:06:57 | radio + register | "Trial strokes on press three. Two on the press." PTW-0119 (live work) requires two persons | |
| 14:07:07 | camera | One person at Press 3 for 5 s+ while it is moving | **AL-04 critical**: two-person rule (SOP-2P), PTW-0119 condition breached, radio said two |
| 14:07:10 | radio | Control stops the press; field reads back | AL-04 → handled |

## Run it (macOS)

```bash
brew install ffmpeg node ollama            # once
ollama pull qwen3:8b                       # local LLM for chat and report (any Ollama model works)
make setup                                 # Python + web dependencies
make demo                                  # voices -> radio track -> ASR -> fusion -> reel -> web -> serve
open http://localhost:8000
```

`make demo` uses the vision outputs already in `work/vision/`. To re-run detection on the clips:
put `0_tr18.mp4` and `1_te2.mp4` in `case_study/clips/` and run `make vision` (needs the Ultralytics weights,
downloaded automatically). The clips are on Hugging Face: `yangyayaa/Safe_and_Unsafe_Behaviours`, `data/0_tr18.mp4`, `data/1_te2.mp4`.

Options: `make demo ASR_MODEL=distil-large-v3` (better English), `OLLAMA_MODEL=gemma3:12b make serve`.
Hebrew radio: `python pipeline/audio/asr.py --model ivrit-ai/whisper-large-v3-turbo-ct2 --language he`.
Without Ollama the chat and the report still work: answers come straight from the data.

## Pipeline

```
case_study/site_config.json      zones (polygons), incidents, camera
case_study/radio_script.json     radio lines, anchored to what the camera saw
case_study/ptw_register.json     permits, isolations, permit conditions
case_study/equipment_register    tags, permit-controlled items
case_study/procedures.json       IOGP LSR + site rules

V  pipeline/vision/run_incidents.py -> detect.py   people, tracks, zone entry/exit, people-per-zone timeline
A  pipeline/fusion/timeline.py                    reel layout; radio lines placed on the reel
B  pipeline/audio/tts.py, radio_track.py          voices, radio effects; control = left channel, field = right
C  pipeline/audio/asr.py                          faster-whisper per channel (channel = speaker role), VAD, word times
D  pipeline/fusion/fuse.py                        parse transmissions -> rules -> alert cards with evidence
E  pipeline/reel/build_reel.py                    title cards + annotated clips + radio audio -> reel.mp4
   server/app.py                                  API, grounded chat, report (local Ollama)
   web/                                           Hebrew RTL cockpit, report, chat (Vite + React)
```

Design rule: **models extract, rules decide.** ASR and vision produce observations; the parser turns
radio into structured statements (orders, read-backs, claims about location and staffing); deterministic
rules compare radio, camera, permits and procedures. The LLM only phrases answers from those facts.

## Moving to real site data

- Procedures and permits: replace `procedures.json`, `ptw_register.json`, `equipment_register.json` with the site's own (or a PTW system export).
- Radio: feed a real stereo recording (TX tap left, RX tap right) straight to `asr.py --audio rec.wav`; skip `tts.py` / `radio_track.py`.
- Cameras: draw zone polygons per camera in `site_config.json` (`make snapshot` renders a grid to read coordinates).
- Parser vocabulary (tags, call signs, actions) lives at the top of `fuse.py`; extend it per site.

## Known limits

- The camera does not identify people. Linking "Mike" on the radio to a track in the video is not claimed.
- Zone membership uses the foot point of the box; people walking on a boundary line can flicker in and out (debounced 0.4 s).
- Ultralytics is AGPL-3.0. For a product, swap to an Apache-2.0 detector (RF-DETR) or license it.

# LocAnalysis demo pipeline. Everything runs locally.
#   make setup     once: Python deps + web deps
#   make demo      audio -> ASR -> fusion -> reel -> web, then serve on http://localhost:8010
#   make vision    re-run people detection on the clips (slow on CPU; outputs are already in work/vision)

PY ?= python3
ASR_MODEL ?= small.en
OLLAMA_MODEL ?= qwen3:8b
PORT ?= 8010

.PHONY: setup vision snapshot timeline tts radio asr audio fuse reel cctv web static serve demo all clean-audio test

setup:
	$(PY) -m pip install -r requirements.txt
	cd web && npm install

snapshot:            ## grid snapshots with the zone polygons drawn, to check them
	$(PY) pipeline/vision/run_incidents.py --snapshot

vision:
	$(PY) pipeline/vision/run_incidents.py

timeline:
	$(PY) pipeline/fusion/timeline.py

tts: timeline
	$(PY) pipeline/audio/tts.py

radio: tts
	$(PY) pipeline/audio/radio_track.py

asr: radio
	$(PY) pipeline/audio/asr.py --model $(ASR_MODEL)

audio: asr

fuse:
	$(PY) pipeline/fusion/fuse.py

reel:
	$(PY) pipeline/reel/build_reel.py

cctv:                ## camera wall: plain video (heads pixelated) for CAM-04 and the background cameras, clean reel
	$(PY) pipeline/vision/anonymize.py case_study/clips/1_te2.mp4 work/clean/INC-1.mp4
	$(PY) pipeline/vision/anonymize.py case_study/clips/0_tr18.mp4 work/clean/INC-2.mp4
	$(PY) pipeline/vision/anonymize.py case_study/clips/4_tr1.mp4 work/clean/CAM-03.mp4 --width 960
	$(PY) pipeline/vision/anonymize.py case_study/clips/7_tr2.mp4 work/clean/CAM-07.mp4 --width 960
	$(PY) pipeline/reel/build_reel.py --clean

web:
	cd web && npm run build

static: web
	$(PY) pipeline/export_static.py

serve:
	OLLAMA_MODEL=$(OLLAMA_MODEL) $(PY) -m uvicorn app:app --app-dir server --port $(PORT)

demo: audio fuse reel web serve

all: vision demo

test:
	$(PY) -m pytest -q tests

clean-audio:         ## re-render the radio voices on the next run (e.g. after editing radio_script.json)
	rm -f work/tts/*.wav work/transcript.json

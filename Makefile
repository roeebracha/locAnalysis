# LocAnalysis demo pipeline. Everything runs locally.
#   make setup     once: Python deps + web deps
#   make demo      audio -> ASR -> fusion -> reel -> web, then serve on http://localhost:8000
#   make vision    re-run people detection on the clips (slow on CPU; outputs are already in work/vision)

PY ?= python3
ASR_MODEL ?= small.en
OLLAMA_MODEL ?= qwen3:8b
PORT ?= 8000

.PHONY: setup vision snapshot timeline tts radio asr audio fuse reel web static serve demo all clean-audio test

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

#!/usr/bin/env bash
# Camera wall: plain video (heads pixelated, nothing drawn) for CAM-04 and the background cameras,
# the clean reel (same timing and audio as reel.mp4), then refresh scenario.json. Same as `make cctv fuse`.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python3}
$PY pipeline/vision/anonymize.py case_study/clips/1_te2.mp4 work/clean/INC-1.mp4
$PY pipeline/vision/anonymize.py case_study/clips/0_tr18.mp4 work/clean/INC-2.mp4
$PY pipeline/vision/anonymize.py case_study/clips/4_tr1.mp4 work/clean/CAM-03.mp4 --width 960
$PY pipeline/vision/anonymize.py case_study/clips/7_tr2.mp4 work/clean/CAM-07.mp4 --width 960
$PY pipeline/reel/build_reel.py --clean
$PY pipeline/fusion/fuse.py > /dev/null
echo "camera wall ready: reload the page"

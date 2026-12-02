# Clips

| File | Used as | Source |
|---|---|---|
| `1_te2.mp4` | INC-1 · 10:41 · main aisle (forklift lane crossing) | Safe and Unsafe Behaviours dataset |
| `0_tr18.mp4` | INC-2 · 14:07 · Press 3 (one person at the press) | Safe and Unsafe Behaviours dataset |
| `4_tr1.mp4` | CAM-03 on the camera wall (background, press line) | Safe and Unsafe Behaviours dataset |
| `7_tr2.mp4` | CAM-07 on the camera wall (background, loading area) | Safe and Unsafe Behaviours dataset |

Önal, O. & Dandıl, E., *Video Dataset for Safe and Unsafe Behaviours*, Mendeley Data, DOI 10.17632/xjmtb22pff.1,
licensed CC BY 4.0. Mirror: Hugging Face `yangyayaa/Safe_and_Unsafe_Behaviours` (`data/<file>`).

Changes made in this repo: the clips are unmodified here; the annotated versions in `work/vision/` add detection boxes,
zones, timestamps and face pixelation; `work/clean/` (from `make cctv`) adds face pixelation only.
The background cameras get no detection and no rules: they are there so the wall looks like a real site.
The story told around them (radio, permits, times, site name) is reconstructed
for illustration and is not part of the dataset.

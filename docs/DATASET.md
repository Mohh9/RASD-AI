# Dataset and annotation

The original delivery contains 24 synthetic images from three factory settings, with two camera views per factory. The accompanying dataset metadata was used as provenance. Each image was decoded and visually reviewed, with equipment-region crops used to place bounding boxes in `datasets/rasd_labels.json`. Fine smoke in the extinguished stage is labelled when visible. Images without a visible plume or flame have an empty label. Boundaries of wispy smoke are approximate. Global geometry and the apparent incident origin show some frame-to-frame drift in the original reference edits.

The final pilot split contains 19 training images, 8 validation images, and 7 test images. Entire factories remain together. The test split has four frames from the same external field-video scene and three challenging negative scenes. The six reviewed real negative examples cover steam, welding, reflections, vehicle exhaust, dust, and fog. Steam, welding, and reflections are in train. Exhaust, dust, and fog are held out. The existing 24 images are preserved in the sibling source folder. The smoke demonstration endpoint is outside all dataset splits.

## Prepare more images and video

1. Extract useful review candidates at a configurable time interval with `python -m datasets.extract_frames`. The same `--scene` must be used for recordings and cameras that show the same scene. Video extraction records source timestamps and marks frames as unreviewed.
2. Review the imagery at full size in a YOLO-compatible annotation tool such as CVAT or Label Studio, or edit pixel boxes in a JSON manifest. Add `"reviewed": true` after checking every annotation. A verified negative is an explicit empty list or an empty YOLO label file. Save images with difficult nuisance sources and label their `negative_kind`.
3. For each additional image list a path relative to the manifest, a scene ID, split, provenance (`real` or `synthetic`), and `boxes` or a `yolo` label file path. A pixel box is `["smoke", left, top, right, bottom]`. A YOLO row is `class center_x center_y width height`, with normalized coordinates. RASD uses IDs 0 and 1 for smoke and fire.
4. Run `datasets.prepare` into a new directory. It verifies file decoding and label bounds, compares decoded pixel hashes, removes identical same-split images, rejects exact duplicates and shared scene IDs across splits, and flags likely cross-split near duplicates using a perceptual difference hash. Review perceptual matches because unrelated scenes can have similar coarse layouts. Stable scene grouping remains essential for videos from different timestamps or viewpoints.
5. Read `audit.json` after preparation. It records scene assignments, source paths, corruption, deduplication, negative types, split counts, and hashes. The generated `data.yaml` includes an absolute path. Prepare the dataset again after moving the workspace.

## Incoming manifest example

```json
[
  {"path":"review_queue/frame_0000020.png","scene":"door_camera_2026","split":"test","footage":"real","reviewed":true,"boxes":[["smoke",15,22,120,220]]},
  {"path":"assets/steam.jpg","scene":"steam_vent_a","split":"train","footage":"real","reviewed":true,"boxes":[],"negative_kind":"steam"},
  {"path":"assets/sample.jpg","scene":"hall_camera_4","split":"val","footage":"real","reviewed":true,"yolo":"annotations/sample.txt"}
]
```

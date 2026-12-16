"""Compare checkpoints on the same reviewed RASD camera frames and recordings."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

import cv2

from datasets.prepare import DEFAULT_LABELS, load_records
from inference.core import BASELINE, Confirmation, Detector, iou
from inference.media import read_image

TARGETS = {"normal": None, "smoke": "smoke", "fire": "fire",
           "extinguished": None, "developed": "fire", "visible-smoke": "smoke"}


def stage(path):
    if path.stem.endswith("-visible-smoke"):
        return "visible-smoke"
    return path.stem.rsplit("-", 1)[-1]


def benchmark_images(detector, records, confidence, detail):
    totals = {label: Counter(expected=0, matched=0, extra=0) for label in ("smoke", "fire")}
    latencies = []
    negatives = negative_hits = 0
    for record in records:
        frame = read_image(record["path"])
        detections, ms = detector.predict(frame, confidence, detail=detail)
        latencies.append(ms)
        boxes = [(row[0], row[1:]) for row in record["boxes"]]
        if not boxes:
            negatives += 1
            negative_hits += bool(detections)
        for label, _ in boxes:
            totals[label]["expected"] += 1
        for hit in detections:
            scores = [iou(hit.xyxy, box) if label == hit.label else -1 for label, box in boxes]
            best = max(range(len(scores)), key=scores.__getitem__) if scores else None
            if best is not None and scores[best] >= 0.30:
                boxes.pop(best)
                totals[hit.label]["matched"] += 1
            else:
                totals[hit.label]["extra"] += 1
    return {"iou": 0.30, "frames": len(records), "classes": totals,
            "negative_images": negatives, "negative_images_with_boxes": negative_hits,
            "median_ms": round(median(latencies), 2)}


def benchmark_clips(detector, sources, confidence, detail):
    report = []
    for path in sources:
        track = Confirmation()
        capture = cv2.VideoCapture(str(path))
        timeline = []
        latencies = []
        frame_id = 0
        try:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                predictions, ms = detector.predict(frame, confidence, detail=detail)
                latencies.append(ms)
                for hit in track.update(predictions):
                    timeline.append({"class": hit.label, "frame": frame_id,
                                     "confidence": round(hit.confidence, 4)})
                frame_id += 1
        finally:
            capture.release()
        if not frame_id:
            raise RuntimeError(f"No frames decoded: {path}")
        report.append({"clip": path.name, "stage": stage(path), "target": TARGETS[stage(path)], "frames": frame_id,
                       "median_ms": round(median(latencies), 2), "alerts": timeline})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--weights", type=Path, default=BASELINE)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.30)
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--clips-dir", type=Path, help="Optional external folder of evaluation MP4 clips")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    detector = Detector(args.weights, args.device, imgsz=args.imgsz)
    records = load_records(args.dataset, DEFAULT_LABELS, None)
    for _ in range(3):
        detector.predict(read_image(records[0]["path"]), args.conf, detail=args.detail)
    result = {"weights": args.weights.name, "execution": detector.engine, "confidence": args.conf,
              "detail": args.detail,
              "images": benchmark_images(detector, records, args.conf, args.detail)}
    if args.clips_dir:
        sources = sorted(p for p in args.clips_dir.glob("*.mp4")
                         if stage(p) in TARGETS and "-" in p.stem)
        if not sources:
            parser.error("No evaluation clips matched the stage suffixes")
        result["clips"] = benchmark_clips(detector, sources, args.conf, args.detail)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["images"], indent=2))


if __name__ == "__main__":
    main()

"""Replay RASD smoke incidents using the exact production decision path."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

import cv2

from backend.app import Policy
from backend.monitoring import DetectorService, EpisodeGate
from inference.core import ROOT, iou
from inference.media import capture_fps
from inference.smoke_review import SmokeReview

CAMERAS = {
    "riyadh-yard": ("factory_01_metal", "exterior"),
    "riyadh-floor": ("factory_01_metal", "interior"),
    "dammam-yard": ("factory_02_plastics", "exterior"),
    "dammam-floor": ("factory_02_plastics", "interior"),
    "jeddah-yard": ("factory_03_packaging", "exterior"),
    "jeddah-floor": ("factory_03_packaging", "interior"),
}
STAGES = ("normal", "smoke", "fire", "extinguished")


def annotations():
    data = json.loads((ROOT / "datasets/rasd_labels.json").read_text(encoding="utf-8"))
    factories = {item["id"]: item for item in data["factories"]}
    return {f"{camera}-{stage}": boxes
            for camera, (factory, view) in CAMERAS.items()
            for stage, boxes in zip(STAGES, factories[factory][view], strict=True)}


def check_clip(detector, path, policy, variant, labels):
    capture = cv2.VideoCapture(str(path))
    fps = capture_fps(capture)
    review = SmokeReview() if variant == "review" else None
    gate = EpisodeGate(policy.confirm_frames, policy.rearm_seconds)
    records, times = [], []
    counts = defaultdict(int)
    frame_id = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            time = frame_id / fps
            hits, latency = detector.predict(frame, policy, review, time)
            if frame_id:
                times.append(latency)
            for kind in ("smoke", "fire"):
                counts[f"frames_with_{kind}"] += any(hit.label == kind for hit in hits)
            for hit in gate.update(hits, time):
                box = [round(x / dim, 4) for x, dim in zip(hit.xyxy, (w, h, w, h), strict=True)]
                overlaps = [iou([v * d for v, d in zip(box, (1920, 1080, 1920, 1080), strict=True)],
                                truth[1:]) for truth in labels or [] if truth[0] == hit.label]
                records.append({"class": hit.label, "confidence": round(hit.confidence, 4),
                                "box": box, "seconds": round(time, 3),
                                "best_iou": round(max(overlaps, default=0), 3) if labels is not None else None})
            frame_id += 1
    finally:
        capture.release()
    if not frame_id:
        raise RuntimeError(f"Empty video: {path}")
    return {"clip": path.stem, "frames": frame_id, "latency_ms_p50": round(median(times), 2),
            "labels": labels, "alerts": records, **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--threshold", type=float, default=.15)
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--variant", choices=("raw", "review"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--include", nargs="*", default=[])
    args = parser.parse_args()
    reviewed = annotations()
    detector = DetectorService(args.weights, use_smoke_checkpoint=args.variant == "review")
    detector.setup()
    policy = Policy(smoke_confidence=args.threshold, detail=args.detail)
    paths = [p for p in sorted(args.media.glob("*.mp4"))
             if not args.include or any(s in p.stem for s in args.include)]
    if not paths:
        parser.error("No clips matched")
    results = [check_clip(detector, path, policy, args.variant, reviewed.get(path.stem)) for path in paths]
    args.output.write_text(json.dumps({"variant": args.variant, "policy": policy.model_dump(),
                                      "weights": detector.weights.name, "clips": results}, indent=2), encoding="utf-8")
    for clip in results:
        print(clip["clip"], [(r["class"], r["confidence"], r["best_iou"]) for r in clip["alerts"]],
              f"p50={clip['latency_ms_p50']}ms", flush=True)


if __name__ == "__main__":
    main()

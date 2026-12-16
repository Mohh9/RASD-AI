import argparse
import json
from collections import Counter
from pathlib import Path

import yaml

from datasets.prepare import read_yolo
from inference.core import CLASSES, Detector, iou
from inference.media import read_image


def evaluate(detector, prepared, split, confidence, overlap):
    root = Path(prepared).resolve()
    index = json.loads((root / "audit.json").read_text(encoding="utf-8"))
    sources = {rec["id"]: rec for rec in index["records"]}
    totals = {label: Counter(tp=0, fp=0, fn=0) for label in CLASSES}
    frames, negative_frames, negative_alert_frames = 0, 0, 0
    samples = []
    for path in sorted((root / "images" / split).glob("*.*")):
        frame = read_image(path)
        height, width = frame.shape[:2]
        truth = {label: [] for label in CLASSES}
        for line in read_yolo(root / "labels" / split / (path.stem + ".txt")):
            label, x, y, w, h = map(float, line.split())
            truth[CLASSES[int(label)]].append(
                ((x-w/2)*width, (y-h/2)*height, (x+w/2)*width, (y+h/2)*height)
            )
        hits, _ = detector.predict(frame, confidence)
        frames += 1
        negative = not any(truth.values())
        if negative:
            negative_frames += 1
            negative_alert_frames += bool(hits)
        for detection in hits:
            boxes = truth[detection.label]
            overlaps = [iou(detection.xyxy, b) for b in boxes]
            best = max(range(len(overlaps)), key=overlaps.__getitem__) if boxes else None
            if best is not None and overlaps[best] >= overlap:
                boxes.pop(best)
                totals[detection.label]["tp"] += 1
            else:
                totals[detection.label]["fp"] += 1
        for label, remaining in truth.items():
            totals[label]["fn"] += len(remaining)
        samples.append({
            "source": sources[path.stem]["original"], "negative": negative,
            "negative_kind": sources[path.stem]["negative_kind"],
            "detections": [detection.json() for detection in hits],
        })
    if not frames:
        raise ValueError(f"No {split} images")
    for count in totals.values():
        count["precision"] = count["tp"] / max(1, count["tp"] + count["fp"])
        count["recall"] = count["tp"] / max(1, count["tp"] + count["fn"])
    return {"split": split, "model": detector.weights.name, "engine": detector.engine,
            "confidence": confidence, "match_iou": overlap, "frames": frames,
            "negative_frames": negative_frames, "negative_frames_with_false_detection": negative_alert_frames,
            "classes": totals, "samples": samples}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("dataset", type=Path)
    cli.add_argument("--weights", type=Path, required=True)
    cli.add_argument("--split", choices=("val", "test"), default="test")
    cli.add_argument("--conf", type=float, default=0.30)
    cli.add_argument("--iou", type=float, default=0.50)
    cli.add_argument("--device", default="auto")
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--ap", action="store_true", help="Also run Ultralytics AP for a trusted .pt checkpoint")
    a = cli.parse_args()
    detector = Detector(a.weights, a.device)
    report = evaluate(detector, a.dataset, a.split, a.conf, a.iou)
    if a.ap:
        if not hasattr(detector, "yolo"):
            cli.error("--ap requires local Ultralytics .pt weights")
        from training.train import metric_summary
        config = a.dataset / "data.yaml"
        if a.split not in yaml.safe_load(config.read_text(encoding="utf-8")):
            cli.error(f"No configured {a.split} split")
        metrics = detector.yolo.val(data=str(config.resolve()), split=a.split, device=detector.device,
                                   workers=0, imgsz=detector.size, plots=False,
                                   project=str(a.output.parent / "evaluation"), name=a.output.stem)
        report["ultralytics_ap"] = metric_summary(metrics)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "samples"}, indent=2))


if __name__ == "__main__":
    main()

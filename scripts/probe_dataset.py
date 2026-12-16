import argparse
import json
from pathlib import Path

from inference.core import Detector
from inference.media import read_image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    model = Detector(device=args.device)
    print(f"{model.engine} | {model.size} px | {model.names}", flush=True)
    report = []
    for file in sorted(args.dataset.glob("*/*/*.png")):
        detections, latency = model.predict(read_image(file), 0.075)
        row = {"image": file.relative_to(args.dataset).as_posix(),
               "latency_ms": round(latency, 2),
               "detections": [d.json() for d in detections[:10]]}
        report.append(row)
        print(row["image"], [(d.label, round(d.confidence, 2)) for d in detections[:5]], flush=True)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

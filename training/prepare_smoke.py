"""Build a repeatable small-plume and hard-negative fine-tuning dataset."""

import argparse
import random
import shutil
from pathlib import Path

import cv2
import yaml

from inference.core import Detector
from inference.media import read_image, write_image


def read_labels(path):
    return [tuple(map(float, line.split())) for line in path.read_text().splitlines() if line.strip()]


def crop_labels(labels, crop, shape):
    x1, y1, x2, y2 = crop
    height, width = shape[:2]
    mapped = []
    for label, x, y, w, h in labels:
        left, right = (x-w/2)*width, (x+w/2)*width
        top, bottom = (y-h/2)*height, (y+h/2)*height
        a, b, c, d = max(left, x1), max(top, y1), min(right, x2), min(bottom, y2)
        if c <= a or d <= b or (c-a)*(d-b) < (right-left)*(bottom-top)*.30:
            continue
        mapped.append((int(label), ((a+c)/2-x1)/(x2-x1), ((b+d)/2-y1)/(y2-y1),
                       (c-a)/(x2-x1), (d-b)/(y2-y1)))
    return mapped


def focus_crop(frame, box, rng):
    height, width = frame.shape[:2]
    left, top, right, bottom = box
    crop_w = min(width, max(round(right-left)+6, round(width*rng.uniform(.42, .69))))
    crop_h = min(height, max(round(bottom-top)+6, round(height*rng.uniform(.43, .73))))
    x = min(width-crop_w, max(0, round((left+right-crop_w)/2)))
    y = min(height-crop_h, max(0, round((top+bottom-crop_h)/2)))
    return x, y, x+crop_w, y+crop_h


def build(source, destination, weights):
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    for directory in ("images", "labels"):
        shutil.copytree(source / directory, destination / directory,
                        ignore=shutil.ignore_patterns("*.cache"))
    detector = Detector(weights, "auto")
    rng = random.Random(831)
    images = sorted((source / "images/train").glob("*.jpg"))
    rng.shuffle(images)
    samples = {"smoke": 0, "negative": 0}
    for path in images:
        labels = read_labels(source / "labels/train" / (path.stem + ".txt"))
        frame = None
        if not labels and samples["negative"] < 100:
            frame = read_image(path)
            hits, _ = detector.predict(frame, .16)
            hit = next((hit for hit in hits if hit.label == "smoke"), None)
            if hit is None:
                continue
            kind, box = "negative", hit.xyxy
        elif labels and samples["smoke"] < 300:
            plumes = [label for label in labels if label[0] == 0 and label[3]*label[4] <= .18]
            if not plumes:
                continue
            frame = read_image(path)
            h, w = frame.shape[:2]
            _, x, y, bw, bh = rng.choice(plumes)
            box = ((x-bw/2)*w, (y-bh/2)*h, (x+bw/2)*w, (y+bh/2)*h)
            kind = "smoke"
        else:
            continue
        crop = focus_crop(frame, box, rng)
        selected = crop_labels(labels, crop, frame.shape)
        if kind == "smoke" and not any(row[0] == 0 for row in selected):
            continue
        a, b, c, d = crop
        name = "smoke_focus_" + path.stem
        write_image(destination / "images/train" / (name + ".jpg"),
                    cv2.resize(frame[b:d, a:c], (512, 512), interpolation=cv2.INTER_AREA))
        (destination / "labels/train" / (name + ".txt")).write_text(
            "".join(f"{i} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for i, x, y, w, h in selected))
        samples[kind] += 1
    config = yaml.safe_load((source / "data.yaml").read_text())
    config["path"] = destination.resolve().as_posix()
    (destination / "data.yaml").write_text(yaml.safe_dump(config))
    (destination / "build_summary.yaml").write_text(yaml.safe_dump(samples))
    print(samples, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--weights", type=Path, required=True)
    options = parser.parse_args()
    build(options.source, options.destination, options.weights)

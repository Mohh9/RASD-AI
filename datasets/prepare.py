import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import shutil

from PIL import Image, ImageOps, UnidentifiedImageError
import yaml

from inference.media import IMAGE_EXTENSIONS

STAGES = ("01_normal.png", "02_smoke.png", "03_fire.png", "04_extinguished.png")
SPLITS = ("train", "val", "test")
CLASSES = {"smoke": 0, "fire": 1}
DEFAULT_LABELS = Path(__file__).with_name("rasd_labels.json")


def image_fingerprints(path):
    with Image.open(path) as image:
        image.verify()
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        content_id = hashlib.sha256(rgb.tobytes()).hexdigest()
        small = list(ImageOps.grayscale(rgb).resize((9, 8), Image.Resampling.LANCZOS).get_flattened_data())
        dhash = 0
        for row in range(8):
            for col in range(8):
                dhash = (dhash << 1) | int(small[row*9+col] > small[row*9+col+1])
        return rgb.size, content_id, dhash


def convert_boxes(boxes, width, height):
    result = []
    for label, x1, y1, x2, y2 in boxes:
        if label not in CLASSES or not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError(f"Invalid reviewed box: {label, x1, y1, x2, y2}")
        values = ((x1+x2)/(2*width), (y1+y2)/(2*height), (x2-x1)/width, (y2-y1)/height)
        result.append(f"{CLASSES[label]} " + " ".join(f"{value:.7f}" for value in values))
    return result


def read_yolo(path):
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 5:
            raise ValueError(f"Invalid YOLO detection row in {path}")
        class_id = int(fields[0])
        x, y, w, h = map(float, fields[1:])
        if class_id not in CLASSES.values() or not (
            w > 0 and h > 0 and -1e-6 <= x-w/2 <= x+w/2 <= 1+1e-6
            and -1e-6 <= y-h/2 <= y+h/2 <= 1+1e-6
        ):
            raise ValueError(f"Invalid normalized YOLO coordinates in {path}")
        lines.append(line.strip())
    return lines


def load_records(source, labels, extra):
    records = []
    for factory in json.loads(labels.read_text(encoding="utf-8"))["factories"]:
        for camera in ("exterior", "interior"):
            for filename, boxes in zip(STAGES, factory[camera], strict=True):
                path = (source / factory["id"] / camera / filename).resolve()
                records.append({"path": path, "scene": factory["id"], "split": factory["split"],
                                "boxes": boxes, "footage": "synthetic"})
    if extra:
        for rec in json.loads(extra.read_text(encoding="utf-8")):
            if rec.get("reviewed") is not True:
                raise ValueError("External records require reviewed=true")
            rec["path"] = (extra.parent / rec["path"]).resolve()
            if "yolo" in rec:
                rec["yolo"] = (extra.parent / rec["yolo"]).resolve()
            elif "boxes" not in rec:
                raise ValueError("External records require YOLO labels or explicit boxes, including []")
            records.append(rec)
    return records


def prepare(source, labels, destination, extra=None):
    if destination.exists():
        raise FileExistsError(f"Choose a new prepared folder: {destination}")
    records = load_records(source, labels, extra)
    seen_scenes, seen_content = {}, {}
    hashes, accepted, corrupt, duplicates, similar = [], [], [], [], []
    for rec in records:
        path, group, split = rec["path"], rec["scene"], rec["split"]
        if not group or split not in SPLITS:
            raise ValueError(f"A scene ID and known split are required: {path}")
        if seen_scenes.setdefault(group, split) != split:
            raise ValueError(f"Scene leakage: {group} is assigned to multiple splits")
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            raise ValueError(f"Unsupported image format: {path}")
        try:
            dimensions, digest, dhash = image_fingerprints(path)
        except (OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError):
            corrupt.append(str(path))
            continue
        lines = read_yolo(rec["yolo"]) if "yolo" in rec else convert_boxes(rec["boxes"], *dimensions)
        if digest in seen_content:
            earlier = seen_content[digest]
            if earlier["split"] != split:
                raise ValueError(f"Exact duplicate across splits: {path} vs {earlier['path']}")
            if earlier["lines"] != lines:
                raise ValueError(f"Conflicting labels for exact duplicates: {path} vs {earlier['path']}")
            duplicates.append(str(path))
            continue
        seen_content[digest] = {"path": str(path), "split": split, "lines": lines}
        for old_hash, old_split, old_path in hashes:
            if split != old_split and (old_hash ^ dhash).bit_count() <= 2:
                similar.append([str(path), str(old_path)])
        hashes.append((dhash, split, path))
        accepted.append((rec, digest, lines))
    if similar:
        raise ValueError("Potential near-duplicate leakage across splits; review these pairs: " + str(similar[:10]))
    for split in SPLITS:
        for suffix in ("images", "labels"):
            (destination / suffix / split).mkdir(parents=True, exist_ok=True)
    counts, classes, negative_kinds = Counter(), Counter(), Counter()
    provenance = []
    for index, (rec, digest, lines) in enumerate(accepted):
        path, split = rec["path"], rec["split"]
        stem = f"{index:05d}_{digest[:12]}"
        image = destination / "images" / split / (stem + path.suffix.lower())
        shutil.copy2(path, image)
        (destination / "labels" / split / (stem + ".txt")).write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8",
        )
        counts[split] += 1
        classes.update(f"{split}:{line.split()[0]}" for line in lines)
        if not lines:
            negative_kinds[rec.get("negative_kind", "normal_or_post_fire")] += 1
        provenance.append({"id": stem, "original": str(path), "scene": rec["scene"],
                           "footage": rec["footage"], "split": split, "pixel_sha256": digest,
                           "negative_kind": rec.get("negative_kind")})
    config = {"path": destination.resolve().as_posix(), "train": "images/train", "val": "images/val",
              "names": {0: "smoke", 1: "fire"}}
    if counts["test"]:
        config["test"] = "images/test"
    (destination / "data.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    report = {"splits": dict(counts), "box_counts": dict(classes), "negative_types": dict(negative_kinds),
              "corrupt_or_missing": corrupt, "duplicate_images_skipped": duplicates,
              "scene_assignments": seen_scenes, "records": provenance}
    (destination / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "records"}, indent=2))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("dataset", type=Path, help="Extracted RASD asset directory")
    cli.add_argument("destination", type=Path, help="New prepared-data directory")
    cli.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    cli.add_argument("--extra", type=Path, help="Optional reviewed real image / extracted frame JSON manifest")
    args = cli.parse_args()
    prepare(args.dataset, args.labels, args.destination, args.extra)


if __name__ == "__main__":
    main()

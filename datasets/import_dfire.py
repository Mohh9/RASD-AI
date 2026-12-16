"""Build a deterministic local D-Fire subset from verified parquet shards."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import random

from PIL import Image
import pyarrow.parquet as parquet
import yaml

TRAIN_COUNTS = {"smoke": 440, "fire": 320, "both": 420, "negative": 420}
TEST_COUNTS = {"smoke": 90, "fire": 48, "both": 90, "negative": 90}
VAL_COUNTS = {"smoke": 70, "fire": 36, "both": 70, "negative": 72}


def category(label):
    classes = {int(line.split()[0]) for line in label.splitlines() if line.strip()}
    return {(): "negative", (0,): "smoke", (1,): "fire", (0, 1): "both"}[tuple(sorted(classes))]


def index_sources(files):
    for path in files:
        rows = parquet.ParquetFile(path)
        index = 0
        for batch in rows.iter_batches(columns=["filename", "label"], batch_size=256):
            for row in batch.to_pylist():
                yield path, index, row["filename"], category(row["label"] or "")
                index += 1


def group(name):
    stem = Path(name).stem
    prefix = stem.rstrip("0123456789")
    return prefix, int(stem[len(prefix):]) // 320


def select(records, targets, rng):
    pools = {key: {} for key in targets}
    for row in records:
        pools[row[3]].setdefault(group(row[2]), []).append(row)
    result = []
    for key, quota in targets.items():
        blocks = list(pools[key].values())
        rng.shuffle(blocks)
        for block in blocks:
            rng.shuffle(block)
        picked = 0
        depth = 0
        while picked < quota and any(len(block) > depth for block in blocks):
            for block in blocks:
                if len(block) > depth:
                    result.append(block[depth])
                    picked += 1
                if picked == quota:
                    break
            depth += 1
    return result


def build(shards, destination):
    if destination.exists():
        raise FileExistsError(destination)
    files = sorted(shards.glob("*.parquet"))
    sources = list(index_sources(files))
    holdout = [row for row in sources if row[0].name.startswith("test")]
    holdout_groups = {group(row[2]) for row in holdout}
    train = [row for row in sources if row[0].name.startswith("train")
             and group(row[2]) not in holdout_groups]
    # Conservatively allocate whole contiguous ID blocks from publisher test shards.
    # D-Fire does not supply verified original scene IDs for all web images.
    blocks = sorted(holdout_groups)
    rng = random.Random(42)
    rng.shuffle(blocks)
    val_groups = set(blocks[::3])
    selections = {
        "train": select(train, TRAIN_COUNTS, rng),
        "val": select((r for r in holdout if group(r[2]) in val_groups), VAL_COUNTS, rng),
        "test": select((r for r in holdout if group(r[2]) not in val_groups), TEST_COUNTS, rng),
    }
    for split in selections:
        for kind in ("images", "labels"):
            (destination / kind / split).mkdir(parents=True, exist_ok=True)
    lookup = {(row[0], row[1]): split for split, rows in selections.items() for row in rows}
    seen = set()
    report = {split: Counter() for split in selections}
    for path in files:
        index = 0
        for batch in parquet.ParquetFile(path).iter_batches(batch_size=32):
            for row in batch.to_pylist():
                split = lookup.get((path, index))
                index += 1
                if not split:
                    continue
                data = row["image"]["bytes"]
                label = row["label"] or ""
                try:
                    with Image.open(BytesIO(data)) as image:
                        rgb = image.convert("RGB")
                except OSError:
                    report[split]["corrupt"] += 1
                    continue
                digest = sha256(rgb.tobytes()).hexdigest()
                if digest in seen:
                    report[split]["duplicates"] += 1
                    continue
                seen.add(digest)
                stem = Path(row["filename"]).stem
                rgb.thumbnail((960, 960), Image.Resampling.LANCZOS)
                rgb.save(destination / "images" / split / f"{stem}.jpg", quality=92)
                (destination / "labels" / split / f"{stem}.txt").write_text(label, encoding="utf-8")
                report[split][category(label)] += 1
        print(path.name, flush=True)
    config = {"path": destination.resolve().as_posix(), "train": "images/train",
              "val": "images/val", "test": "images/test", "names": {0: "smoke", 1: "fire"}}
    (destination / "data.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    (destination / "sampling.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shards", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.shards, args.destination)

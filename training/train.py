import argparse
import json
import os
from pathlib import Path
import shutil

import yaml

from inference.core import ROOT, choose_torch_device


def metric_summary(metrics):
    return {
        "precision": float(metrics.box.mp), "recall": float(metrics.box.mr),
        "mAP50": float(metrics.box.map50), "mAP50-95": float(metrics.box.map),
        "per_class_mAP50-95": {metrics.names[i]: float(v) for i,v in enumerate(metrics.box.maps)},
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--base", type=Path, required=True,
                   help="Explicit trusted local Ultralytics checkpoint")
    p.add_argument("--device", default="auto")
    p.add_argument("--epochs", type=int, default=60)
    p.add_argument("--patience", type=int, default=12)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--batch", type=int)
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--run", default="rasd_v1")
    p.add_argument("--export", type=Path, default=ROOT / "models/rasd_v1.pt")
    a = p.parse_args()
    data_path = a.data.resolve(strict=True)
    base_path = a.base.resolve(strict=True)
    if a.export.exists():
        raise SystemExit("Export already exists. Pass a new --export path to preserve the checkpoint.")
    run_path = ROOT / "outputs/training" / a.run
    if run_path.exists():
        raise SystemExit("Training run exists. Choose a new --run name.")
    with data_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "outputs/yolo-config"))
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    os.environ["YOLO_OFFLINE"] = "true"
    from ultralytics import YOLO, settings
    settings.update({"sync": False})
    device = choose_torch_device(a.device)
    batch = a.batch or (4 if device in ("cpu", "mps") else 8)
    model = YOLO(str(base_path), task="detect")
    model.train(
        data=str(data_path), device=device, epochs=a.epochs, patience=a.patience,
        batch=batch, imgsz=a.imgsz, workers=a.workers, seed=42, deterministic=True,
        project=str(run_path.parent), name=run_path.name, save=True, save_period=10,
        plots=True, amp=False, mosaic=0.0, mixup=0.0, cache=False,
    )
    best = Path(model.trainer.best)
    if not best.is_file():
        raise RuntimeError("Training did not produce a best checkpoint")
    result = YOLO(str(best))
    report = {}
    for split in ("val", "test"):
        if split not in data:
            continue
        metrics = result.val(data=str(data_path), split=split, imgsz=a.imgsz, device=device,
                             workers=a.workers, project=str(run_path), name=split, plots=True)
        report[split] = metric_summary(metrics)
    a.export.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, a.export)
    (run_path / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

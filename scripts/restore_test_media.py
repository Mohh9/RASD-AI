"""Restore curated synthetic test media without registering operational sources."""
import argparse
import json
from pathlib import Path
import shutil

import cv2

from inference.core import ROOT
from inference.media import read_image, write_image

SITES = {
    "riyadh": ("الرياض", "مصانع رواسي المعادن", "ساحة التحميل", "صالة تشكيل المعادن"),
    "dammam": ("الدمام", "لدائن الخليج المتقدمة", "أرصفة التحميل", "صالة القولبة"),
    "jeddah": ("جدة", "تغليف الساحل", "ساحة الشحن", "صالة إنتاج العبوات"),
}
STAGES = {
    "normal": ("الوضع الطبيعي", "01_normal.png"),
    "smoke": ("دخان مبكر", "02_smoke.png"),
    "fire": ("حريق مبكر", "03_fire.png"),
    "extinguished": ("بعد الإطفاء", "04_extinguished.png"),
    "visible-smoke": ("دخان واضح", None),
    "developed": ("حريق متطور", None),
}


def endpoint(clip):
    capture = cv2.VideoCapture(str(clip))
    try:
        capture.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) - 2))
        ok, frame = capture.read()
        if not ok:
            raise ValueError(f"Unable to read preview frame: {clip}")
        return frame
    finally:
        capture.release()


def prepare(dataset, archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    source_sites = json.loads((archive / "sites.json").read_text(encoding="utf-8-sig"))
    catalog = []
    for site in source_sites:
        city, facility, yard, floor = SITES[site["id"]]
        for camera, name in zip(site["cameras"], (yard, floor), strict=True):
            records = []
            for key, (label, image) in STAGES.items():
                stem = f'{camera["id"]}-{key}'
                clip = archive / "videos" / f"{stem}.mp4"
                if not clip.is_file():
                    continue
                img = (read_image(dataset / site["factory"] / camera["folder"] / image)
                       if image else endpoint(clip))
                scaled = cv2.resize(img, (960, 540), interpolation=cv2.INTER_AREA)
                write_image(destination / f"{stem}.jpg", scaled)
                shutil.copyfile(clip, destination / clip.name)
                records.append({"id": stem, "label": label, "image": f"{stem}.jpg", "file": clip.name})
            catalog.append({"id": camera["id"], "code": camera["code"], "city": city,
                            "facility": facility, "camera": name, "scenes": records})
    (destination / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(catalog)} cameras, {sum(len(camera['scenes']) for camera in catalog)} scenes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--destination", type=Path, default=ROOT / "frontend/demo")
    args = parser.parse_args()
    prepare(args.dataset, args.archive, args.destination)

"""Build browser-ready videos and preview stills from the supplied RASD images."""
import argparse
import json
from pathlib import Path

import cv2

from inference.core import ROOT
from inference.media import read_image, write_image

MEDIA = ROOT / "demo" / "videos"
STAGES = {
    "normal": "01_normal.png", "smoke": "02_smoke.png",
    "fire": "03_fire.png", "extinguished": "04_extinguished.png",
}
SIZE = (960, 540)
RATE = 15


def read_frame(path):
    return cv2.resize(read_image(path), SIZE, interpolation=cv2.INTER_AREA)


def build(dataset):
    sites = json.loads((ROOT / "demo/sites.json").read_text(encoding="utf-8-sig"))
    for site in sites:
        for camera in site["cameras"]:
            source = dataset / site["factory"] / camera["folder"]
            normal = read_frame(source / STAGES["normal"])
            write_image(MEDIA / f'{camera["id"]}.jpg', normal)
            for stage, name in STAGES.items():
                endpoint = read_frame(source / name)
                path = MEDIA / f'{camera["id"]}-{stage}.mp4'
                temporary = path.with_suffix(".tmp.mp4")
                video = cv2.VideoWriter(
                    str(temporary), cv2.VideoWriter_fourcc(*"mp4v"), RATE, SIZE,
                )
                if not video.isOpened():
                    video.release()
                    raise RuntimeError("The local OpenCV MP4 encoder could not open")
                try:
                    for index in range(6 * RATE):
                        alpha = min(1.0, max(0.0, (index / RATE - 1.0) / 2.0))
                        video.write(cv2.addWeighted(normal, 1-alpha, endpoint, alpha, 0))
                finally:
                    video.release()
                temporary.replace(path)
            print(f'{site["city"]} / {camera["name"]} - 4 clips', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    build(parser.parse_args().dataset)


if __name__ == "__main__":
    main()

"""Create clearly marked synthetic still-frame animations for model demos."""
import argparse
from pathlib import Path

import cv2

from inference.media import read_image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sequence", type=Path)
    parser.add_argument("stage", choices=["normal", "smoke", "fire"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--endpoint", type=Path, help="Optional separately generated stage image")
    parser.add_argument("--crop", nargs=4, type=float, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="Fixed normalized crop applied to the entire clip")
    args = parser.parse_args()
    first = read_image(args.sequence / "01_normal.png")
    filename = {"normal": "01_normal.png", "smoke": "02_smoke.png", "fire": "03_fire.png"}[args.stage]
    last = read_image(args.endpoint or args.sequence / filename)
    if args.crop:
        left, top, right, bottom = args.crop
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            parser.error("Crop must be a non-empty normalized rectangle")
        cropped = []
        for image in (first, last):
            h, w = image.shape[:2]
            cropped.append(image[round(top*h):round(bottom*h), round(left*w):round(right*w)])
        first, last = cropped
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fps = 15
    width, height = 1280, 720
    first, last = (cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
                   for image in (first, last))
    writer = cv2.VideoWriter(str(args.output), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError("MP4 encoder was unavailable")
    try:
        for index in range(7 * fps):
            alpha = min(1, max(0, (index / fps - 1) / 2.5))
            frame = cv2.addWeighted(first, 1-alpha, last, alpha, 0)
            writer.write(frame)
    finally:
        writer.release()


if __name__ == "__main__":
    main()

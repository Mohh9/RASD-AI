import argparse
import json
from pathlib import Path

from inference.media import capture_fps, open_capture, write_image


def extract(video, destination, scene, interval, footprint, maximum):
    if interval <= 0 or maximum < 1 or not scene:
        raise ValueError("Set a scene ID, positive interval and positive maximum frame count")
    if destination.exists():
        raise FileExistsError(f"Choose a new frame directory: {destination}")
    capture = open_capture(video)
    fps = capture_fps(capture)
    step = max(1, round(fps * interval))
    records = []
    destination.mkdir(parents=True)
    try:
        frame_no = 0
        while len(records) < maximum:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_no % step == 0:
                name = f"frame_{frame_no:07d}.png"
                write_image(destination / name, frame)
                records.append({"path": name, "video": str(video), "scene": scene,
                                "footage": footprint, "source_seconds": frame_no/fps,
                                "reviewed": False})
            frame_no += 1
    finally:
        capture.release()
    if not records:
        raise RuntimeError(f"No frames extracted from {video}")
    (destination / "review_queue.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    return len(records)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--scene", required=True)
    p.add_argument("--interval", type=float, default=2)
    p.add_argument("--max-frames", type=int, default=200)
    p.add_argument("--footage", choices=("real", "synthetic"), required=True)
    a = p.parse_args()
    print(f"Extracted {extract(a.video, a.destination, a.scene, a.interval, a.footage, a.max_frames)} frames")


if __name__ == "__main__":
    main()

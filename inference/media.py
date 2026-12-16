from datetime import datetime, timezone
from pathlib import Path
import math

import cv2

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".m4v"}


def read_image(path):
    import numpy as np
    frame = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError(f"Cannot decode image: {path}")
    return frame


def write_image(path, frame):
    ok, data = cv2.imencode(Path(path).suffix, frame)
    if not ok:
        raise ValueError(f"Cannot encode image: {path}")
    data.tofile(path)


def open_capture(source):
    if isinstance(source, int):
        capture = cv2.VideoCapture(source)
    elif str(source).lower().startswith(("rtsp://", "rtsps://")):
        capture = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG, [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
        ])
    else:
        path = Path(source).resolve(strict=True)
        capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        capture.release()
        raise RuntimeError("Unable to open video source")
    return capture


def capture_fps(capture):
    value = capture.get(cv2.CAP_PROP_FPS)
    return value if math.isfinite(value) and 1 <= value <= 240 else 15.0


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

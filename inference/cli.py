import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from inference.core import BASELINE, Confirmation, Detector, annotate
from inference.media import IMAGE_EXTENSIONS, capture_fps, open_capture, read_image, utc_now, write_image


def process(detector, source, output, confidence, confirm_frames, show, max_frames, provenance):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = {"engine": detector.engine, "model": detector.weights.name,
               "input_size": detector.size, "confidence_threshold": confidence,
               "confirmation_frames": confirm_frames, "footage": provenance, "events": []}
    if isinstance(source, Path) and source.suffix.lower() in IMAGE_EXTENSIONS:
        frame = read_image(source)
        for _ in range(3):
            detector.predict(frame, confidence)
        detections, latency = detector.predict(frame, confidence)
        summary.update(frame_count=1, detections=[d.json() for d in detections],
                       inference_ms=round(latency, 3), measured_at=utc_now())
        write_image(output, annotate(frame, detections, latency, 0, summary["measured_at"]))
        return summary

    capture = open_capture(source)
    source_fps = capture_fps(capture)
    track = Confirmation(confirm_frames)
    latencies, detections_by_class = [], Counter()
    writer = None
    started = None
    frames = 0
    try:
        while not max_frames or frames < max_frames:
            ok, frame = capture.read()
            if not ok:
                break
            if frames == 0:
                for _ in range(3):
                    detector.predict(frame, confidence)
                writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*"mp4v"),
                                         source_fps, (frame.shape[1], frame.shape[0]))
                if not writer.isOpened():
                    raise RuntimeError(f"Unable to create output video: {output}")
                started = perf_counter()
            detections, latency = detector.predict(frame, confidence)
            latencies.append(latency)
            detections_by_class.update(d.label for d in detections)
            timestamp = utc_now()
            elapsed = frames / source_fps if isinstance(source, Path) else None
            confirmed = track.update(detections)
            fps = (frames + 1) / max(perf_counter() - started, 0.001)
            preview = annotate(frame, detections, latency, fps,
                               f"clip +{elapsed:.2f}s" if elapsed is not None else timestamp)
            for detection in confirmed:
                snap = output.with_name(f"{output.stem}_event_{len(summary['events'])+1:02d}.jpg")
                write_image(snap, preview)
                summary["events"].append({
                    **detection.json(), "timestamp_utc": timestamp,
                    "source_seconds": elapsed, "frame": frames, "snapshot": snap.name,
                })
            writer.write(preview)
            frames += 1
            if show:
                cv2.imshow("RASD | press q to stop", preview)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        capture.release()
        if writer is not None:
            writer.release()
        if show:
            cv2.destroyAllWindows()
    if frames == 0:
        raise RuntimeError("No frames decoded from the input")
    summary.update(frame_count=frames, source_fps=source_fps,
                   inference_mean_ms=round(float(np.mean(latencies)), 3),
                   inference_p95_ms=round(float(np.percentile(latencies, 95)), 3),
                   measured_pipeline_fps=round(frames / (perf_counter() - started), 2),
                   detection_boxes=dict(detections_by_class))
    return summary


def main():
    parser = argparse.ArgumentParser(description="Run local RASD detection on media")
    parser.add_argument("source", help="Image, video, webcam index or RTSP URL")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--weights", type=Path, default=BASELINE)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--conf", type=float, default=0.30)
    parser.add_argument("--confirm", type=int, default=3)
    parser.add_argument("--max-frames", type=int, default=0)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--footage", choices=["synthetic", "real", "unspecified"], default="unspecified")
    args = parser.parse_args()
    if not 0 < args.conf < 1 or args.confirm < 1 or args.max_frames < 0:
        parser.error("Invalid confidence, confirmation count or frame limit")
    value = args.source
    source = int(value) if value.isdecimal() else (
        value if value.lower().startswith(("rtsp://", "rtsps://")) else Path(value)
    )
    summary = process(Detector(args.weights, args.device), source, args.output,
                      args.conf, args.confirm, args.show, args.max_frames, args.footage)
    args.output.with_suffix(".json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

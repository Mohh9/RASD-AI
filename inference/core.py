from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter
import ast
import hashlib
import os

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "models/cctv-yolov8n.onnx"
BASELINE_SHA = "f2699b753e78be8d392bfa63e64bf102ea3ceb8b6086a59dfd8192b61a0c6fad"
CLASSES = ("smoke", "fire")
COLORS = {"smoke": (230, 195, 99), "fire": (51, 103, 255)}


@dataclass(frozen=True)
class Detection:
    label: str
    confidence: float
    xyxy: tuple[int, int, int, int]

    def json(self):
        return asdict(self)


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = w * h
    return inter / max(1, (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter)


class Confirmation:
    """Emit once per class when a spatially consistent detection persists."""
    def __init__(self, frames=3, overlap=0.2, rearm=12):
        if frames < 1 or rearm < 1:
            raise ValueError("Frame counts must be positive")
        self.frames = frames
        self.overlap = overlap
        self.rearm = rearm
        self.previous = defaultdict(list)
        self.active = set()
        self.missing = defaultdict(int)

    def update(self, detections):
        current = defaultdict(list)
        events = []
        for label in CLASSES:
            hits = sorted(
                (d for d in detections if d.label == label),
                key=lambda d: d.confidence, reverse=True,
            )
            prior = self.previous[label].copy()
            for item in hits:
                scores = [iou(item.xyxy, old.xyxy) for old, _ in prior]
                best = max(range(len(scores)), key=scores.__getitem__) if scores else None
                count = 1
                if best is not None and scores[best] >= self.overlap:
                    count += prior.pop(best)[1]
                current[label].append((item, count))
                if count >= self.frames and label not in self.active:
                    self.active.add(label)
                    events.append(item)
            self.missing[label] = 0 if hits else self.missing[label] + 1
            if self.missing[label] >= self.rearm:
                self.active.discard(label)
        self.previous = current
        return events


def choose_torch_device(requested):
    import torch
    if requested == "auto":
        return "0" if torch.cuda.is_available() else (
            "mps" if torch.backends.mps.is_available() else "cpu"
        )
    return "0" if requested in ("cuda", "cuda:0") else requested


class Detector:
    def __init__(self, weights=BASELINE, device="auto", imgsz=640):
        self.weights = Path(weights).resolve(strict=True)
        if self.weights.suffix.lower() == ".onnx":
            self._load_onnx(device)
        elif self.weights.suffix.lower() == ".pt":
            os.environ.setdefault("YOLO_AUTOINSTALL", "false")
            os.environ["YOLO_OFFLINE"] = "true"
            os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "outputs/yolo-config"))
            from ultralytics import YOLO, settings
            settings.update({"sync": False})
            self.device = choose_torch_device(device)
            self.yolo = YOLO(str(self.weights), task="detect")
            self.names = {int(k): str(v).lower() for k, v in self.yolo.names.items()}
            self.size = imgsz
            runtime = f"CUDA:{self.device}" if self.device.isdecimal() else self.device.upper()
            self.engine = f"PyTorch / {runtime}"
        else:
            raise ValueError("Expected an ONNX model or a trusted local RASD .pt checkpoint")
        if sorted(self.names.values()) != sorted(CLASSES):
            raise ValueError(f"Expected exactly fire and smoke model classes, got {self.names}")

    def _load_onnx(self, device):
        import onnx
        import onnxruntime as ort
        ort.disable_telemetry_events()
        content = self.weights.read_bytes()
        if self.weights == BASELINE.resolve() and hashlib.sha256(content).hexdigest() != BASELINE_SHA:
            raise ValueError("Baseline checkpoint hash mismatch")
        graph = onnx.load_model_from_string(content)
        # Bundled ONNX has no subgraphs, custom operator domains or external data.
        if graph.functions or any(
            node.domain not in ("", "ai.onnx") or any(
                a.type in (onnx.AttributeProto.GRAPH, onnx.AttributeProto.GRAPHS)
                for a in node.attribute
            ) for node in graph.graph.node
        ) or any(t.data_location == onnx.TensorProto.EXTERNAL for t in graph.graph.initializer):
            raise ValueError("Expected a self-contained ONNX graph using standard operators")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        if device not in ("auto", "cpu", "cuda", "cuda:0", "0"):
            raise ValueError("ONNX uses CPU or CUDA. Use a trusted .pt model for MPS.")
        want_cuda = device != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers()
        if want_cuda:
            import torch
            want_cuda = torch.cuda.is_available()
        self.session = ort.InferenceSession(content, sess_options=options, providers=(
            ["CUDAExecutionProvider", "CPUExecutionProvider"] if want_cuda else ["CPUExecutionProvider"]
        ))
        provider = self.session.get_providers()[0]
        if device not in ("auto", "cpu") and provider != "CUDAExecutionProvider":
            raise RuntimeError("CUDA was requested but ONNX Runtime did not load its CUDA provider")
        self.engine = f"ONNX Runtime / {provider}"
        model_input = self.session.get_inputs()[0]
        self.input_name = model_input.name
        _, channels, height, width = model_input.shape
        if channels != 3 or height != width or not isinstance(width, int):
            raise ValueError(f"Expected fixed square NCHW input, got {model_input.shape}")
        self.size = width
        meta = self.session.get_modelmeta().custom_metadata_map
        self.names = {int(k): str(v).lower() for k, v in ast.literal_eval(meta["names"]).items()}

    def predict(self, frame, confidence, *, detail=False, label=None):
        started = perf_counter()
        fixed_input = hasattr(self, "session")
        detail_size = max(self.size, 960) if detail and not fixed_input else self.size
        detections = self._predict(frame, confidence, detail_size, label)
        if detail and fixed_input:
            height, width = frame.shape[:2]
            tile_w, tile_h = round(width * 0.62), round(height * 0.68)
            for y in (0, height - tile_h):
                for x in (0, width - tile_w):
                    for hit in self._predict(frame[y:y+tile_h, x:x+tile_w], confidence, self.size, label):
                        x1, y1, x2, y2 = hit.xyxy
                        detections.append(Detection(hit.label, hit.confidence,
                                                    (x1+x, y1+y, x2+x, y2+y)))
            detections = merge_tiles(detections)
        return detections, (perf_counter() - started) * 1000

    def _predict(self, frame, confidence, size, label=None):
        if hasattr(self, "session"):
            detections = self._onnx_predict(frame, confidence)
        else:
            result = self.yolo.predict(
                frame, conf=confidence, imgsz=size, device=self.device, verbose=False,
                classes=[key for key, name in self.names.items() if name == label] if label else None,
            )[0]
            detections = [
                Detection(self.names[int(row[-1])], float(row[-2]), tuple(round(x) for x in row[:4]))
                for row in result.boxes.data.detach().cpu().tolist()
            ]
        return [hit for hit in detections if hit.label == label] if label else detections

    def _onnx_predict(self, frame, confidence):
        height, width = frame.shape[:2]
        scale = min(self.size / width, self.size / height)
        w, h = round(width * scale), round(height * scale)
        x, y = (self.size - w) // 2, (self.size - h) // 2
        padded = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        padded[y:y+h, x:x+w] = cv2.resize(frame, (w, h))
        tensor = np.ascontiguousarray(padded[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32)
        tensor *= 1 / 255
        pred = self.session.run(None, {self.input_name: tensor})[0]
        if pred.ndim != 3 or pred.shape[1] != 4 + len(self.names):
            raise ValueError(f"Unexpected YOLOv8 output shape {pred.shape}")
        candidates = pred[0].T
        detections = []
        for class_id, label in self.names.items():
            scores = candidates[:, 4+class_id]
            selected = scores >= confidence
            boxes = candidates[selected, :4].copy()
            scores = scores[selected]
            boxes[:, :2] -= boxes[:, 2:] / 2
            if not len(boxes):
                continue
            for index in cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), confidence, 0.45, top_k=300):
                left, top, box_w, box_h = boxes[int(index)]
                coords = np.array([(left-x)/scale, (top-y)/scale,
                                   (left+box_w-x)/scale, (top+box_h-y)/scale])
                coords = np.clip(coords, (0, 0, 0, 0), (width-1, height-1, width-1, height-1))
                bbox = tuple(int(round(v)) for v in coords)
                if bbox[2] > bbox[0] and bbox[3] > bbox[1]:
                    detections.append(Detection(label, float(scores[int(index)]), bbox))
        return sorted(detections, key=lambda d: d.confidence, reverse=True)


def merge_tiles(detections):
    kept = []
    for hit in sorted(detections, key=lambda item: item.confidence, reverse=True):
        if any(hit.label == old.label and iou(hit.xyxy, old.xyxy) >= 0.45 for old in kept):
            continue
        kept.append(hit)
    return kept


def annotate(frame, detections, latency, fps, stamp):
    out = frame.copy()
    for d in detections:
        x1, y1, x2, y2 = d.xyxy
        color = COLORS[d.label]
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        cv2.putText(out, f"{d.label.upper()} {d.confidence:.0%}", (x1, max(22, y1-6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2, cv2.LINE_AA)
    cv2.rectangle(out, (0, 0), (min(660, out.shape[1]), 34), (23, 20, 19), -1)
    cv2.putText(out, f"{stamp} | {latency:.1f} ms | {fps:.1f} FPS", (9, 23),
                cv2.FONT_HERSHEY_SIMPLEX, 0.58, (240, 240, 240), 1, cv2.LINE_AA)
    return out

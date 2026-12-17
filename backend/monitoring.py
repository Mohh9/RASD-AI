"""Threaded source supervision and class-specific incident confirmation."""

from collections import defaultdict, deque
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic, perf_counter
from uuid import uuid4
import os

import cv2

from inference.core import BASELINE, CLASSES, ROOT, Detector, iou
from inference.media import capture_fps, open_capture, utc_now
from inference.smoke_review import SmokeReview

ACTIVE = frozenset({"starting", "running", "reconnecting", "stopping"})
MAX_SESSIONS = 4
CLASS_COLORS = {"smoke": (42, 170, 251), "fire": (68, 82, 255)}


class EpisodeGate:
    """Confirm spatial continuity, suppress repeated alarms, and rearm after a quiet interval."""

    def __init__(self, frames, quiet_seconds, overlap=0.20):
        self.frames = frames
        self.quiet_seconds = quiet_seconds
        self.overlap = overlap
        self.previous = defaultdict(list)
        self.last_seen = {}
        self.active = set()

    def update(self, detections, now):
        candidates = defaultdict(list)
        events = []
        for label in CLASSES:
            hits = sorted((hit for hit in detections if hit.label == label),
                          key=lambda hit: hit.confidence, reverse=True)
            if label in self.last_seen and now - self.last_seen[label] >= self.quiet_seconds:
                self.active.discard(label)
                self.previous.pop(label, None)
            if hits:
                self.last_seen[label] = now
            previous = self.previous[label].copy()
            for hit in hits:
                scores = [iou(hit.xyxy, other.xyxy) for other, _ in previous]
                closest = max(range(len(scores)), key=scores.__getitem__) if scores else None
                count = 1
                if closest is not None and scores[closest] >= self.overlap:
                    count += previous.pop(closest)[1]
                candidates[label].append((hit, count))
                if count >= self.frames and label not in self.active:
                    self.active.add(label)
                    events.append(hit)
        self.previous = candidates
        return events

    def interrupted(self):
        self.previous.clear()


class DetectorService:
    def __init__(self, weights=None, *, use_smoke_checkpoint=True):
        v2 = ROOT / "models/rasd_v2.pt"
        self.weights = ROOT / Path(weights or os.environ.get("RASD_MODEL", str(v2 if v2.is_file() else BASELINE)))
        self.device = os.environ.get("RASD_DEVICE", "auto")
        self.model = None
        focused = ROOT / "models/rasd_smoke_focus.pt"
        self.smoke_weights = (focused if use_smoke_checkpoint and focused.is_file() and
                              self.weights.resolve() == v2.resolve() else None)
        self.smoke_model = None
        self.lock = Lock()

    def setup(self):
        with self.lock:
            if self.model is None:
                model = Detector(self.weights, self.device, imgsz=640)
                if self.smoke_weights and getattr(model, "device", "").isdecimal():
                    self.smoke_model = Detector(self.smoke_weights, self.device, imgsz=640)
                self.model = model
            return self.model.engine

    def predict(self, frame, policy, smoke_review=None, now=None):
        started = perf_counter()
        threshold = min(policy.smoke_confidence, policy.fire_confidence)
        with self.lock:
            hits, latency = self.model.predict(frame, threshold, detail=policy.detail)
            if (smoke_review is not None and not policy.detail and
                    getattr(self.model, "device", "").isdecimal()):
                detailed, _ = self.model.predict(frame, policy.smoke_confidence, detail=True, label="smoke")
                hits.extend(detailed)
        limits = {"smoke": policy.smoke_confidence, "fire": policy.fire_confidence}
        hits = [hit for hit in hits if hit.confidence >= limits[hit.label]]
        if smoke_review is None:
            return hits, latency
        reviewed = smoke_review.review(frame, hits, policy.smoke_confidence, now)
        if (self.smoke_model is not None and smoke_review.mask is not None and
                smoke_review.mask.any() and not any(hit.label == "smoke" for hit in reviewed)):
            with self.lock:
                candidates, _ = self.smoke_model.predict(frame, policy.smoke_confidence, detail=True, label="smoke")
            reviewed += smoke_review.filter(frame, candidates, policy.smoke_confidence)
        return reviewed, (perf_counter() - started)*1000

    def state(self):
        if self.model:
            return {"state": "ready", "model": self.weights.stem, "engine": self.model.engine}
        return {"state": "standby" if self.weights.is_file() else "missing",
                "model": self.weights.stem, "engine": None}


def evidence_frame(frame, hits, *, boxes):
    width = min(frame.shape[1], 1280)
    height = max(1, round(frame.shape[0] * width / frame.shape[1]))
    display = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA) if width < frame.shape[1] else frame
    if boxes and hits:
        display = display.copy()
        sx, sy = width / frame.shape[1], height / frame.shape[0]
        for hit in hits:
            x1, y1, x2, y2 = hit.xyxy
            cv2.rectangle(display, (round(x1*sx), round(y1*sy)), (round(x2*sx), round(y2*sy)),
                          CLASS_COLORS[hit.label], 3, cv2.LINE_AA)
    ok, buffer = cv2.imencode(".jpg", display, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return buffer.tobytes() if ok else None


class Session:
    def __init__(self, source, name, site, kind, camera_id, policy, detector, store):
        self.id = uuid4().hex
        self.source = source
        self.name = name
        self.site = site
        self.kind = kind
        self.camera_id = camera_id
        self.policy = policy
        self.detector = detector
        self.store = store
        self.stop = Event()
        self.lock = Lock()
        self.status = "starting"
        self.error = None
        self.frame = None
        self.index = -1
        self.latency = self.fps = self.position = self.length = None
        self.detections = []
        self.thread = Thread(target=self.run, name=f"rasd-{self.id[:8]}", daemon=True)

    def state(self):
        with self.lock:
            return {"id": self.id, "name": self.name, "site": self.site, "kind": self.kind,
                    "camera_id": self.camera_id, "status": self.status, "error": self.error,
                    "frame_index": self.index, "latency_ms": self.latency, "fps": self.fps,
                    "position_seconds": self.position, "duration_seconds": self.length,
                    "detections": self.detections}

    def set_status(self, status, error=None):
        with self.lock:
            self.status, self.error = status, error
            if status in ("reconnecting", "error"):
                self.frame = None
                self.detections = []

    def request_stop(self):
        with self.lock:
            if self.status in ACTIVE:
                self.status = "stopping"
                self.stop.set()

    def run(self):
        try:
            try:
                self.detector.setup()
            except Exception:
                self.set_status("error", "model_error")
                return
            gate = EpisodeGate(self.policy.confirm_frames, self.policy.rearm_seconds)
            delay = 1
            while not self.stop.is_set():
                try:
                    capture = open_capture(self.source)
                except (OSError, ValueError, RuntimeError, cv2.error):
                    if self.kind != "rtsp":
                        self.set_status("error", "source_unavailable")
                        return
                else:
                    try:
                        reason = self.process(capture, gate)
                    finally:
                        capture.release()
                    if reason == "complete":
                        self.set_status("completed")
                        return
                    if reason == "stop":
                        break
                    if self.kind != "rtsp":
                        self.set_status("error", "source_unavailable")
                        return
                    if reason == "disconnected":
                        delay = 1
                if self.stop.is_set():
                    break
                gate.interrupted()
                self.set_status("reconnecting", "stream_disconnected")
                self.stop.wait(delay)
                delay = min(20, delay * 2)
            self.set_status("stopped")
        except Exception:
            # Source URLs and credentials must never appear in the API or logs.
            self.set_status("error", "processing_error")
        finally:
            if self.kind == "video":
                try:
                    self.source.unlink(missing_ok=True)
                except OSError:
                    pass
            elif self.kind == "rtsp":
                self.source = None

    def process(self, capture, gate):
        file_playback = self.kind == "video"
        rate = capture_fps(capture)
        duration = capture.get(cv2.CAP_PROP_FRAME_COUNT) / rate if file_playback else None
        start = monotonic()
        recent = deque(maxlen=24)
        index = 0
        smoke_review = SmokeReview()
        while not self.stop.is_set():
            ok, frame = capture.read()
            if not ok:
                if file_playback and index:
                    return "complete"
                return "disconnected" if index else "no_frames"
            stamp = utc_now()
            elapsed = index / rate if file_playback else None
            instant = elapsed if file_playback else monotonic()
            hits, latency = self.detector.predict(frame, self.policy, smoke_review, instant)
            with self.lock:
                if self.stop.is_set():
                    return "stop"
            events = gate.update(hits, instant)
            for hit in events:
                self.store.insert_incident(self, hit, evidence_frame(frame, [hit], boxes=True), stamp, elapsed)
            jpeg = evidence_frame(frame, hits, boxes=True)
            recent.append(monotonic())
            fps = (len(recent)-1) / max(recent[-1] - recent[0], 0.001) if len(recent) > 1 else None
            h, w = frame.shape[:2]
            normalized = [
                {"label": hit.label, "confidence": hit.confidence,
                 "box": [hit.xyxy[0]/w, hit.xyxy[1]/h, hit.xyxy[2]/w, hit.xyxy[3]/h]}
                for hit in hits
            ]
            with self.lock:
                if self.stop.is_set():
                    return "stop"
                self.status, self.error = "running", None
                self.index += 1
                self.frame = jpeg
                self.fps = round(fps, 1) if fps is not None else None
                self.latency = round(latency, 1)
                self.position = elapsed
                self.length = duration
                self.detections = normalized
            index += 1
            if file_playback:
                self.stop.wait(max(0, start + index / rate - monotonic()))
        return "stop"


class Registry:
    def __init__(self, detector, store):
        self.sessions = {}
        self.lock = Lock()
        self.detector = detector
        self.store = store

    def launch(self, source, name, site, kind, camera_id, policy):
        with self.lock:
            states = [session.state() for session in self.sessions.values()]
            active = [state for state in states if state["status"] in ACTIVE]
            if any(state["camera_id"] == camera_id for state in active):
                raise ValueError("already_active")
            if len(active) >= MAX_SESSIONS:
                raise ValueError("session_limit")
            inactive = [state for state in states if state["status"] not in ACTIVE]
            for state in inactive[:-20]:
                self.sessions.pop(state["id"], None)
            session = Session(source, name, site, kind, camera_id, policy, self.detector, self.store)
            self.sessions[session.id] = session
            session.thread.start()
            return session.state()

    def latest(self):
        states = {}
        with self.lock:
            for session in self.sessions.values():
                state = session.state()
                states[state["camera_id"] or "video"] = state
        return states

    def get(self, session_id):
        with self.lock:
            return self.sessions.get(session_id)

    def shutdown(self):
        with self.lock:
            sessions = list(self.sessions.values())
        for session in sessions:
            session.request_stop()
        deadline = monotonic() + 9
        for session in sessions:
            session.thread.join(timeout=max(0, deadline - monotonic()))

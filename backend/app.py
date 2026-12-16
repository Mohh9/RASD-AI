import json
import os
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

import cv2
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from inference.core import BASELINE, ROOT, Confirmation, Detector, annotate
from inference.media import VIDEO_EXTENSIONS, capture_fps, open_capture, utc_now, write_image

RUNS = ROOT / "outputs/dashboard"
DEMOS = ROOT / "demo/videos"
SITES_FILE = ROOT / "demo/sites.json"
CLIP_STAGES = {"normal": "Normal conditions", "smoke": "Smoke scene",
               "visible-smoke": "Visible smoke", "fire": "Fire scene",
               "developed": "Developed fire",
               "extinguished": "Post-extinguishing"}
FRONTEND = ROOT / "frontend"
RUNS.mkdir(parents=True, exist_ok=True)
UPLOAD_LIMIT = 250 * 1024 * 1024
DEFAULT_CONFIDENCE = float(os.environ.get("RASD_CONFIDENCE", "0.30"))
DEFAULT_CONFIRM_FRAMES = int(os.environ.get("RASD_CONFIRM_FRAMES", "3"))
DEFAULT_DETAIL = os.environ.get("RASD_DETAIL", "false").lower() == "true"
LOCAL_V2 = ROOT / "models/rasd_v2.pt"


class Config(BaseModel):
    confidence: float = Field(default=DEFAULT_CONFIDENCE, gt=0, lt=1, validate_default=True)
    confirm_frames: int = Field(default=DEFAULT_CONFIRM_FRAMES, ge=1, le=30, validate_default=True)
    detail: bool = DEFAULT_DETAIL


class Start(Config):
    kind: str
    source: str
    footage: str = "unspecified"


class Job:
    def __init__(self, source, label, footage, config, camera=None):
        self.id = uuid4().hex
        self.source = source
        self.label = label
        self.footage = footage
        self.config = config
        self.camera = camera
        self.stop = Event()
        self.lock = Lock()
        self.status = "starting"
        self.error = None
        self.engine = None
        self.frame = None
        self.index = -1
        self.latency = None
        self.fps = None
        self.detections = []
        self.events = []
        self.dir = RUNS / self.id
        self.dir.mkdir()

    def state(self):
        with self.lock:
            return {
                "id": self.id, "status": self.status, "error": self.error,
                "source": self.label, "footage": self.footage, "engine": self.engine,
                "camera": self.camera,
                "frame_index": self.index, "latency_ms": self.latency, "fps": self.fps,
                "detections": self.detections.copy(), "events": self.events.copy(),
            }

    def run(self):
        capture = None
        try:
            detector = get_detector()
            capture = open_capture(self.source)
            rate = capture_fps(capture)
            tracker = Confirmation(self.config.confirm_frames, rearm=max(12, round(rate)))
            file_playback = isinstance(self.source, Path)
            start, frames = monotonic(), 0
            with self.lock:
                self.status, self.engine = "running", detector.engine
            while not self.stop.is_set():
                ok, frame = capture.read()
                if not ok:
                    if not file_playback or frames == 0:
                        raise RuntimeError("Video source disconnected or no frames decoded")
                    break
                stamp = utc_now()
                detections, latency = detector.predict(frame, self.config.confidence,
                                                      detail=self.config.detail)
                fps = (frames + 1) / max(monotonic() - start, 0.001)
                source_seconds = frames / rate if file_playback else None
                caption = f"clip +{source_seconds:.2f}s" if file_playback else stamp
                preview = annotate(frame, detections, latency, fps, caption)
                events = []
                for hit in tracker.update(detections):
                    index = len(self.events) + len(events) + 1
                    filename = f"event_{index:04d}.jpg"
                    write_image(self.dir / filename, preview)
                    events.append({**hit.json(), "frame": frames, "timestamp_utc": stamp,
                                   "source_seconds": source_seconds,
                                   "snapshot": f"/api/jobs/{self.id}/snapshots/{filename}"})
                if events:
                    with (self.dir / "incidents.jsonl").open("a", encoding="utf-8") as log:
                        for event in events:
                            log.write(json.dumps(event) + "\n")
                if preview.shape[1] > 1280:
                    preview = cv2.resize(
                        preview, (1280, round(preview.shape[0] * 1280 / preview.shape[1])),
                        interpolation=cv2.INTER_AREA,
                    )
                encoded, jpg = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, 82])
                with self.lock:
                    self.events.extend(events)
                    self.detections = [d.json() for d in detections]
                    self.index = frames
                    self.latency, self.fps = round(latency, 2), round(fps, 1)
                    if encoded:
                        self.frame = jpg.tobytes()
                frames += 1
                if file_playback:
                    self.stop.wait(max(0, start + frames / rate - monotonic()))
            with self.lock:
                self.status = "stopped" if self.stop.is_set() else "completed"
        except Exception as exc:
            with self.lock:
                self.status = "error"
                self.error = str(exc) if isinstance(self.source, Path) else type(exc).__name__
        finally:
            if capture is not None:
                capture.release()


app = FastAPI(title="RASD Local Monitoring")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
app.mount("/assets", StaticFiles(directory=FRONTEND), name="assets")
jobs = {}
active_lock = Lock()
detector_lock = Lock()
detector_instance = None


def get_detector():
    global detector_instance
    with detector_lock:
        if detector_instance is None:
            default = LOCAL_V2 if LOCAL_V2.is_file() else BASELINE
            configured = Path(os.environ.get("RASD_MODEL", str(default)))
            detector_instance = Detector(ROOT / configured, os.environ.get("RASD_DEVICE", "auto"), imgsz=640)
        return detector_instance


@app.middleware("http")
async def local_origin(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-origin writes are disabled"}, status_code=403)
    return await call_next(request)


def get_job(job_id):
    if job_id not in jobs:
        raise HTTPException(404, "Session not found")
    return jobs[job_id]


def launch(source, title, provenance, config, camera=None):
    if provenance not in {"synthetic", "real", "unspecified"}:
        raise HTTPException(422, "Invalid footage provenance")
    with active_lock:
        if any(job.state()["status"] in ("starting", "running") for job in jobs.values()):
            raise HTTPException(409, "Stop the current session before starting another")
        job = Job(source, title, provenance, config, camera)
        jobs[job.id] = job
        Thread(target=job.run, daemon=True).start()
        return job.state()


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/health")
def health():
    return {"ai": "loaded" if detector_instance else "standby",
            "engine": detector_instance.engine if detector_instance else None,
            "model": detector_instance.weights.stem if detector_instance else None,
            "sessions": len(jobs), "defaults": Config().model_dump()}


@app.get("/api/demos")
def demos():
    manifest = DEMOS / "manifest.json"
    listing = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else []
    return [item for item in listing if (DEMOS / item["file"]).is_file()]


@app.get("/api/sites")
def sites():
    listing = json.loads(SITES_FILE.read_text(encoding="utf-8"))
    for site in listing:
        for camera in site["cameras"]:
            ident = camera["id"]
            camera["preview"] = f"/api/previews/{ident}" if (DEMOS / f"{ident}.jpg").is_file() else None
            camera["clips"] = [
                {"id": f"{ident}-{key}", "label": label}
                for key, label in CLIP_STAGES.items()
                if (DEMOS / f"{ident}-{key}.mp4").is_file()
            ]
    return listing


@app.get("/api/previews/{camera_id}")
def camera_preview(camera_id: str):
    camera = next((cam for site in sites() for cam in site["cameras"]
                   if cam["id"] == camera_id and cam["preview"]), None)
    if not camera:
        raise HTTPException(404, "Camera preview not found")
    return FileResponse(DEMOS / f"{camera['id']}.jpg", media_type="image/jpeg")


@app.post("/api/jobs")
def start_job(config: Start):
    if config.kind == "location":
        for site in sites():
            for camera in site["cameras"]:
                for clip in camera["clips"]:
                    if clip["id"] == config.source:
                        context = {"site": site["name"], "city": site["city"],
                                   "code": camera["code"], "name": camera["name"],
                                   "clip": clip["label"]}
                        return launch(DEMOS / f"{clip['id']}.mp4", camera["name"],
                                      "synthetic", config, context)
        raise HTTPException(404, "Location recording not found")
    if config.kind == "demo":
        item = next((d for d in demos() if d["id"] == config.source), None)
        if item is None:
            raise HTTPException(404, "Demo clip not found")
        return launch(DEMOS / item["file"], item["label"], item["footage"], config)
    if config.kind == "webcam" and config.source.isdecimal() and int(config.source) <= 20:
        return launch(int(config.source), f"Webcam {config.source}", "real", config)
    if config.kind == "rtsp":
        value = urlsplit(config.source)
        if value.scheme.lower() in ("rtsp", "rtsps") and value.hostname:
            return launch(config.source, f"RTSP / {value.hostname}", "real", config)
    raise HTTPException(422, "Invalid source")


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), footage: str = Form("unspecified"),
                 confidence: float = Form(DEFAULT_CONFIDENCE, gt=0, lt=1),
                 confirm_frames: int = Form(DEFAULT_CONFIRM_FRAMES, ge=1, le=30),
                 detail: bool = Form(DEFAULT_DETAIL)):
    name = Path(file.filename or "upload").name
    suffix = Path(name).suffix.lower()
    if suffix not in VIDEO_EXTENSIONS:
        raise HTTPException(415, "Unsupported video format")
    if file.size is not None and file.size > UPLOAD_LIMIT:
        raise HTTPException(413, "Maximum upload size is 250 MiB")
    upload_dir = RUNS / "uploads"
    upload_dir.mkdir(exist_ok=True)
    path = upload_dir / f"{uuid4().hex}{suffix}"
    try:
        received = 0
        with path.open("xb") as target:
            while chunk := await file.read(1024 * 1024):
                received += len(chunk)
                if received > UPLOAD_LIMIT:
                    raise HTTPException(413, "Maximum upload size is 250 MiB")
                target.write(chunk)
        if received == 0:
            raise HTTPException(422, "Video is empty")
        config = Config(confidence=confidence, confirm_frames=confirm_frames, detail=detail)
        return launch(path, name, footage, config)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@app.get("/api/jobs/{job_id}")
def status(job_id: str):
    return get_job(job_id).state()


@app.post("/api/jobs/{job_id}/stop")
def stop_job(job_id: str):
    job = get_job(job_id)
    job.stop.set()
    return job.state()


@app.get("/api/jobs/{job_id}/stream")
async def stream(job_id: str, request: Request):
    import asyncio
    job = get_job(job_id)

    async def frames():
        last = -1
        while not await request.is_disconnected():
            with job.lock:
                jpg, index, status_value = job.frame, job.index, job.status
            if jpg is not None and index != last:
                last = index
                yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + (
                    str(len(jpg)).encode("ascii") + b"\r\n\r\n" + jpg + b"\r\n"
                )
            if status_value not in ("starting", "running"):
                break
            await asyncio.sleep(0.035)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


@app.get("/api/jobs/{job_id}/snapshots/{filename}")
def snapshot(job_id: str, filename: str):
    job = get_job(job_id)
    path = job.dir / filename
    if Path(filename).name != filename or not filename.startswith("event_") or not path.is_file():
        raise HTTPException(404, "Snapshot not found")
    return FileResponse(path, media_type="image/jpeg")

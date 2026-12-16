"""Loopback-only RASD camera operations service."""
import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4

os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")

import cv2
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from backend.monitoring import ACTIVE, MAX_SESSIONS, DetectorService, Registry
from backend.store import Store
from inference.core import ROOT
from inference.media import VIDEO_EXTENSIONS

FRONTEND = ROOT / "frontend"
DATA = Path(os.environ.get("RASD_DATA_DIR", str(ROOT / "outputs/operations")))
UPLOAD_LIMIT = 250 * 1024 * 1024
CAMERA_MUTATIONS = Lock()


class Policy(BaseModel):
    smoke_confidence: float = Field(default=0.30, ge=0.05, le=0.95)
    fire_confidence: float = Field(default=0.30, ge=0.05, le=0.95)
    confirm_frames: int = Field(default=3, ge=2, le=30)
    rearm_seconds: int = Field(default=12, ge=2, le=120)
    detail: bool = False


class CameraInput(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")
    site: str = Field(min_length=1, max_length=80, pattern=r"\S")
    kind: Literal["rtsp", "webcam"]
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def validate_source(self):
        self.name, self.site, self.source = (value.strip() for value in (self.name, self.site, self.source))
        if self.kind == "webcam":
            if self.source not in {str(value) for value in range(21)}:
                raise ValueError("invalid_webcam_index")
            return self
        try:
            address = urlsplit(self.source)
            valid = (address.scheme in ("rtsp", "rtsps") and address.hostname and
                     address.username is None and address.password is None and
                     not address.fragment and not address.query and
                     not any(char.isspace() or char in "\\@" for char in self.source))
            _ = address.port
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("invalid_rtsp_address")
        return self


class Credentials(BaseModel):
    username: str = Field(default="", max_length=128)
    password: str = Field(default="", max_length=256)


class IncidentAction(BaseModel):
    note: str = Field(default="", max_length=500)


@asynccontextmanager
async def lifespan(application):
    cv2.setLogLevel(0)
    store = Store(DATA / "operations.sqlite3")
    detector = DetectorService()
    application.state.store = store
    application.state.registry = Registry(detector, store)
    application.state.detector = detector
    try:
        yield
    finally:
        await asyncio.to_thread(application.state.registry.shutdown)


app = FastAPI(title="RASD Camera Operations", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
app.mount("/assets", StaticFiles(directory=FRONTEND), name="assets")


@app.exception_handler(RequestValidationError)
async def validation_error(_request, exc):
    allowed = ("invalid_webcam_index", "invalid_rtsp_address")
    for error in exc.errors():
        message = error.get("msg", "")
        for code in allowed:
            if code in message:
                return JSONResponse({"detail": code}, status_code=422)
    return JSONResponse({"detail": "invalid_request"}, status_code=422)


@app.middleware("http")
async def local_requests(request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "cross_origin"}, status_code=403)
    if request.url.path == "/api/videos":
        try:
            length = int(request.headers.get("content-length", 0))
        except ValueError:
            return JSONResponse({"detail": "invalid_upload"}, status_code=400)
        if length > UPLOAD_LIMIT + 65536:
            return JSONResponse({"detail": "upload_limit"}, status_code=413)
    response = await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def policy():
    return Policy.model_validate(app.state.store.policy(Policy().model_dump()))


def launch(source, name, site, kind, camera_id=None):
    try:
        return app.state.registry.launch(source, name, site, kind, camera_id, policy())
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


def camera_or_404(camera_id):
    result = app.state.store.camera(camera_id)
    if not result:
        raise HTTPException(404, "camera_missing")
    return result


def check_camera_idle(camera_id):
    state = app.state.registry.latest().get(camera_id)
    if state and state["status"] in ACTIVE:
        raise HTTPException(409, "camera_in_use")


def session_or_404(session_id):
    session = app.state.registry.get(session_id)
    if not session:
        raise HTTPException(404, "session_missing")
    return session


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/operations")
def operations():
    sessions = app.state.registry.latest()
    return {"cameras": app.state.store.cameras(), "sessions": sessions,
            "detector": app.state.detector.state(), "incident_counts": app.state.store.counts(),
            "capacity": MAX_SESSIONS, "settings": policy().model_dump()}


@app.put("/api/policy")
def update_policy(config: Policy):
    app.state.store.save_policy(config.model_dump())
    return config


@app.post("/api/cameras", status_code=201)
def add_camera(config: CameraInput):
    return app.state.store.save_camera(config.model_dump())


@app.put("/api/cameras/{camera_id}")
def update_camera(camera_id: str, config: CameraInput):
    with CAMERA_MUTATIONS:
        check_camera_idle(camera_id)
        result = app.state.store.save_camera(config.model_dump(), camera_id)
    if not result:
        raise HTTPException(404, "camera_missing")
    return result


@app.delete("/api/cameras/{camera_id}", status_code=204)
def remove_camera(camera_id: str):
    with CAMERA_MUTATIONS:
        check_camera_idle(camera_id)
        if not app.state.store.delete_camera(camera_id):
            raise HTTPException(404, "camera_missing")


@app.post("/api/cameras/{camera_id}/start", status_code=202)
def start_camera(camera_id: str, credentials: Credentials):
    with CAMERA_MUTATIONS:
        camera = camera_or_404(camera_id)
        source = camera["source"]
        if camera["kind"] == "webcam":
            source = int(source)
        elif credentials.username or credentials.password:
            if not credentials.username:
                raise HTTPException(422, "username_required")
            address = urlsplit(source)
            auth = quote(credentials.username, safe="") + ":" + quote(credentials.password, safe="")
            source = urlunsplit(address._replace(netloc=f"{auth}@{address.netloc}"))
        return launch(source, camera["name"], camera["site"], camera["kind"], camera_id)


@app.post("/api/videos", status_code=202)
async def upload_video(file: Annotated[UploadFile, File()]):
    name = Path((file.filename or "video").replace("\\", "/")).name
    suffix = Path(name).suffix.lower()
    if suffix not in VIDEO_EXTENSIONS:
        await file.close()
        raise HTTPException(415, "unsupported_video")
    if file.size is not None and file.size > UPLOAD_LIMIT:
        await file.close()
        raise HTTPException(413, "upload_limit")
    directory = DATA / "temporary_uploads"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (uuid4().hex + suffix)
    received = 0
    try:
        with path.open("xb") as target:
            while chunk := await file.read(1024 * 1024):
                received += len(chunk)
                if received > UPLOAD_LIMIT:
                    raise HTTPException(413, "upload_limit")
                target.write(chunk)
        if not received:
            raise HTTPException(422, "empty_video")
        return launch(path, name[:160], "", "video")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@app.post("/api/sessions/{session_id}/stop")
def stop_session(session_id: str):
    session = session_or_404(session_id)
    session.request_stop()
    return session.state()


@app.get("/api/sessions/{session_id}/stream")
async def stream(session_id: str, request: Request):
    session = session_or_404(session_id)

    async def frames():
        last = -1
        while not await request.is_disconnected():
            with session.lock:
                jpeg, index, state = session.frame, session.index, session.status
            if jpeg is not None and index != last:
                last = index
                size = str(len(jpeg)).encode("ascii")
                yield b"--rasd\r\nContent-Type: image/jpeg\r\nContent-Length: " + size + b"\r\n\r\n" + jpeg + b"\r\n"
            if state not in ACTIVE:
                break
            await asyncio.sleep(0.04)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=rasd")


@app.get("/api/sessions/{session_id}/frame")
def last_frame(session_id: str):
    session = session_or_404(session_id)
    with session.lock:
        jpeg = session.frame
    if jpeg is None:
        raise HTTPException(404, "frame_missing")
    return Response(jpeg, media_type="image/jpeg")


@app.get("/api/incidents")
def incidents(state: Literal["open", "acknowledged", "resolved"] | None = None,
              label: Literal["fire", "smoke"] | None = None,
              limit: Annotated[int, Query(ge=1, le=200)] = 100):
    return app.state.store.list_incidents(state, label, limit)


@app.post("/api/incidents/{incident_id}/{action}")
def incident_action(incident_id: str, action: Literal["acknowledge", "resolve"], payload: IncidentAction):
    result = app.state.store.transition(incident_id, action, payload.note.strip())
    if result is None:
        raise HTTPException(404, "incident_missing")
    return {"updated": result}


@app.get("/api/incidents/{incident_id}/snapshot")
def snapshot(incident_id: str):
    jpeg = app.state.store.snapshot(incident_id)
    if jpeg is None:
        raise HTTPException(404, "snapshot_missing")
    return Response(jpeg, media_type="image/jpeg")

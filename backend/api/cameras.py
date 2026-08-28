import logging
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, Body, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import Camera
from backend.camera.stream import test_connection
from backend.camera.manager import manager as camera_manager
from backend.detection.pipeline import manager as detection_manager
from backend.tracking.registry import registry as track_registry

logger = logging.getLogger("ibvap.cameras")
router = APIRouter(prefix="/api/cameras", tags=["cameras"])


class TestConnectionRequest(BaseModel):
    rtsp_url: str
    username: Optional[str] = None
    password: Optional[str] = None


class TestConnectionResponse(BaseModel):
    success: bool
    message: str


class CameraCreate(BaseModel):
    camera_id: str
    camera_name: str
    location: str
    rtsp_url: str
    username: Optional[str] = None
    password: Optional[str] = None
    resolution: str = "1920x1080"
    processing_fps: int = 5


class CameraUpdate(BaseModel):
    camera_name: Optional[str] = None
    location: Optional[str] = None
    rtsp_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    resolution: Optional[str] = None
    processing_fps: Optional[int] = None


class CameraOut(BaseModel):
    camera_id: str
    camera_name: str
    location: str
    status: str
    resolution: str
    processing_fps: int
    roi: Optional[str] = None
    virtual_fence: Optional[str] = None

    class Config:
        from_attributes = True


@router.post("/test-connection", response_model=TestConnectionResponse)
def test_connection_endpoint(payload: TestConnectionRequest):
    # Never log credentials — only the fact that a test was attempted.
    logger.info("Testing camera connection (credentials redacted)")
    success, message, _frame_shape = test_connection(payload.rtsp_url, payload.username, payload.password)
    return TestConnectionResponse(success=success, message=message)


@router.get("", response_model=list[CameraOut])
def list_cameras(db: Session = Depends(get_db)):
    cameras = db.query(Camera).all()
    changed = False
    for cam in cameras:
        worker = camera_manager.get_worker(cam.camera_id)
        if worker and worker.connected:
            live_status = "online"
        elif worker and worker.connecting:
            live_status = "connecting"
        else:
            live_status = "offline"
        if cam.status != live_status:
            cam.status = live_status
            changed = True
    if changed:
        db.commit()
    return cameras


@router.post("", response_model=CameraOut, status_code=201)
def create_camera(payload: CameraCreate, db: Session = Depends(get_db)):
    if db.query(Camera).filter(Camera.camera_id == payload.camera_id).first():
        raise HTTPException(status_code=409, detail=f"Camera {payload.camera_id} already exists")

    camera = Camera(
        camera_id=payload.camera_id,
        camera_name=payload.camera_name,
        location=payload.location,
        rtsp_url=payload.rtsp_url,
        username=payload.username,
        password=payload.password,
        status="online",
        resolution=payload.resolution,
        processing_fps=payload.processing_fps,
    )
    db.add(camera)
    db.commit()
    db.refresh(camera)

    camera_manager.start_worker(camera.camera_id, camera.rtsp_url, camera.username, camera.password)
    detection_manager.start_worker(camera.camera_id, camera.roi, camera.virtual_fence)

    return camera


@router.get("/{camera_id}", response_model=CameraOut)
def get_camera(camera_id: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


@router.put("/{camera_id}", response_model=CameraOut)
def update_camera(camera_id: str, payload: CameraUpdate, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    url_changed = False
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field in ("rtsp_url", "username", "password") and getattr(camera, field) != value:
            url_changed = True
        setattr(camera, field, value)
    db.commit()
    db.refresh(camera)

    if url_changed:
        camera_manager.stop_worker(camera_id)
        detection_manager.stop_worker(camera_id)
        camera_manager.start_worker(camera.camera_id, camera.rtsp_url, camera.username, camera.password)
        detection_manager.start_worker(camera.camera_id, camera.roi, camera.virtual_fence)

    return camera


@router.delete("/{camera_id}")
def delete_camera(camera_id: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    camera_manager.stop_worker(camera_id)
    detection_manager.stop_worker(camera_id)
    db.delete(camera)
    db.commit()
    return {"camera_id": camera_id, "deleted": True}


@router.post("/{camera_id}/test", response_model=TestConnectionResponse)
def test_existing_camera(camera_id: str, db: Session = Depends(get_db)):
    camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    success, message, _ = test_connection(camera.rtsp_url, camera.username, camera.password)
    camera.status = "online" if success else "offline"
    db.commit()
    return TestConnectionResponse(success=success, message=message)


@router.get("/{camera_id}/snapshot")
def camera_snapshot(camera_id: str):
    """Step 36 — a single current JPEG frame, used for the All Cameras grid
    live view (polled) instead of a full video stream)."""
    worker = camera_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera worker not running")

    frame = worker.get_latest_frame()
    if frame is None:
        raise HTTPException(status_code=503, detail="No frame available yet")

    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode snapshot")
    return Response(content=jpg.tobytes(), media_type="image/jpeg")


@router.get("/{camera_id}/tracks")
def camera_tracks(camera_id: str):
    """Return live active tracks for a camera (bounding boxes, identity, plates)."""
    active = track_registry.get_active(camera_id)
    return active


@router.get("/{camera_id}/annotated")
def camera_annotated_snapshot(camera_id: str):
    """Return a JPEG frame with bounding boxes, FPS, tracking, identity, and plate annotations."""
    worker = camera_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera worker not running")

    frame = worker.get_latest_frame()
    if frame is None:
        raise HTTPException(status_code=503, detail="No frame available yet")

    annotated = frame.copy()
    h, w = annotated.shape[:2]
    active = track_registry.get_active(camera_id)

    det_worker = detection_manager.get_worker(camera_id)
    fps = worker.health().get("achieved_fps", 0)
    infer_ms = det_worker.last_infer_ms if det_worker else 0
    frames_processed = det_worker.frames_processed if det_worker else 0
    person_count = sum(1 for t in active if t.get("category") == "person")
    vehicle_count = sum(1 for t in active if t.get("category") == "vehicle")

    # Draw bounding boxes and labels for each track
    for track in active:
        x1, y1, x2, y2 = [int(v) for v in track["bounding_box"]]
        category = track.get("category", "unknown")
        identity = track.get("identity")
        identity_score = track.get("identity_score", 0)
        plate = track.get("plate_number")
        plate_conf = track.get("plate_confidence", 0)
        track_id = track.get("tracking_id", "")
        duration = track.get("duration_sec", 0)

        if category == "person":
            color = (0, 255, 0) if identity and identity != "unknown" else (0, 0, 255)
        else:
            color = (255, 165, 0)

        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

        # Top label: category + track ID + duration
        label_parts = [f"{track_id} ({duration:.0f}s)"]
        if identity and identity != "unknown":
            label_parts.append(f"{identity} {identity_score:.2f}")
        elif identity == "unknown":
            label_parts.append("UNKNOWN")
        if plate:
            label_parts.append(f"{plate} {plate_conf:.2f}")

        label = " | ".join(label_parts)
        font_scale = 0.45
        thickness = 1
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        cv2.rectangle(annotated, (x1, y1 - th - 8), (x1 + tw + 6, y1), color, -1)
        cv2.putText(annotated, label, (x1 + 3, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), thickness)

        # Draw trajectory trail
        trajectory = track.get("trajectory", [])
        if len(trajectory) > 1:
            pts = [(int(p[1]), int(p[2])) for p in trajectory[-30:]]
            for i in range(1, len(pts)):
                alpha = i / len(pts)
                trail_color = tuple(int(c * alpha) for c in color)
                cv2.line(annotated, pts[i - 1], pts[i], trail_color, 1)

    # ─── HUD Overlay (top-left) ───────────────────────────────────────────
    overlay_lines = [
        f"FPS: {fps:.1f}  |  Inference: {infer_ms:.1f}ms",
        f"Persons: {person_count}  |  Vehicles: {vehicle_count}  |  Tracks: {len(active)}",
        f"Frames: {frames_processed}  |  Camera: {camera_id}",
    ]
    pad = 8
    line_h = 22
    overlay_h = len(overlay_lines) * line_h + pad * 2
    overlay_w = 420
    overlay = annotated[0:overlay_h, 0:overlay_w].copy()
    cv2.rectangle(annotated, (0, 0), (overlay_w, overlay_h), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.3, annotated[0:overlay_h, 0:overlay_w], 0.7, 0, annotated[0:overlay_h, 0:overlay_w])

    for i, line in enumerate(overlay_lines):
        y = pad + (i + 1) * line_h - 4
        cv2.putText(annotated, line, (pad, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)

    # ─── Legend (bottom-left) ─────────────────────────────────────────────
    legend_y = h - 60
    cv2.rectangle(annotated, (0, legend_y), (280, h), (0, 0, 0), -1)
    cv2.putText(annotated, "GREEN=Recognized  RED=Unknown", (8, legend_y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
    cv2.putText(annotated, "ORANGE=Vehicle    Lines=Trajectory", (8, legend_y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

    ok, jpg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode annotated snapshot")
    return Response(content=jpg.tobytes(), media_type="image/jpeg")


@router.put("/{camera_id}/fence")
def update_virtual_fence(camera_id: str, fence_points: list = Body(...), db: Session = Depends(get_db)):
    """Step 37 — operator draws/saves a virtual fence polygon (normalized
    0..1 [x, y] points) for this camera.
    Accepts either:
      - A flat list of [x, y] pairs (single zone, legacy format)
      - A list of zone objects: [{name, color, points}, ...]  (multi-zone 3D fence)
    """
    camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    import json

    camera.virtual_fence = json.dumps(fence_points) if fence_points else None
    db.commit()

    det_worker = detection_manager.get_worker(camera_id)
    if det_worker:
        det_worker.set_fence(camera.virtual_fence)

    return {"camera_id": camera_id, "virtual_fence": camera.virtual_fence}


@router.get("/{camera_id}/fence")
def get_virtual_fence(camera_id: str, db: Session = Depends(get_db)):
    """Retrieve the saved virtual fence zones for a camera."""
    camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")

    import json

    zones = []
    if camera.virtual_fence:
        try:
            data = json.loads(camera.virtual_fence)
            if data and isinstance(data[0], dict):
                zones = data
            elif data and isinstance(data[0], list):
                zones = [{"name": "Zone-1", "color": "#00ff00", "points": data}]
        except (json.JSONDecodeError, IndexError, TypeError):
            pass

    return {"camera_id": camera_id, "zones": zones}

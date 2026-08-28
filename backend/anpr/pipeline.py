"""Step 23 — ANPR pipeline, wiring plate detection + OCR onto vehicle tracks.

Vehicle pipeline: YOLO11n -> Vehicle -> Plate Detection -> Plate Crop ->
Preprocessing -> PaddleOCR -> Plate Number.

Event-triggered per Step 46: only runs when a vehicle track exists, and
caches the result per tracking ID once a plate is confidently read.
"""
import logging
import os
import threading
import time

from backend.anpr.plate_detector import get_detector as get_plate_detector
from backend.anpr.ocr import get_ocr
from backend.anpr import watchlist
from backend.detection.yolo import Detection  # noqa: F401  (type reference only)

logger = logging.getLogger("ibvap.anpr.pipeline")

RECHECK_INTERVAL_SEC = float(os.environ.get("IBVAP_ANPR_RECHECK_SEC", "5.0"))
MIN_VEHICLE_HEIGHT_PX = 60


def crop_box(frame, bbox_xyxy):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = (int(max(0, v)) for v in bbox_xyxy)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 <= x1 or y2 <= y1:
        return None
    return frame[y1:y2, x1:x2]


class ANPRMonitor:
    """One instance per camera. Caches the read plate per tracking ID."""

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self._cache = {}  # track_id -> {plate_number, confidence, resolved, checked_at}
        self._lock = threading.Lock()

    def check(self, frame, tracks: list):
        for track in tracks:
            if track.category != "vehicle":
                continue
            self._maybe_read_plate(frame, track)

    def _maybe_read_plate(self, frame, track):
        with self._lock:
            entry = self._cache.get(track.track_id)
            if entry and (entry["resolved"] or time.time() - entry["checked_at"] < RECHECK_INTERVAL_SEC):
                return

        x1, y1, x2, y2 = track.xyxy
        if (y2 - y1) < MIN_VEHICLE_HEIGHT_PX:
            return
        vehicle_crop = crop_box(frame, track.xyxy)
        if vehicle_crop is None:
            return

        result = {"plate_number": None, "confidence": 0.0, "resolved": False, "checked_at": time.time()}

        plate = get_plate_detector().best_plate(vehicle_crop)
        if plate is not None:
            plate_crop = crop_box(vehicle_crop, plate.bbox)
            if plate_crop is not None:
                text, score = get_ocr().read_plate(plate_crop)
                if text:
                    result["plate_number"] = text
                    result["confidence"] = score
                    result["resolved"] = True
                    logger.info("Camera %s: vehicle %s -> plate %s (%.2f)", self.camera_id, track.track_id, text, score)
                    watchlist.check_and_publish(self.camera_id, track.track_id, text, score)

        with self._lock:
            self._cache[track.track_id] = result

    def plate_for(self, track_id: str):
        with self._lock:
            return dict(self._cache[track_id]) if track_id in self._cache else None


_monitors = {}
_monitors_lock = threading.Lock()


def get_monitor(camera_id: str) -> ANPRMonitor:
    with _monitors_lock:
        if camera_id not in _monitors:
            _monitors[camera_id] = ANPRMonitor(camera_id)
        return _monitors[camera_id]

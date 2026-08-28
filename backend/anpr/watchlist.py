"""Step 24 — Vehicle Watchlist matching.

Detected Plate -> Watchlist Search -> Match? If matched, create an event
candidate (Step 25's Event Engine decides what happens next).
"""
import threading
import time

from backend.database.database import SessionLocal
from backend.database.models import WatchlistVehicle
from backend.events.candidate_bus import EventCandidate, bus

REFRESH_INTERVAL_SEC = 10.0

_lock = threading.Lock()
_cache: dict = {}
_last_refresh = 0.0


def _refresh_if_stale():
    global _last_refresh
    with _lock:
        if time.time() - _last_refresh < REFRESH_INTERVAL_SEC:
            return
        db = SessionLocal()
        try:
            rows = db.query(WatchlistVehicle).filter(WatchlistVehicle.status == "active").all()
            _cache.clear()
            for row in rows:
                _cache[row.plate_number.upper()] = {
                    "vehicle_type": row.vehicle_type,
                    "description": row.description,
                    "watchlist_reason": row.watchlist_reason,
                }
        finally:
            db.close()
        _last_refresh = time.time()


def invalidate_cache():
    global _last_refresh
    with _lock:
        _last_refresh = 0.0


def lookup(plate_number: str):
    _refresh_if_stale()
    with _lock:
        return _cache.get(plate_number.upper())


def check_and_publish(camera_id: str, tracking_id: str, plate_number: str, confidence: float):
    match = lookup(plate_number)
    if not match:
        return None

    candidate = EventCandidate(
        event_type="watchlist_vehicle",
        camera_id=camera_id,
        tracking_id=tracking_id,
        category="vehicle",
        details={
            "plate_number": plate_number,
            "ocr_confidence": confidence,
            **match,
        },
    )
    bus.publish(candidate)
    return candidate

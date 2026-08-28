"""Step 14 — Virtual Fence.

The operator draws a polygon on the live camera feed (UI wiring is Step 37);
here we just consume the stored polygon and the current tracked positions to
detect Outside->Inside (Entry) and Inside->Outside (Exit) crossings. A
crossing produces an Event Candidate — not an immediate alert; the Step 25
Event Engine decides what happens with it.
"""
import json
import logging
import threading
from typing import Optional

import cv2
import numpy as np

from backend.events.candidate_bus import EventCandidate, bus

logger = logging.getLogger("ibvap.analytics.virtual_fence")


def _polygon_in_pixels(fence_json: str, frame_w: int, frame_h: int) -> Optional[np.ndarray]:
    try:
        points = json.loads(fence_json)
    except (json.JSONDecodeError, TypeError):
        return None
    if not points or len(points) < 3:
        return None
    return np.array([[x * frame_w, y * frame_h] for x, y in points], dtype=np.float32)


def _polygons_from_json(fence_json: str, frame_w: int, frame_h: int) -> list:
    """Parse fence JSON — supports both legacy (flat list) and multi-zone format.
    Returns a list of (zone_name, polygon_px) tuples."""
    try:
        data = json.loads(fence_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if not data:
        return []

    # Multi-zone format: [{name, color, points}, ...]
    if isinstance(data[0], dict) and "points" in data[0]:
        result = []
        for zone in data:
            pts = zone.get("points", [])
            if len(pts) >= 3:
                poly = np.array([[x * frame_w, y * frame_h] for x, y in pts], dtype=np.float32)
                result.append((zone.get("name", "zone"), poly))
        return result

    # Legacy format: [[x, y], ...]
    if len(data) >= 3 and isinstance(data[0], list):
        poly = np.array([[x * frame_w, y * frame_h] for x, y in data], dtype=np.float32)
        return [("zone-1", poly)]

    return []


def is_inside(point, polygon_px: np.ndarray) -> bool:
    result = cv2.pointPolygonTest(polygon_px, (float(point[0]), float(point[1])), False)
    return result >= 0


class VirtualFenceMonitor:
    """One instance per camera; remembers each track's last known side of the
    fence so only the transition (not every frame) produces a candidate.
    Supports multiple zones — each zone is tracked independently."""

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self._last_inside = {}  # (zone_name, tracking_id) -> bool
        self._lock = threading.Lock()

    def check(self, tracks: list, fence_json: Optional[str], frame_shape) -> list:
        if not fence_json:
            return []
        h, w = frame_shape[:2]

        # Parse all zones from the fence JSON
        zone_polygons = _polygons_from_json(fence_json, w, h)
        if not zone_polygons:
            # Fallback to legacy single-polygon parsing
            polygon_px = _polygon_in_pixels(fence_json, w, h)
            if polygon_px is None:
                return []
            zone_polygons = [("zone-1", polygon_px)]

        candidates = []
        with self._lock:
            current_keys = set()
            for zone_name, polygon_px in zone_polygons:
                for track in tracks:
                    key = (zone_name, track.track_id)
                    current_keys.add(key)
                    inside_now = is_inside(track.position, polygon_px)
                    was_inside = self._last_inside.get(key)

                    if was_inside is not None and was_inside != inside_now:
                        event_type = "virtual_fence_entry" if inside_now else "virtual_fence_exit"
                        candidate = EventCandidate(
                            event_type=event_type,
                            camera_id=self.camera_id,
                            tracking_id=track.track_id,
                            category=track.category,
                            details={
                                "direction": "entry" if inside_now else "exit",
                                "position": list(track.position),
                                "zone": zone_name,
                            },
                        )
                        bus.publish(candidate)
                        candidates.append(candidate)
                        logger.info(
                            "Fence %s [%s]: %s %s the restricted area",
                            self.camera_id, zone_name, track.track_id,
                            "entered" if inside_now else "exited",
                        )

                    self._last_inside[key] = inside_now

            # Forget tracks that are no longer active
            for stale_key in list(self._last_inside.keys()):
                if stale_key not in current_keys:
                    del self._last_inside[stale_key]

        return candidates


_monitors = {}
_monitors_lock = threading.Lock()


def get_monitor(camera_id: str) -> VirtualFenceMonitor:
    with _monitors_lock:
        if camera_id not in _monitors:
            _monitors[camera_id] = VirtualFenceMonitor(camera_id)
        return _monitors[camera_id]

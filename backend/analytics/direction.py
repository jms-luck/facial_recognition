"""Step 17 — Direction Analysis.

Calculates a track's direction of travel from its recent trajectory and, if
a camera has an expected direction of authorized flow configured, flags a
mismatch (e.g. expected North, actual South -> wrong direction).
"""
import math
import threading
import time
from typing import Optional

from backend.events.candidate_bus import EventCandidate, bus

# 8-point compass, matching screen coordinates (y grows downward).
_COMPASS = [
    (0, "E"), (45, "SE"), (90, "S"), (135, "SW"),
    (180, "W"), (225, "NW"), (270, "N"), (315, "NE"),
]

MIN_DISPLACEMENT_PX = 15.0  # ignore near-static tracks; direction is meaningless below this
DIRECTION_WINDOW_SEC = 2.0
VIOLATION_TOLERANCE_DEG = 90.0  # more than this off from expected == wrong direction


def compute_direction(trajectory: list, window_sec: float = DIRECTION_WINDOW_SEC) -> Optional[str]:
    if len(trajectory) < 2:
        return None

    latest_ts, latest_x, latest_y = trajectory[-1]
    window = [p for p in trajectory if latest_ts - p[0] <= window_sec]
    if len(window) < 2:
        window = trajectory[-2:]

    start_ts, start_x, start_y = window[0]
    dx, dy = latest_x - start_x, latest_y - start_y
    if math.hypot(dx, dy) < MIN_DISPLACEMENT_PX:
        return None

    angle = math.degrees(math.atan2(dy, dx)) % 360
    return min(_COMPASS, key=lambda c: _angular_diff(angle, c[0]))[1]


def _angular_diff(a: float, b: float) -> float:
    diff = abs(a - b) % 360
    return min(diff, 360 - diff)


def _compass_angle(label: str) -> Optional[float]:
    for angle, name in _COMPASS:
        if name == label:
            return angle
    return None


class DirectionMonitor:
    """One instance per camera. expected_direction is optional — with none
    configured, direction is still computed and stored, just never flagged
    as a violation."""

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self.expected_direction: Optional[str] = None
        self._violating_ids = set()
        self._absent_since: dict = {}
        self._lock = threading.Lock()

    def set_expected_direction(self, label: Optional[str]):
        self.expected_direction = label

    def check(self, tracks: list) -> list:
        candidates = []
        now = time.time()
        with self._lock:
            current_ids = set()
            for track in tracks:
                direction = compute_direction(track.trajectory)
                track.direction = direction

                if direction is None or self.expected_direction is None:
                    track.direction_violation = False
                    continue

                current_ids.add(track.track_id)
                self._absent_since.pop(track.track_id, None)
                expected_angle = _compass_angle(self.expected_direction)
                actual_angle = _compass_angle(direction)
                violating = (
                    expected_angle is not None
                    and actual_angle is not None
                    and _angular_diff(actual_angle, expected_angle) > VIOLATION_TOLERANCE_DEG
                )
                track.direction_violation = violating

                already_flagged = track.track_id in self._violating_ids
                if violating and not already_flagged:
                    candidate = EventCandidate(
                        event_type="wrong_direction",
                        camera_id=self.camera_id,
                        tracking_id=track.track_id,
                        category=track.category,
                        details={"direction": direction, "expected_direction": self.expected_direction},
                    )
                    bus.publish(candidate)
                    candidates.append(candidate)
                    self._violating_ids.add(track.track_id)
                elif not violating and already_flagged:
                    self._violating_ids.discard(track.track_id)

            for stale_id in list(self._violating_ids):
                if stale_id not in current_ids:
                    first_absent = self._absent_since.setdefault(stale_id, now)
                    if now - first_absent > 10.0:
                        self._violating_ids.discard(stale_id)
                        self._absent_since.pop(stale_id, None)

        return candidates


_monitors = {}
_monitors_lock = threading.Lock()


def get_monitor(camera_id: str) -> DirectionMonitor:
    with _monitors_lock:
        if camera_id not in _monitors:
            _monitors[camera_id] = DirectionMonitor(camera_id)
        return _monitors[camera_id]

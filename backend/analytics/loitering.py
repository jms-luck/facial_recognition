"""Step 16 — Loitering.

Uses the tracking trajectory already being recorded by ByteTrack (Step 12/13)
— no extra neural network needed. If a person's position barely moves for
longer than LOITER_SECONDS, flag loitering.
"""
import threading
import time

from backend.events.candidate_bus import EventCandidate, bus

LOITER_SECONDS = 30.0
MOVEMENT_THRESHOLD_PX = 40.0
ABSENT_GRACE_SEC = 10.0


def _is_loitering(trajectory: list, min_duration_sec: float = LOITER_SECONDS, radius_px: float = MOVEMENT_THRESHOLD_PX) -> bool:
    if len(trajectory) < 2:
        return False

    latest_ts = trajectory[-1][0]

    track_age = latest_ts - trajectory[0][0]
    if track_age < min_duration_sec:
        return False

    window = [p for p in trajectory if latest_ts - p[0] <= min_duration_sec]
    if len(window) < 2:
        return False

    xs = [p[1] for p in window]
    ys = [p[2] for p in window]
    return (max(xs) - min(xs)) <= radius_px and (max(ys) - min(ys)) <= radius_px


class LoiteringMonitor:
    """One instance per camera. Flags a track once per continuous loitering
    episode, resetting once it moves away so it can be flagged again later."""

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self._flagged_ids = set()
        self._absent_since: dict = {}
        self._lock = threading.Lock()

    def check(self, tracks: list) -> list:
        candidates = []
        now = time.time()
        with self._lock:
            current_ids = set()
            for track in tracks:
                if track.category != "person":
                    continue
                current_ids.add(track.track_id)
                self._absent_since.pop(track.track_id, None)

                loitering_now = _is_loitering(track.trajectory)
                already_flagged = track.track_id in self._flagged_ids

                if loitering_now and not already_flagged:
                    candidate = EventCandidate(
                        event_type="loitering",
                        camera_id=self.camera_id,
                        tracking_id=track.track_id,
                        category=track.category,
                        details={"position": list(track.position), "duration_sec": round(track.duration_sec, 1)},
                    )
                    bus.publish(candidate)
                    candidates.append(candidate)
                    self._flagged_ids.add(track.track_id)
                elif not loitering_now and already_flagged:
                    self._flagged_ids.discard(track.track_id)

            for stale_id in list(self._flagged_ids):
                if stale_id not in current_ids:
                    first_absent = self._absent_since.setdefault(stale_id, now)
                    if now - first_absent > ABSENT_GRACE_SEC:
                        self._flagged_ids.discard(stale_id)
                        self._absent_since.pop(stale_id, None)

        return candidates


_monitors = {}
_monitors_lock = threading.Lock()


def get_monitor(camera_id: str) -> LoiteringMonitor:
    with _monitors_lock:
        if camera_id not in _monitors:
            _monitors[camera_id] = LoiteringMonitor(camera_id)
        return _monitors[camera_id]

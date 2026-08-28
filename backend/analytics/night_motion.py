"""Step 15 — Night Movement.

Night = 22:00-05:00. If a person is detected while it's night, flag
night_movement = TRUE as an event candidate. On its own this isn't
suspicious (people are allowed to exist at night) — Step 25's Event Engine
combines it with location/identity/behavior before deciding anything.
"""
import datetime as dt
import threading
from typing import Optional

from backend.events.candidate_bus import EventCandidate, bus

NIGHT_START_HOUR = 22
NIGHT_END_HOUR = 5


def is_night(at: Optional[dt.datetime] = None, start_hour: int = NIGHT_START_HOUR, end_hour: int = NIGHT_END_HOUR) -> bool:
    at = at or dt.datetime.now()
    hour = at.hour
    if start_hour > end_hour:  # wraps past midnight, e.g. 22 -> 5
        return hour >= start_hour or hour < end_hour
    return start_hour <= hour < end_hour


class NightMotionMonitor:
    """One instance per camera. Flags each person track once per appearance
    (not every single frame) while it's night."""

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self._flagged_ids = set()
        self._lock = threading.Lock()

    def check(self, tracks: list, at: Optional[dt.datetime] = None) -> list:
        if not is_night(at):
            with self._lock:
                self._flagged_ids.clear()
            return []

        candidates = []
        with self._lock:
            current_ids = set()
            for track in tracks:
                if track.category != "person":
                    continue
                current_ids.add(track.track_id)
                if track.track_id in self._flagged_ids:
                    continue

                candidate = EventCandidate(
                    event_type="night_movement",
                    camera_id=self.camera_id,
                    tracking_id=track.track_id,
                    category=track.category,
                    details={"position": list(track.position), "night_movement": True},
                )
                bus.publish(candidate)
                candidates.append(candidate)
                self._flagged_ids.add(track.track_id)

            for stale_id in list(self._flagged_ids):
                if stale_id not in current_ids:
                    self._flagged_ids.discard(stale_id)

        return candidates


_monitors = {}
_monitors_lock = threading.Lock()


def get_monitor(camera_id: str) -> NightMotionMonitor:
    with _monitors_lock:
        if camera_id not in _monitors:
            _monitors[camera_id] = NightMotionMonitor(camera_id)
        return _monitors[camera_id]

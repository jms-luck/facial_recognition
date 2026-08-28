"""Step 13 support — a queryable view over live + recently-exited tracks,
built on top of each camera's BYTETracker. This is what the dashboard
(Step 36), analytics (Steps 14-17), and event engine (Step 25) read from.
"""
import threading
from collections import deque
from typing import Dict, List

from backend.tracking.bytetrack import get_tracker, STrack

EXIT_HISTORY_PER_CAMERA = 200


class TrackRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._exit_history: Dict[str, deque] = {}
        self._known_ids: Dict[str, set] = {}

    def step(self, camera_id: str, active_tracks: List[STrack]):
        """Call once per pipeline cycle after tracker.update(). Detects
        tracks that disappeared since the last cycle and archives them."""
        with self._lock:
            known = self._known_ids.setdefault(camera_id, set())
            current_ids = {t.track_id for t in active_tracks}

            tracker = get_tracker(camera_id)
            still_alive = {t.track_id for t in (tracker.tracked + tracker.lost)}
            vanished_ids = known - still_alive

            if vanished_ids:
                history = self._exit_history.setdefault(camera_id, deque(maxlen=EXIT_HISTORY_PER_CAMERA))
                for t in tracker.removed:
                    if t.track_id in vanished_ids:
                        history.append(t.to_dict())

            self._known_ids[camera_id] = current_ids | (still_alive - current_ids)

    def get_active(self, camera_id: str) -> List[dict]:
        tracker = get_tracker(camera_id)
        return [t.to_dict() for t in tracker.tracked]

    def get_all_active(self) -> Dict[str, List[dict]]:
        with self._lock:
            camera_ids = list(self._known_ids.keys())
        return {cid: self.get_active(cid) for cid in camera_ids}

    def get_recent_exits(self, camera_id: str) -> List[dict]:
        with self._lock:
            return list(self._exit_history.get(camera_id, []))

    def counts(self, camera_id: str) -> dict:
        active = self.get_active(camera_id)
        return {
            "person": sum(1 for t in active if t["category"] == "person"),
            "vehicle": sum(1 for t in active if t["category"] == "vehicle"),
            "animal": sum(1 for t in active if t["category"] == "animal"),
        }


registry = TrackRegistry()

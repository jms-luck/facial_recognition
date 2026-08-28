"""AIRA — Adaptive Intelligent Resource Allocation.

Dynamically assigns each camera an AI-inference FPS based on the scene
activity level. Idle cameras cost almost nothing; active/critical cameras
receive maximum processing power. This is the core of the CPU-efficient
design: resources flow where threats are.

Priority Levels:
  LOW      — Nothing happening         → 2-3 FPS   (lightweight detection)
  MEDIUM   — Person/vehicle detected   → 5-8 FPS   (detection + tracking)
  HIGH     — Suspicious / near fence   → 10-15 FPS (tracking + behavior)
  CRITICAL — Intrusion confirmed       → 15-20 FPS (full analytics + evidence + alert)
"""
import threading
import time
from typing import Optional

# Activity levels, from lowest to highest priority.
NO_ACTIVITY = "no_activity"
PERSON_DETECTED = "person_detected"
RESTRICTED_ZONE = "restricted_zone"
CRITICAL_EVENT = "critical_event"

_ACTIVITY_FPS = {
    NO_ACTIVITY: 3,
    PERSON_DETECTED: 7,
    RESTRICTED_ZONE: 12,
    CRITICAL_EVENT: 18,
}

_ACTIVITY_PRIORITY = {
    NO_ACTIVITY: "LOW",
    PERSON_DETECTED: "MEDIUM",
    RESTRICTED_ZONE: "HIGH",
    CRITICAL_EVENT: "CRITICAL",
}

_ANALYTICS_LEVEL = {
    NO_ACTIVITY: "Lightweight detection",
    PERSON_DETECTED: "Detection + tracking",
    RESTRICTED_ZONE: "Tracking + behavior analysis",
    CRITICAL_EVENT: "Full analytics + evidence + alert",
}

BASE_FPS = 3
# An activity level decays back toward NO_ACTIVITY if nothing refreshes it,
# so a camera doesn't stay at a high sampling rate forever after one event.
ACTIVITY_TTL_SEC = 15.0


class _CameraSchedule:
    __slots__ = ("camera_id", "activity_level", "updated_at", "target_fps")

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self.activity_level = NO_ACTIVITY
        self.updated_at = time.time()
        self.target_fps = BASE_FPS  # cameras start at the base rate, not idle


class CPUScheduler:
    def __init__(self):
        self._schedules: dict[str, _CameraSchedule] = {}
        self._lock = threading.Lock()

    def register_camera(self, camera_id: str) -> None:
        with self._lock:
            if camera_id not in self._schedules:
                self._schedules[camera_id] = _CameraSchedule(camera_id)

    def unregister_camera(self, camera_id: str) -> None:
        with self._lock:
            self._schedules.pop(camera_id, None)

    def report_activity(self, camera_id: str, level: str) -> None:
        """Called by analytics (Steps 11-24) whenever something happens on a camera."""
        if level not in _ACTIVITY_FPS:
            raise ValueError(f"Unknown activity level: {level}")
        with self._lock:
            sched = self._schedules.setdefault(camera_id, _CameraSchedule(camera_id))
            # Never downgrade a still-fresh higher-priority activity level.
            if _ACTIVITY_FPS[level] >= _ACTIVITY_FPS[sched.activity_level] or self._is_stale(sched):
                sched.activity_level = level
                sched.target_fps = _ACTIVITY_FPS[level]
            sched.updated_at = time.time()

    def _is_stale(self, sched: "_CameraSchedule") -> bool:
        return (time.time() - sched.updated_at) > ACTIVITY_TTL_SEC

    def _decay_if_stale(self, sched: "_CameraSchedule") -> None:
        if sched.activity_level != NO_ACTIVITY and self._is_stale(sched):
            sched.activity_level = NO_ACTIVITY
            sched.target_fps = _ACTIVITY_FPS[NO_ACTIVITY]

    def get_target_fps(self, camera_id: str) -> int:
        with self._lock:
            sched = self._schedules.setdefault(camera_id, _CameraSchedule(camera_id))
            self._decay_if_stale(sched)
            return sched.target_fps

    def get_priority(self, camera_id: str) -> str:
        with self._lock:
            sched = self._schedules.setdefault(camera_id, _CameraSchedule(camera_id))
            self._decay_if_stale(sched)
            return _ACTIVITY_PRIORITY[sched.activity_level]

    def snapshot(self, camera_id: str) -> Optional[dict]:
        with self._lock:
            sched = self._schedules.get(camera_id)
            if not sched:
                return None
            self._decay_if_stale(sched)
            return {
                "camera_id": camera_id,
                "activity_level": sched.activity_level,
                "target_fps": sched.target_fps,
                "priority": _ACTIVITY_PRIORITY[sched.activity_level],
                "analytics": _ANALYTICS_LEVEL[sched.activity_level],
            }

    def all_snapshots(self) -> list[dict]:
        with self._lock:
            camera_ids = list(self._schedules.keys())
        return [self.snapshot(cid) for cid in camera_ids]


scheduler = CPUScheduler()

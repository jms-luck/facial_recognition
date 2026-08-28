"""Step 25 — Event Engine.

Combines all analytics (YOLO, ByteTrack, Virtual Fence, Night Movement,
Loitering, Direction, Face Recognition, ANPR) by draining the raw
EventCandidate bus (Steps 14-17, 24) and, for every (camera, tracking_id)
that had activity, folding ALL of its recent signals plus the track's
current identity/plate context into ONE classified candidate:

    Fence crossed                    -> Intrusion Candidate
    Fence crossed + Unknown face      -> Unknown Person Candidate
    Night + restricted zone           -> Suspicious Movement Candidate
    Watchlist plate                   -> Watchlist Vehicle Candidate
    (loitering / wrong-direction fall back to their own type)

This is deliberately still "a candidate, not an alert" — Step 26's
Verification Agent is what decides whether it becomes a real event.
"""
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

from backend.events.candidate_bus import bus as raw_bus
from backend.tracking.bytetrack import get_tracker

logger = logging.getLogger("ibvap.events.event_engine")

DRAIN_INTERVAL_SEC = 1.0


@dataclass
class ClassifiedCandidate:
    event_type: str
    camera_id: str
    tracking_id: str
    category: str
    timestamp: float = field(default_factory=time.time)
    signals: List[str] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)


def _classify(signal_types: set, identity: str, category: str = "person") -> str:
    if "watchlist_vehicle" in signal_types:
        return "watchlist_vehicle_candidate"
    if category == "animal" and "virtual_fence_entry" in signal_types:
        return "animal_intrusion_candidate"
    if category == "animal":
        return "animal_detected_candidate"
    if "virtual_fence_entry" in signal_types and "night_movement" in signal_types:
        return "suspicious_movement_candidate"
    if "virtual_fence_entry" in signal_types and identity == "unknown":
        return "unknown_person_candidate"
    if "virtual_fence_entry" in signal_types:
        return "intrusion_candidate"
    if "wrong_direction" in signal_types:
        return "wrong_direction_candidate"
    if "loitering" in signal_types:
        return "loitering_candidate"
    if "night_movement" in signal_types:
        return "night_movement_candidate"
    return "activity_candidate"


def _find_track(camera_id: str, tracking_id: str):
    tracker = get_tracker(camera_id)
    for t in tracker.tracked + tracker.lost:
        if t.track_id == tracking_id:
            return t
    return None


class EventEngine:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()
        self._output_bus = ClassifiedCandidateBus()
        # Accumulated signal types per (camera_id, tracking_id) across the
        # whole life of a track, not just the current drain batch — so a
        # fence-crossing at t=8s is still "on the record" when loitering
        # fires at t=38s, instead of the classification amnesia-ing back to
        # whatever the most recent batch alone contained.
        self._signal_history: Dict[tuple, set] = {}

    @property
    def output(self) -> "ClassifiedCandidateBus":
        return self._output_bus

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="event-engine", daemon=True)
        self._thread.start()
        logger.info("Event Engine started")

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self):
        while not self._stop_event.is_set():
            candidates = raw_bus.drain()
            if not candidates:
                time.sleep(DRAIN_INTERVAL_SEC)
                continue
            self._process_batch(candidates)

    def _process_batch(self, candidates: list):
        groups: Dict[tuple, list] = {}
        for c in candidates:
            groups.setdefault((c.camera_id, c.tracking_id), []).append(c)

        for (camera_id, tracking_id), group in groups.items():
            key = (camera_id, tracking_id)
            batch_signal_types = {c.event_type for c in group}
            accumulated = self._signal_history.setdefault(key, set())
            accumulated |= batch_signal_types

            track = _find_track(camera_id, tracking_id)
            identity = track.identity if track else None
            category = group[0].category

            event_type = _classify(accumulated, identity, category)

            context = {"raw_signals": [c.details for c in group]}
            if track:
                context.update(
                    {
                        "position": list(track.position),
                        "trajectory_points": len(track.trajectory),
                        "duration_sec": round(track.duration_sec, 2),
                        "direction": track.direction,
                        "direction_violation": track.direction_violation,
                        "identity": track.identity,
                        "identity_score": track.identity_score,
                        "plate_number": track.plate_number,
                        "plate_confidence": track.plate_confidence,
                    }
                )
            else:
                # Track is gone (exited/removed) — this was its last hurrah;
                # stop remembering it so _signal_history doesn't grow forever.
                self._signal_history.pop(key, None)

            classified = ClassifiedCandidate(
                event_type=event_type,
                camera_id=camera_id,
                tracking_id=tracking_id,
                category=category,
                signals=sorted(accumulated),
                context=context,
            )
            self._output_bus.publish(classified)
            logger.info("Classified %s on %s/%s from accumulated signals=%s", event_type, camera_id, tracking_id, accumulated)


class ClassifiedCandidateBus:
    def __init__(self, maxlen: int = 2000):
        from collections import deque

        self._items = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def publish(self, item: ClassifiedCandidate):
        with self._lock:
            self._items.append(item)

    def drain(self) -> List[ClassifiedCandidate]:
        with self._lock:
            items = list(self._items)
            self._items.clear()
        return items

    def peek_all(self) -> List[ClassifiedCandidate]:
        with self._lock:
            return list(self._items)


engine = EventEngine()

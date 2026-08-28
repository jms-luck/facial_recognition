"""Shared plumbing that Steps 14-24 (analytics) write "event candidates"
into. The actual Event Engine that reads this queue and correlates
candidates into verified events is built in Step 25 — this module only
defines the shared data shape and an in-memory bus so each analytic can be
implemented independently before the engine consuming them exists.
"""
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict

MAX_BUFFERED_CANDIDATES = 2000


@dataclass
class EventCandidate:
    event_type: str  # e.g. "virtual_fence_crossing", "loitering", "night_movement"
    camera_id: str
    tracking_id: str
    category: str  # "person" | "vehicle"
    timestamp: float = field(default_factory=time.time)
    details: Dict[str, Any] = field(default_factory=dict)


class CandidateBus:
    def __init__(self, maxlen: int = MAX_BUFFERED_CANDIDATES):
        self._items = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def publish(self, candidate: EventCandidate) -> None:
        with self._lock:
            self._items.append(candidate)

    def drain(self) -> list:
        """Pop everything currently buffered (used by the Step 25 engine)."""
        with self._lock:
            items = list(self._items)
            self._items.clear()
        return items

    def peek_all(self) -> list:
        with self._lock:
            return list(self._items)


bus = CandidateBus()

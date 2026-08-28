"""Step 7 — bounded per-camera frame queues.

NOTE: this package is named `queue`, matching the README's directory layout,
which shadows the Python stdlib `queue` module for any bare `import queue`
executed with backend/ on sys.path. Do not `import queue` (stdlib) anywhere
in this codebase — build on `collections.deque` + `threading.Lock` instead,
as done here.
"""
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Optional

MAX_QUEUE_SIZE = 5


@dataclass
class FrameItem:
    camera_id: str
    frame: Any
    timestamp: float
    frame_index: int


class FrameQueue:
    """Bounded queue that discards the oldest frame when full, so consumers
    always work on the most recent video instead of stale backlog."""

    def __init__(self, camera_id: str, maxsize: int = MAX_QUEUE_SIZE):
        self.camera_id = camera_id
        self.maxsize = maxsize
        self._items = deque(maxlen=maxsize)
        self._lock = threading.Lock()
        self._dropped_count = 0
        self._pushed_count = 0

    def push(self, frame: Any, frame_index: int) -> None:
        item = FrameItem(camera_id=self.camera_id, frame=frame, timestamp=time.time(), frame_index=frame_index)
        with self._lock:
            if len(self._items) >= self.maxsize:
                self._dropped_count += 1
            self._items.append(item)  # deque(maxlen=..) auto-evicts oldest on append when full
            self._pushed_count += 1

    def pop(self) -> Optional[FrameItem]:
        with self._lock:
            if not self._items:
                return None
            return self._items.popleft()

    def peek_latest(self) -> Optional[FrameItem]:
        with self._lock:
            if not self._items:
                return None
            return self._items[-1]

    def depth(self) -> int:
        with self._lock:
            return len(self._items)

    def stats(self) -> dict:
        with self._lock:
            return {
                "camera_id": self.camera_id,
                "depth": len(self._items),
                "max_size": self.maxsize,
                "pushed": self._pushed_count,
                "dropped": self._dropped_count,
            }


class FrameQueueRegistry:
    """Holds one FrameQueue per camera."""

    def __init__(self):
        self._queues: dict[str, FrameQueue] = {}
        self._lock = threading.Lock()

    def get_or_create(self, camera_id: str) -> FrameQueue:
        with self._lock:
            if camera_id not in self._queues:
                self._queues[camera_id] = FrameQueue(camera_id)
            return self._queues[camera_id]

    def get(self, camera_id: str) -> Optional[FrameQueue]:
        with self._lock:
            return self._queues.get(camera_id)

    def remove(self, camera_id: str) -> None:
        with self._lock:
            self._queues.pop(camera_id, None)

    def all_stats(self) -> list[dict]:
        with self._lock:
            queues = list(self._queues.values())
        return [q.stats() for q in queues]


registry = FrameQueueRegistry()

"""Step 29 — Video Debouncing.

Prevents repeated alerts from the same incident: once a track has a verified
event, further activity from that same track is folded into the SAME event
(cooldown), not a new one, until the incident ends (the track disappears)
or the cooldown window elapses.
"""
import threading
import time

COOLDOWN_SEC = 60.0


class Debouncer:
    def __init__(self):
        self._active: dict = {}  # (camera_id, tracking_id) -> {event_id, last_seen}
        self._lock = threading.Lock()

    def get_or_create(self, camera_id: str, tracking_id: str, event_id_factory):
        """Returns (event_id, is_new). is_new is False if this is a repeat
        detection folding into an already-open event for the same track."""
        key = (camera_id, tracking_id)
        now = time.time()
        with self._lock:
            entry = self._active.get(key)
            if entry and now - entry["last_seen"] <= COOLDOWN_SEC:
                entry["last_seen"] = now
                return entry["event_id"], False

            event_id = event_id_factory()
            self._active[key] = {"event_id": event_id, "last_seen": now}
            return event_id, True

    def release(self, camera_id: str, tracking_id: str):
        """Call when a track ends (exits/removed) so the next appearance of
        that ID starts a genuinely new incident rather than reusing this one."""
        with self._lock:
            self._active.pop((camera_id, tracking_id), None)

    def snapshot_keys(self):
        with self._lock:
            return list(self._active.keys())

    def sweep_expired(self):
        now = time.time()
        with self._lock:
            expired = [k for k, v in self._active.items() if now - v["last_seen"] > COOLDOWN_SEC]
            for k in expired:
                del self._active[k]


debouncer = Debouncer()

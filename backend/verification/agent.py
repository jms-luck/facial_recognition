"""Step 26 — Verification Agent.

Takes a classified event candidate (Step 25) and correlates identity,
location, time, and behavior into a VerificationReport before anything is
allowed to become an alert.

Step 27 — Evidence Requesting is folded in here as `evidence_sufficient`:
if the underlying track hasn't persisted long enough yet, the agent reports
insufficient evidence instead of verifying, so a single-frame blip can't
become an alarm. Because the Event Engine re-classifies a track on every
new signal it produces, calling verify() again later on the same track is
exactly "request more frames -> continue tracking -> re-evaluate".
"""
import datetime as dt
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from backend.analytics.night_motion import is_night

MIN_PERSIST_SEC = 2.0  # Step 27: minimum track duration before evidence is "sufficient"
REPEATED_ENTRY_WINDOW_SEC = 600.0  # 10 minutes
REPEATED_ENTRY_THRESHOLD = 2  # this many prior entries on the same identity/camera counts as "repeated"

RESTRICTED_ZONE_TYPES = {"intrusion_candidate", "unknown_person_candidate", "suspicious_movement_candidate"}


@dataclass
class VerificationReport:
    event_type: str
    camera_id: str
    tracking_id: str
    category: str
    identity_verification: str  # "authorized" | "unknown" | "not_applicable" (vehicles)
    location_verification: str  # "restricted_zone" | "general_area"
    time_verification: str  # "night" | "day"
    loitering: bool
    wrong_direction: bool
    repeated_entry: bool
    watchlist_match: bool
    evidence_sufficient: bool
    context: Dict[str, Any] = field(default_factory=dict)
    verified_at: float = field(default_factory=time.time)


class VerificationAgent:
    def __init__(self):
        self._entry_history: Dict[str, list] = {}  # "camera_id:identity" -> [timestamps]
        self._lock = threading.Lock()

    def verify(self, candidate) -> VerificationReport:
        ctx = candidate.context
        identity = ctx.get("identity")

        if candidate.category == "vehicle":
            identity_verification = "not_applicable"
        elif identity and identity != "unknown":
            identity_verification = "authorized"
        else:
            identity_verification = "unknown"

        location_verification = "restricted_zone" if candidate.event_type in RESTRICTED_ZONE_TYPES else "general_area"
        time_verification = "night" if is_night(dt.datetime.fromtimestamp(candidate.timestamp)) else "day"

        loitering = "loitering" in candidate.signals
        wrong_direction = "wrong_direction" in candidate.signals
        watchlist_match = "watchlist_vehicle" in candidate.signals
        repeated_entry = self._check_repeated_entry(candidate.camera_id, identity or candidate.tracking_id)

        duration_sec = ctx.get("duration_sec", 0.0)
        evidence_sufficient = duration_sec >= MIN_PERSIST_SEC

        return VerificationReport(
            event_type=candidate.event_type,
            camera_id=candidate.camera_id,
            tracking_id=candidate.tracking_id,
            category=candidate.category,
            identity_verification=identity_verification,
            location_verification=location_verification,
            time_verification=time_verification,
            loitering=loitering,
            wrong_direction=wrong_direction,
            repeated_entry=repeated_entry,
            watchlist_match=watchlist_match,
            evidence_sufficient=evidence_sufficient,
            context=ctx,
        )

    def _check_repeated_entry(self, camera_id: str, identity_key: str) -> bool:
        key = f"{camera_id}:{identity_key}"
        now = time.time()
        with self._lock:
            history = self._entry_history.setdefault(key, [])
            history[:] = [t for t in history if now - t <= REPEATED_ENTRY_WINDOW_SEC]
            is_repeated = len(history) >= REPEATED_ENTRY_THRESHOLD
            history.append(now)
            return is_repeated


agent = VerificationAgent()

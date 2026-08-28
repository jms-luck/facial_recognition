"""Step 30/32/33 — Event ID generation, DB persistence, and lifecycle.

Consumes classified candidates (Step 25) -> runs the Verification Agent
(Step 26/27) -> scores risk (Step 28) -> debounces (Step 29) -> persists as
an Event with a stable EVT-YYYYMMDD-XXXXX id (Step 30), capturing evidence
(Step 31) once verified, and moving it through the lifecycle (Step 33):

    DETECTED -> VERIFYING -> VERIFIED -> ALERT -> ACKNOWLEDGED
             -> UNDER_INVESTIGATION -> RESOLVED

ACKNOWLEDGED / UNDER_INVESTIGATION / RESOLVED are operator-driven (Step 35)
via the API, not set automatically here.
"""
import datetime as dt
import json
import logging
import threading
import time

from backend.database.database import SessionLocal
from backend.database.models import Event, EventStatusHistory, Verification, Evidence, AuditLog
from backend.events.event_engine import engine as event_engine
from backend.verification.agent import agent as verification_agent
from backend.verification import risk
from backend.verification.debouncer import debouncer
from backend.events import evidence as evidence_module
from backend.tracking.bytetrack import get_tracker

logger = logging.getLogger("ibvap.events.event_manager")

DRAIN_INTERVAL_SEC = 1.0
ALERT_SEVERITIES = {"MEDIUM", "HIGH", "CRITICAL"}


def generate_event_id(db) -> str:
    today = dt.datetime.utcnow().strftime("%Y%m%d")
    prefix = f"EVT-{today}-"
    count_today = db.query(Event).filter(Event.event_id.like(f"{prefix}%")).count()
    return f"{prefix}{count_today + 1:05d}"


class EventManager:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()
        self._subscribers = []  # callables invoked with the Event dict on create/update
        self._sub_lock = threading.Lock()

    def subscribe(self, callback):
        with self._sub_lock:
            self._subscribers.append(callback)

    def _notify(self, event_dict: dict):
        with self._sub_lock:
            subs = list(self._subscribers)
        for cb in subs:
            try:
                cb(event_dict)
            except Exception:
                logger.exception("Event subscriber raised")

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="event-manager", daemon=True)
        self._thread.start()
        logger.info("Event Manager started")

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self):
        while not self._stop_event.is_set():
            candidates = event_engine.output.drain()
            if not candidates:
                self._sweep_ended_tracks()
                time.sleep(DRAIN_INTERVAL_SEC)
                continue
            for candidate in candidates:
                try:
                    self._process(candidate)
                except Exception:
                    logger.exception("Failed to process candidate %s", candidate)

    def _sweep_ended_tracks(self):
        """Release the debouncer for tracks that no longer exist, so a
        person/vehicle re-appearing later starts a genuinely new event."""
        for (camera_id, tracking_id) in debouncer.snapshot_keys():
            tracker = get_tracker(camera_id)
            still_exists = any(t.track_id == tracking_id for t in tracker.tracked + tracker.lost)
            if not still_exists:
                debouncer.release(camera_id, tracking_id)

    def _process(self, candidate):
        report = verification_agent.verify(candidate)
        db = SessionLocal()
        try:
            event_id, is_new = debouncer.get_or_create(
                candidate.camera_id, candidate.tracking_id, lambda: generate_event_id(db)
            )

            event = db.query(Event).filter(Event.event_id == event_id).first()
            if event is None:
                event = Event(
                    event_id=event_id,
                    camera_id=candidate.camera_id,
                    tracking_id=candidate.tracking_id,
                    event_type=candidate.event_type,
                    category=candidate.category,
                    identity=report.context.get("identity"),
                    plate_number=report.context.get("plate_number"),
                    signals=json.dumps(candidate.signals),
                    status="DETECTED",
                    risk_score=0,
                    severity="LOW",
                )
                db.add(event)
                db.flush()
                self._transition(db, event, "DETECTED", actor="system", note="Event candidate observed")
            else:
                event.event_type = candidate.event_type
                event.identity = report.context.get("identity") or event.identity
                event.plate_number = report.context.get("plate_number") or event.plate_number
                event.signals = json.dumps(sorted(set(json.loads(event.signals or "[]")) | set(candidate.signals)))

            db.add(Verification(
                event_id=event_id,
                identity_verification=report.identity_verification,
                location_verification=report.location_verification,
                time_verification=report.time_verification,
                loitering=report.loitering,
                wrong_direction=report.wrong_direction,
                repeated_entry=report.repeated_entry,
                watchlist_match=report.watchlist_match,
                evidence_sufficient=report.evidence_sufficient,
            ))

            if not report.evidence_sufficient:
                if event.status == "DETECTED":
                    self._transition(db, event, "VERIFYING", actor="system", note="Awaiting temporal persistence")
                db.commit()
                return

            score, severity = risk.score_and_severity(report)
            event.risk_score = max(event.risk_score, score)
            event.severity = risk.severity(event.risk_score)

            if event.status in ("DETECTED", "VERIFYING"):
                self._transition(db, event, "VERIFIED", actor="system", note=f"risk_score={score}")
                evidence_paths = evidence_module.capture(event_id, candidate.camera_id, candidate.tracking_id, report)
                db.add(Evidence(event_id=event_id, **evidence_paths))

                if event.severity in ALERT_SEVERITIES:
                    self._transition(db, event, "ALERT", actor="system", note=f"severity={event.severity}")

            db.commit()
            self._notify(_event_to_dict(event))
        finally:
            db.close()

    def _transition(self, db, event: Event, status: str, actor: str, note: str = None):
        event.status = status
        db.add(EventStatusHistory(event_id=event.event_id, status=status, actor=actor, note=note))
        db.add(AuditLog(event_id=event.event_id, actor=actor, action=f"status:{status}", details=note))


def _event_to_dict(event: Event) -> dict:
    return {
        "event_id": event.event_id,
        "camera_id": event.camera_id,
        "tracking_id": event.tracking_id,
        "event_type": event.event_type,
        "category": event.category,
        "identity": event.identity,
        "plate_number": event.plate_number,
        "risk_score": event.risk_score,
        "severity": event.severity,
        "status": event.status,
    }


manager = EventManager()

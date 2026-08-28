"""Step 34/35 — Event Logging + Event Details API."""
import datetime as dt
import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import Event, Verification, Evidence, EventStatusHistory, AuditLog
from backend.tracking.bytetrack import get_tracker

router = APIRouter(prefix="/api/events", tags=["events"])

VALID_TRANSITIONS = {
    "ALERT": ["ACKNOWLEDGED"],
    "ACKNOWLEDGED": ["UNDER_INVESTIGATION", "RESOLVED"],
    "UNDER_INVESTIGATION": ["RESOLVED"],
    "VERIFIED": ["ACKNOWLEDGED"],
}


class EventOut(BaseModel):
    event_id: str
    camera_id: str
    tracking_id: str
    event_type: str
    category: str
    identity: Optional[str]
    plate_number: Optional[str]
    risk_score: int
    severity: str
    status: str
    signals: Optional[str]
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True


class OperatorAction(BaseModel):
    status: str
    actor: str = "operator"
    note: Optional[str] = None


@router.get("", response_model=list[EventOut])
def list_events(
    db: Session = Depends(get_db),
    camera_id: Optional[str] = None,
    event_type: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    q: Optional[str] = Query(None, description="search event id / tracking id / identity / plate"),
    since: Optional[dt.datetime] = None,
    limit: int = 200,
):
    query = db.query(Event)
    if camera_id:
        query = query.filter(Event.camera_id == camera_id)
    if event_type:
        query = query.filter(Event.event_type == event_type)
    if severity:
        query = query.filter(Event.severity == severity)
    if status:
        query = query.filter(Event.status == status)
    if since:
        query = query.filter(Event.created_at >= since)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (Event.event_id.like(like))
            | (Event.tracking_id.like(like))
            | (Event.identity.like(like))
            | (Event.plate_number.like(like))
        )
    return query.order_by(Event.created_at.desc()).limit(limit).all()


@router.get("/{event_id}")
def get_event_details(event_id: str, db: Session = Depends(get_db)):
    event = db.query(Event).filter(Event.event_id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    verifications = db.query(Verification).filter(Verification.event_id == event_id).order_by(Verification.created_at).all()
    evidence = db.query(Evidence).filter(Evidence.event_id == event_id).order_by(Evidence.created_at.desc()).first()
    history = db.query(EventStatusHistory).filter(EventStatusHistory.event_id == event_id).order_by(EventStatusHistory.created_at).all()
    audit = db.query(AuditLog).filter(AuditLog.event_id == event_id).order_by(AuditLog.created_at).all()

    tracker = get_tracker(event.camera_id)
    live_track = next((t for t in tracker.tracked + tracker.lost if t.track_id == event.tracking_id), None)

    trajectory = []
    if evidence and evidence.trajectory_path and os.path.exists(evidence.trajectory_path):
        with open(evidence.trajectory_path) as f:
            trajectory = json.load(f).get("points", [])
    elif live_track:
        trajectory = live_track.trajectory

    return {
        "event": EventOut.model_validate(event).model_dump(),
        "verifications": [
            {
                "identity_verification": v.identity_verification,
                "location_verification": v.location_verification,
                "time_verification": v.time_verification,
                "loitering": v.loitering,
                "wrong_direction": v.wrong_direction,
                "repeated_entry": v.repeated_entry,
                "watchlist_match": v.watchlist_match,
                "evidence_sufficient": v.evidence_sufficient,
                "created_at": v.created_at,
            }
            for v in verifications
        ],
        "evidence": None
        if not evidence
        else {
            "snapshot_path": evidence.snapshot_path,
            "clip_path": evidence.clip_path,
            "trajectory_path": evidence.trajectory_path,
            "verification_report_path": evidence.verification_report_path,
        },
        "trajectory": trajectory,
        "timeline": [{"status": h.status, "actor": h.actor, "note": h.note, "at": h.created_at} for h in history],
        "audit_log": [{"actor": a.actor, "action": a.action, "details": a.details, "at": a.created_at} for a in audit],
    }


@router.post("/{event_id}/action")
def apply_operator_action(event_id: str, payload: OperatorAction, db: Session = Depends(get_db)):
    event = db.query(Event).filter(Event.event_id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    allowed = VALID_TRANSITIONS.get(event.status, [])
    if payload.status not in allowed:
        raise HTTPException(status_code=422, detail=f"Cannot move event from {event.status} to {payload.status}")

    event.status = payload.status
    db.add(EventStatusHistory(event_id=event_id, status=payload.status, actor=payload.actor, note=payload.note))
    db.add(AuditLog(event_id=event_id, actor=payload.actor, action=f"status:{payload.status}", details=payload.note))
    db.commit()
    return {"event_id": event_id, "status": payload.status}

"""Step 40 — /api/alerts: events that reached alert-worthy severity."""
import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import Event
from backend.api.events import EventOut

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

ALERT_SEVERITIES = ["MEDIUM", "HIGH", "CRITICAL"]


@router.get("", response_model=list[EventOut])
def list_alerts(db: Session = Depends(get_db), status: Optional[str] = None, limit: int = 100):
    query = db.query(Event).filter(Event.severity.in_(ALERT_SEVERITIES))
    if status:
        query = query.filter(Event.status == status)
    return query.order_by(Event.created_at.desc()).limit(limit).all()

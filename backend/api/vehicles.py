"""Step 24 — Vehicle Watchlist API."""
import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import WatchlistVehicle
from backend.anpr import watchlist as watchlist_cache

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])


class WatchlistCreate(BaseModel):
    plate_number: str
    vehicle_type: Optional[str] = None
    description: Optional[str] = None
    watchlist_reason: str


class WatchlistOut(BaseModel):
    plate_number: str
    vehicle_type: Optional[str]
    description: Optional[str]
    watchlist_reason: str
    status: str
    created_at: dt.datetime

    class Config:
        from_attributes = True


@router.get("/watchlist", response_model=list[WatchlistOut])
def list_watchlist(db: Session = Depends(get_db)):
    return db.query(WatchlistVehicle).order_by(WatchlistVehicle.created_at.desc()).all()


@router.post("/watchlist", response_model=WatchlistOut, status_code=201)
def add_watchlist(payload: WatchlistCreate, db: Session = Depends(get_db)):
    plate = payload.plate_number.upper()
    if db.query(WatchlistVehicle).filter(WatchlistVehicle.plate_number == plate).first():
        raise HTTPException(status_code=409, detail=f"Plate {plate} already on watchlist")

    entry = WatchlistVehicle(
        plate_number=plate,
        vehicle_type=payload.vehicle_type,
        description=payload.description,
        watchlist_reason=payload.watchlist_reason,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    watchlist_cache.invalidate_cache()
    return entry


@router.delete("/watchlist/{plate_number}")
def remove_watchlist(plate_number: str, db: Session = Depends(get_db)):
    entry = db.query(WatchlistVehicle).filter(WatchlistVehicle.plate_number == plate_number.upper()).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Plate not found on watchlist")
    db.delete(entry)
    db.commit()
    watchlist_cache.invalidate_cache()
    return {"plate_number": plate_number, "deleted": True}

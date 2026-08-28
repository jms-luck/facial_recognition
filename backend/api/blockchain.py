"""Blockchain Evidence Integrity API."""
import os

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.blockchain.chain import get_blockchain
from backend.database.database import get_db
from backend.database.models import Event, Evidence

router = APIRouter(prefix="/api/blockchain", tags=["blockchain"])

STORAGE_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "storage", "evidence"
)


@router.get("/stats")
def blockchain_stats():
    """Get blockchain overview statistics."""
    bc = get_blockchain()
    return bc.get_stats()


@router.get("/chain")
def get_chain(offset: int = 0, limit: int = 50):
    """Get the blockchain (paginated, newest first)."""
    bc = get_blockchain()
    total = len(bc.chain)
    blocks = list(reversed(bc.chain))
    page = blocks[offset:offset + limit]
    # Strip large fields for list view
    slim_blocks = []
    for b in page:
        slim_blocks.append({
            "index": b["index"],
            "timestamp": b["timestamp"],
            "event_id": b["event_id"],
            "camera_id": b["camera_id"],
            "event_type": b["event_type"],
            "severity": b["severity"],
            "block_hash": b["block_hash"],
            "prev_hash": b["prev_hash"],
            "merkle_root": b["merkle_root"],
            "evidence_count": len(b.get("evidence_records", [])),
            "nonce": b["nonce"],
        })
    return {"total": total, "offset": offset, "limit": limit, "blocks": slim_blocks}


@router.get("/block/{index}")
def get_block(index: int):
    """Get a specific block by index."""
    bc = get_blockchain()
    if index < 0 or index >= len(bc.chain):
        raise HTTPException(status_code=404, detail="Block not found")
    return bc.chain[index]


@router.get("/verify")
def verify_chain():
    """Verify the entire blockchain integrity."""
    bc = get_blockchain()
    return bc.verify_chain()


@router.get("/verify/{event_id}")
def verify_event(event_id: str):
    """Verify a specific event's evidence integrity against the blockchain."""
    bc = get_blockchain()
    result = bc.verify_evidence(event_id)
    if not result["found"]:
        raise HTTPException(status_code=404, detail="Event not found in blockchain")
    return result


@router.post("/seal/{event_id}")
def seal_event(event_id: str, db: Session = Depends(get_db)):
    """Seal an event's evidence into the blockchain."""
    event = db.query(Event).filter(Event.event_id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    evidence_dir = os.path.join(STORAGE_ROOT, event_id)
    if not os.path.exists(evidence_dir):
        raise HTTPException(status_code=404, detail="No evidence directory found for this event")

    bc = get_blockchain()

    # Check if already sealed
    for block in bc.chain:
        if block["event_id"] == event_id:
            raise HTTPException(status_code=409, detail="Event already sealed in blockchain")

    block = bc.add_evidence_block(
        event_id=event_id,
        camera_id=event.camera_id,
        event_type=event.event_type,
        severity=event.severity,
        evidence_dir=evidence_dir,
    )

    return {"sealed": True, "block_index": block["index"], "block_hash": block["block_hash"]}


@router.post("/seal-all")
def seal_all_unsealed(db: Session = Depends(get_db)):
    """Seal all events that have evidence but aren't yet in the blockchain."""
    bc = get_blockchain()
    sealed_ids = {b["event_id"] for b in bc.chain}

    events = db.query(Event).all()
    newly_sealed = []

    for event in events:
        if event.event_id in sealed_ids:
            continue
        evidence_dir = os.path.join(STORAGE_ROOT, event.event_id)
        if not os.path.exists(evidence_dir):
            continue

        block = bc.add_evidence_block(
            event_id=event.event_id,
            camera_id=event.camera_id,
            event_type=event.event_type,
            severity=event.severity,
            evidence_dir=evidence_dir,
        )
        newly_sealed.append({
            "event_id": event.event_id,
            "block_index": block["index"],
            "block_hash": block["block_hash"],
        })

    return {"sealed_count": len(newly_sealed), "blocks": newly_sealed}

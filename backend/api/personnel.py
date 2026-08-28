"""Step 21 — Register Authorized Personnel, with multi-view support.

Registration: Photo(s) -> SCRFD -> AdaFace -> Embedding -> FAISS, with each
photo's FAISS Vector ID stored against the Person ID via PersonFace. A
person can be registered (and later extended) with several views —
front/left/right/different lighting — so live recognition (Step 22) can
match whichever angle best resembles what the camera actually sees, instead
of relying on a single photo.
"""
import datetime as dt
import logging
import os
import uuid
from typing import List, Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import Person, PersonFace
from backend.face.scrfd import get_detector as get_scrfd
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client
from backend.face.recognition import invalidate_vector_owner_cache

logger = logging.getLogger("ibvap.personnel")
router = APIRouter(prefix="/api/personnel", tags=["personnel"])

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PERSONNEL_DIR = os.path.join(IBVAP_ROOT, "storage", "personnel")
os.makedirs(PERSONNEL_DIR, exist_ok=True)


class PersonFaceOut(BaseModel):
    id: int
    label: Optional[str]
    det_score: Optional[float]
    created_at: dt.datetime

    class Config:
        from_attributes = True


class PersonOut(BaseModel):
    person_id: str
    name: str
    role: Optional[str]
    badge_id: Optional[str]
    assigned_bop: Optional[str]
    access_level: str
    validity_start: Optional[dt.datetime]
    validity_end: Optional[dt.datetime]
    face_count: int = 0

    class Config:
        from_attributes = True


class PersonDetailOut(PersonOut):
    faces: List[PersonFaceOut] = []


class _PreparedFace:
    """A face image that's passed SCRFD+AdaFace and is ready to be committed
    (FAISS vector added, file written, DB row built) — kept separate from
    actually committing so a batch of N photos either all succeed or none
    do, rather than leaving a person half-registered.
    """

    __slots__ = ("vector_id", "embedding", "image_array", "det_score", "label")

    def __init__(self, vector_id, embedding, image_array, det_score, label):
        self.vector_id = vector_id
        self.embedding = embedding
        self.image_array = image_array
        self.det_score = det_score
        self.label = label


async def _prepare_face(upload: UploadFile, label: Optional[str], index: int) -> _PreparedFace:
    image_bytes = await upload.read()
    image_array = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image_array is None:
        raise HTTPException(status_code=422, detail=f"Photo {index + 1}: could not decode the uploaded image")

    face = get_scrfd().best_face(image_array)
    if face is None or face.landmarks is None:
        raise HTTPException(status_code=422, detail=f"Photo {index + 1}: no face detected")

    aligned = align_face(image_array, face.landmarks)
    embedding = get_encoder().embed(aligned)
    vector_id = f"face-{uuid.uuid4().hex}"
    return _PreparedFace(vector_id, embedding, image_array, face.score, label)


def _commit_faces(person_id: str, prepared: List[_PreparedFace], db: Session) -> List[PersonFace]:
    """All photos have already passed detection/embedding by this point —
    only the FAISS/disk/DB writes remain, done together so a mid-batch
    failure doesn't leave the person with some views registered and others
    silently missing."""
    person_dir = os.path.join(PERSONNEL_DIR, person_id)
    os.makedirs(person_dir, exist_ok=True)

    added_vector_ids = []
    rows = []
    try:
        for p in prepared:
            if not faiss_client.add_vector(p.vector_id, p.embedding):
                raise HTTPException(status_code=503, detail="Face vector store is unavailable; registration aborted")
            added_vector_ids.append(p.vector_id)

            image_path = os.path.join(person_dir, f"{p.vector_id}.jpg")
            cv2.imwrite(image_path, p.image_array)

            row = PersonFace(
                person_id=person_id,
                label=p.label,
                image_path=image_path,
                faiss_vector_id=p.vector_id,
                det_score=float(p.det_score),
            )
            db.add(row)
            rows.append(row)
        return rows
    except Exception:
        for vid in added_vector_ids:
            faiss_client.remove_vector(vid)
        raise


@router.get("", response_model=list[PersonOut])
def list_personnel(db: Session = Depends(get_db)):
    people = db.query(Person).all()
    results = []
    for person in people:
        out = PersonOut.model_validate(person)
        out.face_count = db.query(PersonFace).filter(PersonFace.person_id == person.person_id).count()
        results.append(out)
    return results


@router.get("/{person_id}", response_model=PersonDetailOut)
def get_person(person_id: str, db: Session = Depends(get_db)):
    person = db.query(Person).filter(Person.person_id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")
    faces = db.query(PersonFace).filter(PersonFace.person_id == person_id).order_by(PersonFace.created_at).all()
    out = PersonDetailOut.model_validate(person)
    out.face_count = len(faces)
    out.faces = [PersonFaceOut.model_validate(f) for f in faces]
    return out


@router.get("/{person_id}/faces/{face_id}/image")
def get_face_image(person_id: str, face_id: int, db: Session = Depends(get_db)):
    face = db.query(PersonFace).filter(PersonFace.id == face_id, PersonFace.person_id == person_id).first()
    if not face or not os.path.exists(face.image_path):
        raise HTTPException(status_code=404, detail="Face image not found")
    with open(face.image_path, "rb") as f:
        return Response(content=f.read(), media_type="image/jpeg")


@router.post("/register", response_model=PersonDetailOut, status_code=201)
async def register_person(
    person_id: str = Form(...),
    name: str = Form(...),
    role: Optional[str] = Form(None),
    badge_id: Optional[str] = Form(None),
    assigned_bop: Optional[str] = Form(None),
    access_level: str = Form("standard"),
    validity_start: Optional[str] = Form(None),
    validity_end: Optional[str] = Form(None),
    face_images: List[UploadFile] = File(..., description="One or more photos — different angles/lighting improve recognition"),
    db: Session = Depends(get_db),
):
    if db.query(Person).filter(Person.person_id == person_id).first():
        raise HTTPException(status_code=409, detail=f"Person {person_id} already exists")
    if not face_images:
        raise HTTPException(status_code=422, detail="At least one face photo is required")

    prepared = [await _prepare_face(img, None, i) for i, img in enumerate(face_images)]

    person = Person(
        person_id=person_id,
        name=name,
        role=role,
        badge_id=badge_id,
        assigned_bop=assigned_bop,
        access_level=access_level,
        validity_start=_parse_dt(validity_start),
        validity_end=_parse_dt(validity_end),
    )
    db.add(person)
    faces = _commit_faces(person_id, prepared, db)
    db.commit()
    db.refresh(person)
    invalidate_vector_owner_cache()

    out = PersonDetailOut.model_validate(person)
    out.face_count = len(faces)
    out.faces = [PersonFaceOut.model_validate(f) for f in faces]
    return out


@router.post("/{person_id}/faces", response_model=PersonDetailOut, status_code=201)
async def add_person_faces(
    person_id: str,
    face_images: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    """Add one or more additional views to an already-registered person."""
    person = db.query(Person).filter(Person.person_id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")
    if not face_images:
        raise HTTPException(status_code=422, detail="At least one face photo is required")

    prepared = [await _prepare_face(img, None, i) for i, img in enumerate(face_images)]
    _commit_faces(person_id, prepared, db)
    db.commit()
    invalidate_vector_owner_cache()

    faces = db.query(PersonFace).filter(PersonFace.person_id == person_id).order_by(PersonFace.created_at).all()
    out = PersonDetailOut.model_validate(person)
    out.face_count = len(faces)
    out.faces = [PersonFaceOut.model_validate(f) for f in faces]
    return out


@router.delete("/{person_id}/faces/{face_id}")
def delete_person_face(person_id: str, face_id: int, db: Session = Depends(get_db)):
    face = db.query(PersonFace).filter(PersonFace.id == face_id, PersonFace.person_id == person_id).first()
    if not face:
        raise HTTPException(status_code=404, detail="Face not found")

    faiss_client.remove_vector(face.faiss_vector_id)
    if os.path.exists(face.image_path):
        os.remove(face.image_path)
    db.delete(face)
    db.commit()
    invalidate_vector_owner_cache()
    return {"person_id": person_id, "face_id": face_id, "deleted": True}


@router.delete("/{person_id}")
def delete_person(person_id: str, db: Session = Depends(get_db)):
    person = db.query(Person).filter(Person.person_id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    faces = db.query(PersonFace).filter(PersonFace.person_id == person_id).all()
    for face in faces:
        faiss_client.remove_vector(face.faiss_vector_id)
        if os.path.exists(face.image_path):
            os.remove(face.image_path)
        db.delete(face)

    db.delete(person)
    db.commit()
    invalidate_vector_owner_cache()
    return {"person_id": person_id, "deleted": True}


def _parse_dt(value: Optional[str]) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value)
    except ValueError:
        return None

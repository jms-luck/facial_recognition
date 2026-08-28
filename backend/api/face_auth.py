"""Facial Authentication API — register face, login with face.

Provides biometric login as an alternative to username/password.
Users enroll their face via a photo, and can then authenticate by
submitting a live face image instead of credentials.
"""
import logging
import secrets
from io import BytesIO
from typing import Optional

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import User
from backend.face.scrfd import get_detector as get_scrfd
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client
from backend.security.auth import create_token, get_current_user
from backend.security.rate_limit import auth_limiter
from backend.security.intrusion import ids

logger = logging.getLogger("ibvap.api.face_auth")
router = APIRouter(prefix="/api/auth/face", tags=["face-auth"])

FACE_AUTH_COLLECTION = "user_faces"
FACE_MATCH_THRESHOLD = float(__import__("os").environ.get("IBVAP_FACE_LOGIN_THRESHOLD", "0.40"))


def _extract_embedding(image_bytes: bytes) -> Optional[np.ndarray]:
    """Detect face, align, and extract 512-dim embedding from an image."""
    import cv2
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None

    detector = get_scrfd()
    face = detector.best_face(img)
    if face is None or face.landmarks is None:
        return None

    aligned = align_face(img, face.landmarks)
    embedding = get_encoder().embed(aligned)
    return embedding


@router.post("/enroll")
async def enroll_face(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Enroll the authenticated user's face for facial login.
    Requires a clear photo with one visible face."""
    db_user = db.query(User).filter(User.user_id == user["sub"]).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")

    image_bytes = await file.read()
    if len(image_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 10MB)")

    embedding = _extract_embedding(image_bytes)
    if embedding is None:
        raise HTTPException(
            status_code=400,
            detail="No face detected in image. Please upload a clear photo with your face visible.",
        )

    vector_id = f"UFACE-{db_user.user_id}-{secrets.token_hex(4)}"

    if db_user.face_vector_id:
        faiss_client.remove_vector(db_user.face_vector_id)

    success = faiss_client.add_vector(vector_id, embedding)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to store face embedding")

    db_user.face_vector_id = vector_id
    db.commit()

    logger.info("Face enrolled for user: %s", db_user.username)
    return {
        "status": "enrolled",
        "user_id": db_user.user_id,
        "username": db_user.username,
        "message": "Face enrolled successfully. You can now login with your face.",
    }


@router.post("/login")
async def face_login(
    file: UploadFile = File(...),
    request: Request = None,
    db: Session = Depends(get_db),
):
    """Authenticate using facial recognition. Submit a face image to login."""
    auth_limiter.check(request)
    client_ip = ids.get_client_ip(request)

    if ids.is_banned(client_ip):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="IP temporarily banned due to repeated failed attempts",
        )

    image_bytes = await file.read()
    if len(image_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 10MB)")

    embedding = _extract_embedding(image_bytes)
    if embedding is None:
        raise HTTPException(
            status_code=400,
            detail="No face detected. Ensure your face is clearly visible and well-lit.",
        )

    matches = faiss_client.search(embedding, top_k=3)
    if not matches:
        ids.record_failed_login(client_ip, "face_auth_unknown")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Face not recognized. Please use password login or enroll your face first.",
        )

    best_match = max(matches, key=lambda m: m["score"])

    if best_match["score"] < FACE_MATCH_THRESHOLD:
        ids.record_failed_login(client_ip, "face_auth_low_score")
        logger.warning("Face login failed: score %.3f < threshold %.3f from IP %s",
                       best_match["score"], FACE_MATCH_THRESHOLD, client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Face not recognized with sufficient confidence. Try again with better lighting.",
        )

    vector_id = best_match["vector_id"]
    db_user = db.query(User).filter(User.face_vector_id == vector_id).first()

    if not db_user:
        ids.record_failed_login(client_ip, "face_auth_no_user")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Face matched but no associated user account found.",
        )

    if not db_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    ids.record_successful_login(client_ip)
    token = create_token(db_user.user_id, db_user.username, db_user.role)
    logger.info("Face login successful: %s (score=%.3f) from IP %s",
                db_user.username, best_match["score"], client_ip)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": db_user.user_id,
        "username": db_user.username,
        "role": db_user.role,
        "full_name": db_user.full_name,
        "auth_method": "face",
        "confidence": round(best_match["score"], 3),
    }


@router.delete("/enroll")
async def remove_face(
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove the authenticated user's enrolled face."""
    db_user = db.query(User).filter(User.user_id == user["sub"]).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")

    if not db_user.face_vector_id:
        raise HTTPException(status_code=400, detail="No face enrolled for this user")

    faiss_client.remove_vector(db_user.face_vector_id)
    db_user.face_vector_id = None
    db.commit()

    logger.info("Face enrollment removed for user: %s", db_user.username)
    return {"status": "removed", "message": "Face enrollment deleted successfully."}


@router.get("/status")
async def face_auth_status(
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Check if the current user has a face enrolled."""
    db_user = db.query(User).filter(User.user_id == user["sub"]).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")

    return {
        "enrolled": db_user.face_vector_id is not None,
        "user_id": db_user.user_id,
        "username": db_user.username,
    }

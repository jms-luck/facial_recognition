"""Authentication API — login, register, user management."""
import logging
import secrets
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models import User
from backend.security.auth import (
    create_token, get_current_user, hash_password, require_role, verify_password,
)
from backend.security.rate_limit import auth_limiter
from backend.security.intrusion import ids

logger = logging.getLogger("ibvap.api.auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=100)
    role: str = Field(default="operator", pattern=r"^(admin|supervisor|operator)$")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    username: str
    role: str
    full_name: str


class UserOut(BaseModel):
    user_id: str
    username: str
    full_name: str
    role: str
    is_active: bool

    class Config:
        from_attributes = True


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authenticate and receive a JWT token."""
    auth_limiter.check(request)
    client_ip = ids.get_client_ip(request)

    if ids.is_banned(client_ip):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="IP temporarily banned due to repeated failed attempts",
        )

    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        ids.record_failed_login(client_ip, payload.username)
        logger.warning("Failed login attempt for user: %s from IP: %s", payload.username, client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    ids.record_successful_login(client_ip)
    token = create_token(user.user_id, user.username, user.role)
    logger.info("User logged in: %s (role=%s) from IP: %s", user.username, user.role, client_ip)

    return TokenResponse(
        access_token=token,
        user_id=user.user_id,
        username=user.username,
        role=user.role,
        full_name=user.full_name,
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Register a new user (first user becomes admin automatically)."""
    auth_limiter.check(request)

    existing = db.query(User).filter(User.username == payload.username).first()
    if existing:
        raise HTTPException(status_code=409, detail="Username already taken")

    # First user in the system becomes admin
    user_count = db.query(User).count()
    role = "admin" if user_count == 0 else payload.role

    user = User(
        user_id=f"USR-{secrets.token_hex(4).upper()}",
        username=payload.username,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    logger.info("New user registered: %s (role=%s)", user.username, user.role)
    return user


@router.get("/me", response_model=UserOut)
def get_me(user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get current authenticated user's profile."""
    db_user = db.query(User).filter(User.user_id == user["sub"]).first()
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


@router.get("/users", response_model=list[UserOut])
def list_users(user: dict = Depends(require_role("admin")), db: Session = Depends(get_db)):
    """List all users (admin only)."""
    return db.query(User).all()


@router.put("/users/{user_id}/role")
def update_user_role(
    user_id: str,
    role: str = Body(..., embed=True),
    admin: dict = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Change a user's role (admin only)."""
    if role not in ("admin", "supervisor", "operator"):
        raise HTTPException(status_code=400, detail="Invalid role")

    target = db.query(User).filter(User.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    target.role = role
    db.commit()
    return {"user_id": user_id, "role": role}


@router.put("/users/{user_id}/disable")
def disable_user(
    user_id: str,
    admin: dict = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Disable a user account (admin only)."""
    target = db.query(User).filter(User.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.user_id == admin["sub"]:
        raise HTTPException(status_code=400, detail="Cannot disable yourself")

    target.is_active = False
    db.commit()
    return {"user_id": user_id, "is_active": False}

import datetime as dt

from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey

from backend.database.database import Base


class User(Base):
    """System users with role-based access control."""
    __tablename__ = "users"

    user_id = Column(String, primary_key=True)
    username = Column(String, nullable=False, unique=True)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, nullable=False, default="operator")  # admin | supervisor | operator
    is_active = Column(Boolean, nullable=False, default=True)
    face_vector_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Camera(Base):
    __tablename__ = "cameras"

    camera_id = Column(String, primary_key=True)
    camera_name = Column(String, nullable=False)
    location = Column(String, nullable=False)
    rtsp_url = Column(String, nullable=False)
    username = Column(String, nullable=True)
    password = Column(String, nullable=True)
    status = Column(String, nullable=False, default="offline")  # online | offline | unknown
    resolution = Column(String, nullable=False, default="1920x1080")
    processing_fps = Column(Integer, nullable=False, default=5)
    roi = Column(Text, nullable=True)  # JSON-encoded ROI polygon
    virtual_fence = Column(Text, nullable=True)  # JSON-encoded fence polygon
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Person(Base):
    """Step 21 — authorized personnel registry."""

    __tablename__ = "persons"

    person_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    role = Column(String, nullable=True)
    badge_id = Column(String, nullable=True)
    assigned_bop = Column(String, nullable=True)
    access_level = Column(String, nullable=False, default="standard")
    validity_start = Column(DateTime, nullable=True)
    validity_end = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class PersonFace(Base):
    """Multi-view face registration: a person can have several registered
    views (front/left/right/different lighting/etc.), each its own FAISS
    vector — Step 21's "FAISS Vector ID -> Person ID" relationship, just
    one-to-many instead of one-to-one so recognition (Step 22) can match
    against whichever view best resembles the live camera angle."""

    __tablename__ = "person_faces"

    id = Column(Integer, primary_key=True, autoincrement=True)
    person_id = Column(String, ForeignKey("persons.person_id"), nullable=False)
    label = Column(String, nullable=True)  # optional operator note, e.g. "front", "left profile"
    image_path = Column(String, nullable=False)
    faiss_vector_id = Column(String, nullable=False, unique=True)
    det_score = Column(Float, nullable=True)  # SCRFD detection confidence for this photo
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class WatchlistVehicle(Base):
    """Step 24 — vehicle watchlist."""

    __tablename__ = "watchlist_vehicles"

    plate_number = Column(String, primary_key=True)
    vehicle_type = Column(String, nullable=True)
    description = Column(String, nullable=True)
    watchlist_reason = Column(String, nullable=False)
    status = Column(String, nullable=False, default="active")  # active | resolved
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Event(Base):
    """Step 32 — EVENTS table. Step 30's EVT-YYYYMMDD-XXXXX id is used as
    the same identifier across alert, evidence, verification report, event
    log, and timeline (Step 30)."""

    __tablename__ = "events"

    event_id = Column(String, primary_key=True)
    camera_id = Column(String, nullable=False)
    tracking_id = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    category = Column(String, nullable=False)  # person | vehicle
    identity = Column(String, nullable=True)
    plate_number = Column(String, nullable=True)
    risk_score = Column(Integer, nullable=False, default=0)
    severity = Column(String, nullable=False, default="LOW")  # LOW | MEDIUM | HIGH | CRITICAL
    status = Column(String, nullable=False, default="DETECTED")  # Step 33 lifecycle
    signals = Column(Text, nullable=True)  # JSON list of contributing analytic signal types
    created_at = Column(DateTime, default=dt.datetime.utcnow)
    updated_at = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow)


class EventStatusHistory(Base):
    """Step 33 — lifecycle history. Append-only: never overwrite past
    transitions, only add new ones."""

    __tablename__ = "event_status_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String, ForeignKey("events.event_id"), nullable=False)
    status = Column(String, nullable=False)
    note = Column(String, nullable=True)
    actor = Column(String, nullable=True)  # operator id, or "system"
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Verification(Base):
    """Step 32 — VERIFICATIONS table, one row per Step 26 verification run."""

    __tablename__ = "verifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String, ForeignKey("events.event_id"), nullable=False)
    identity_verification = Column(String, nullable=False)
    location_verification = Column(String, nullable=False)
    time_verification = Column(String, nullable=False)
    loitering = Column(Boolean, default=False)
    wrong_direction = Column(Boolean, default=False)
    repeated_entry = Column(Boolean, default=False)
    watchlist_match = Column(Boolean, default=False)
    evidence_sufficient = Column(Boolean, default=False)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Evidence(Base):
    """Step 31/32 — EVIDENCE table: snapshot, clip, trajectory, verification
    report bundle for a verified event."""

    __tablename__ = "evidence"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String, ForeignKey("events.event_id"), nullable=False)
    snapshot_path = Column(String, nullable=True)
    clip_path = Column(String, nullable=True)
    trajectory_path = Column(String, nullable=True)
    verification_report_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class AuditLog(Base):
    """Step 32/35 — AUDIT_LOG table: operator actions on events."""

    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String, ForeignKey("events.event_id"), nullable=True)
    actor = Column(String, nullable=False, default="system")
    action = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)

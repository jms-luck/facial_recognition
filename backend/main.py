import asyncio
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.database.database import init_db, SessionLocal
from backend.database.models import Camera
from backend.camera.manager import manager as camera_manager
from backend.detection.pipeline import manager as detection_manager
from backend.api.auth import router as auth_router
from backend.api.face_auth import router as face_auth_router
from backend.api.cameras import router as cameras_router
from backend.api.personnel import router as personnel_router
from backend.api.vehicles import router as vehicles_router
from backend.api.events import router as events_router
from backend.api.alerts import router as alerts_router
from backend.api.system import router as system_router
from backend.api.blockchain import router as blockchain_router
from backend.api.security import router as security_router
from backend.api.websocket import router as websocket_router, connections as ws_connections, periodic_status_broadcaster
from backend.events.event_engine import engine as event_engine
from backend.events.event_manager import manager as event_manager
from backend.security.headers import SecurityHeadersMiddleware
from backend.security.audit import AuditMiddleware

log_level = os.environ.get("IBVAP_LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, log_level, logging.INFO),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app):
    logger = logging.getLogger("ibvap.startup")
    try:
        init_db()
    except Exception as e:
        logger.error("Database init failed: %s — starting without DB", e)

    event_engine.start()
    event_manager.start()
    ws_connections.bind_loop(asyncio.get_event_loop())
    asyncio.create_task(periodic_status_broadcaster())

    try:
        db = SessionLocal()
        try:
            cameras = db.query(Camera).all()
            for cam in cameras:
                try:
                    camera_manager.start_worker(cam.camera_id, cam.rtsp_url, cam.username, cam.password)
                    detection_manager.start_worker(cam.camera_id, cam.roi, cam.virtual_fence)
                except Exception as e:
                    logger.error("Failed to start camera %s: %s", cam.camera_id, e)
        finally:
            db.close()
    except Exception as e:
        logger.error("Failed to load cameras from DB: %s", e)

    yield
    detection_manager.stop_all()
    camera_manager.stop_all()
    event_manager.stop()
    event_engine.stop()


app = FastAPI(title="IBVAP", description="Intelligent Border Video Analytics Platform", lifespan=lifespan)

cors_origins = os.environ.get("IBVAP_CORS_ORIGINS", "*")
allowed_origins = [o.strip() for o in cors_origins.split(",")] if cors_origins != "*" else ["*"]

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(AuditMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=cors_origins != "*",
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    expose_headers=["X-Request-ID"],
    max_age=600,
)


@app.get("/")
def root():
    return {"service": "IBVAP", "status": "running"}


app.include_router(auth_router)
app.include_router(face_auth_router)
app.include_router(cameras_router)
app.include_router(personnel_router)
app.include_router(vehicles_router)
app.include_router(events_router)
app.include_router(alerts_router)
app.include_router(system_router)
app.include_router(blockchain_router)
app.include_router(security_router)
app.include_router(websocket_router)

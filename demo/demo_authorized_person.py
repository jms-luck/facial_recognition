"""Step 43 — Demo Scenario: Authorized Person.

    Officer enters patrol zone -> YOLO11n -> ByteTrack -> P-001 -> SCRFD ->
    AdaFace -> FAISS -> Authorized -> Check zone/time -> Verification Agent
    -> NORMAL -> Log -> No critical alert

Demonstrates false-alert reduction: the officer crosses the same virtual
fence as demo_unknown_intruder.py, but because they're a registered,
authorized identity, the Verification Agent keeps the risk score low and
no ALERT is raised for the same physical action that IS alarmed there.

Run: python demo/demo_authorized_person.py
"""
import json
import time

from common import banner, TEST_ASSETS

from backend.face.scrfd import get_detector as get_scrfd
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client
from backend.camera.manager import manager as camera_manager
from backend.detection.pipeline import manager as detection_manager
from backend.events.event_engine import engine as event_engine
from backend.events.event_manager import manager as event_manager
from backend.database.database import init_db, SessionLocal
from backend.database.models import Event

import cv2

CAM = "DEMO-AUTHORIZED-CAM"
VIDEO = f"{TEST_ASSETS}/walking_person.mp4"
PERSON_ID = "OFFICER-DEMO"

banner("STEP 43 — DEMO: AUTHORIZED PERSON")

print("1. Registering the officer's face (SCRFD -> AdaFace -> FAISS)...")
photo = cv2.imread(f"{TEST_ASSETS}/zidane.jpg")
face = get_scrfd().best_face(photo)
aligned = align_face(photo, face.landmarks)
embedding = get_encoder().embed(aligned)
faiss_client.add_vector(PERSON_ID, embedding)
print(f"   Registered {PERSON_ID} (face score={face.score:.2f})")

print("2. Starting camera + detection pipeline with a virtual fence (patrol zone)...")
init_db()
event_engine.start()
event_manager.start()

fence = json.dumps([[0.5, 0.0], [1.0, 0.0], [1.0, 1.0], [0.5, 1.0]])
camera_manager.start_worker(CAM, VIDEO)
detection_manager.start_worker(CAM, roi_json=None, fence_json=fence)

print("3. Officer walks across frame and crosses into the patrol zone (~15s)...")
time.sleep(15)

camera_manager.stop_all()
detection_manager.stop_all()
time.sleep(1.5)
event_manager.stop()
event_engine.stop()

db = SessionLocal()
events = db.query(Event).filter(Event.camera_id == CAM).all()

banner("RESULT")
if not events:
    print("No event candidates were generated for this pass.")
else:
    for e in events:
        print(f"{e.event_id}: type={e.event_type} identity={e.identity} risk={e.risk_score} severity={e.severity} status={e.status}")
    critical = [e for e in events if e.severity in ("HIGH", "CRITICAL") or e.status == "ALERT"]
    if critical:
        print("\nUnexpected: an authorized officer still triggered an ALERT-level event.")
    else:
        print("\nNORMAL — identity verified as authorized, no critical alert raised.")

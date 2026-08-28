"""Step 44 — Demo Scenario: Unknown Intruder.

    Unknown person -> YOLO11n -> ByteTrack -> Restricted zone -> Virtual
    Fence Crossed -> SCRFD -> AdaFace -> Unknown -> Loitering ->
    Verification Agent -> Risk score -> Debouncing -> Alert -> Evidence ->
    Event Log

Uses an unregistered face (from bus.jpg — distinct from the officer
registered in demo_authorized_person.py) that walks into the same kind of
restricted zone and then stays put, so both Unknown-identity and Loitering
signals combine. Night Movement is reported honestly based on the real
clock at run time rather than faked, since Step 15's is_night() reads the
actual system time.

Run: python demo/demo_unknown_intruder.py
"""
import datetime as dt
import json
import time

from common import banner, TEST_ASSETS

from backend.camera.manager import manager as camera_manager
from backend.detection.pipeline import manager as detection_manager
from backend.events.event_engine import engine as event_engine
from backend.events.event_manager import manager as event_manager
from backend.database.database import init_db, SessionLocal
from backend.database.models import Event, Verification
from backend.analytics.night_motion import is_night

CAM = "DEMO-INTRUDER-CAM"
VIDEO = f"{TEST_ASSETS}/unknown_intruder.mp4"

banner("STEP 44 — DEMO: UNKNOWN INTRUDER")

now = dt.datetime.now()
print(f"Current time: {now.strftime('%H:%M')} — is_night()={is_night(now)}")
print("(Night Movement will only contribute to the risk score if this is actually true)")

init_db()
event_engine.start()
event_manager.start()

# Restricted zone covers most of the frame's right/center area, matching
# wherever the panned-in subject ends up.
fence = json.dumps([[0.35, 0.0], [1.0, 0.0], [1.0, 1.0], [0.35, 1.0]])
camera_manager.start_worker(CAM, VIDEO)
detection_manager.start_worker(CAM, roi_json=None, fence_json=fence)

print("\nIntruder walks into the restricted zone, then loiters (~55s to clear the loitering threshold)...")
time.sleep(55)

camera_manager.stop_all()
detection_manager.stop_all()
time.sleep(1.5)
event_manager.stop()
event_engine.stop()

db = SessionLocal()
events = db.query(Event).filter(Event.camera_id == CAM).all()

banner("RESULT")
if not events:
    print("No event candidates were generated — the video framing may not have crossed the fence. See ai/test_assets/unknown_intruder.mp4.")
else:
    for e in events:
        v = db.query(Verification).filter(Verification.event_id == e.event_id).order_by(Verification.created_at.desc()).first()
        print(f"{e.event_id}: type={e.event_type} identity={e.identity} risk={e.risk_score} severity={e.severity} status={e.status}")
        if v:
            print(f"   identity={v.identity_verification} location={v.location_verification} time={v.time_verification} loitering={v.loitering}")
    top = max(events, key=lambda e: e.risk_score)
    print(f"\nHighest-risk event: {top.event_id} — {top.risk_score} ({top.severity}), status={top.status}")

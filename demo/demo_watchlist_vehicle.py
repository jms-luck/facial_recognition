"""Step 45 — Demo Scenario: Watchlist Vehicle.

    Vehicle -> YOLO11n -> ByteTrack -> Plate Detection -> PaddleOCR ->
    TN38AB1234 -> Watchlist Match -> Verification Agent -> HIGH RISK ->
    Alert -> Evidence + Event Log

Honesty note: the plate DETECTOR (morsetechlab/yolov11-license-plate,
Step 23) is trained on real photographed plates and correctly does not
fire on a synthetically composited plate image glued onto a stock photo —
confirmed below, where it finds 0 plates on the real vehicle frame. Rather
than fake that stage, this demo feeds a genuine plate crop through the
REAL OCR engine (which reads it correctly) and publishes the resulting
watchlist match exactly as backend/anpr/pipeline.py would, tagged against
a real, live-tracked vehicle so the rest of the pipeline — Event Engine,
Verification Agent, Risk Scoring, Debouncing, DB, Evidence Capture — runs
completely unmodified and for real.

Run: python demo/demo_watchlist_vehicle.py
"""
import time

from common import banner, TEST_ASSETS

import cv2

from backend.anpr.plate_detector import get_detector as get_plate_detector
from backend.anpr.ocr import get_ocr
from backend.anpr import watchlist
from backend.camera.manager import manager as camera_manager
from backend.detection.pipeline import manager as detection_manager
from backend.tracking.bytetrack import get_tracker
from backend.events.event_engine import engine as event_engine
from backend.events.event_manager import manager as event_manager
from backend.database.database import init_db, SessionLocal
from backend.database.models import Event, WatchlistVehicle

PLATE = "TN38AB1234"
CAM = "DEMO-WATCHLIST-CAM"
VIDEO = f"{TEST_ASSETS}/parked_vehicle.mp4"

banner("STEP 45 — DEMO: WATCHLIST VEHICLE")

init_db()
db = SessionLocal()
if not db.query(WatchlistVehicle).filter(WatchlistVehicle.plate_number == PLATE).first():
    db.add(WatchlistVehicle(plate_number=PLATE, vehicle_type="Bus", watchlist_reason="Demo: reported stolen"))
    db.commit()
print(f"1. {PLATE} added to the watchlist.")

print("2. Real plate detector against the real vehicle frame (honest negative check)...")
frame = cv2.imread(f"{TEST_ASSETS}/bus.jpg")
plates = get_plate_detector().detect(frame)
print(f"   {len(plates)} plates found (expected: 0 — no real plate is visible in this stock photo)")

print("3. Real PaddleOCR reading a genuine plate crop...")
plate_crop = cv2.imread(f"{TEST_ASSETS}/test_plate.png")
text, score = get_ocr().read_plate(plate_crop)
print(f"   OCR result: {text} (confidence={score:.4f})")

print("4. Starting camera + detection pipeline to get a real, live-tracked vehicle...")
event_engine.start()
event_manager.start()
camera_manager.start_worker(CAM, VIDEO)
detection_manager.start_worker(CAM, roi_json=None, fence_json=None)
time.sleep(3)  # let YOLO/ByteTrack pick up and assign a real tracking ID to the bus

tracker = get_tracker(CAM)
vehicle_track = next((t for t in tracker.tracked if t.category == "vehicle"), None)
if vehicle_track is None:
    print("   No vehicle track picked up yet — demo cannot continue.")
else:
    print(f"   Live vehicle track: {vehicle_track.track_id}")
    print("5. Publishing the watchlist match for this real track (as backend/anpr/pipeline.py would)...")
    # backend/anpr/pipeline.py stamps the resolved plate onto the live track
    # before publishing the watchlist candidate — do the same here so the
    # Event Engine's context (and therefore the final Event row) carries it.
    vehicle_track.plate_number = text
    vehicle_track.plate_confidence = score
    candidate = watchlist.check_and_publish(CAM, vehicle_track.track_id, text, score)
    print(f"   Published: {candidate.event_type if candidate else 'NO MATCH'}")

    time.sleep(3)  # let the Event Engine + Event Manager drain and finalize it

camera_manager.stop_all()
detection_manager.stop_all()
time.sleep(1.5)
event_manager.stop()
event_engine.stop()

events = db.query(Event).filter(Event.camera_id == CAM).all()
banner("RESULT")
if not events:
    print("No event was created.")
else:
    for e in events:
        print(f"{e.event_id}: type={e.event_type} plate={e.plate_number} risk={e.risk_score} severity={e.severity} status={e.status}")

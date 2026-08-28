"""Step 13 — ties Steps 7-12 together into a live per-camera loop:

    Frame Queue -> YOLO11n (Step 11) -> ByteTrack (Step 12) -> Track Registry

and reports activity back to the CPU Scheduler (Step 9) so cameras with
people on them get sampled faster than idle ones.
"""
import logging
import threading
import time
from typing import Optional

from backend.detection.yolo import get_detector
from backend.queue.frame_queue import registry as queue_registry
from backend.queue.scheduler import scheduler, PERSON_DETECTED
from backend.tracking.bytetrack import get_tracker
from backend.tracking.registry import registry as track_registry
from backend.analytics.virtual_fence import get_monitor as get_fence_monitor
from backend.analytics.night_motion import get_monitor as get_night_monitor
from backend.analytics.loitering import get_monitor as get_loitering_monitor
from backend.analytics.direction import get_monitor as get_direction_monitor
from backend.face.recognition import get_monitor as get_face_monitor
from backend.anpr.pipeline import get_monitor as get_anpr_monitor

logger = logging.getLogger("ibvap.detection.pipeline")

IDLE_POLL_SEC = 0.05


class DetectionWorker:
    def __init__(self, camera_id: str, roi_json: Optional[str] = None, fence_json: Optional[str] = None):
        self.camera_id = camera_id
        self.roi_json = roi_json
        self.fence_json = fence_json  # Step 14; live-editable via set_fence() (wired up in Step 37)

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        self.frames_processed = 0
        self.last_infer_ms = 0.0

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name=f"detect-{self.camera_id}", daemon=True)
        self._thread.start()
        logger.info("Started detection pipeline for %s", self.camera_id)

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Stopped detection pipeline for %s", self.camera_id)

    def set_fence(self, fence_json: Optional[str]):
        self.fence_json = fence_json

    def set_roi(self, roi_json: Optional[str]):
        self.roi_json = roi_json

    def _run(self):
        detector = get_detector()
        queue = queue_registry.get_or_create(self.camera_id)
        tracker = get_tracker(self.camera_id)
        fence_monitor = get_fence_monitor(self.camera_id)
        night_monitor = get_night_monitor(self.camera_id)
        loitering_monitor = get_loitering_monitor(self.camera_id)
        direction_monitor = get_direction_monitor(self.camera_id)
        face_monitor = get_face_monitor(self.camera_id)
        anpr_monitor = get_anpr_monitor(self.camera_id)

        while not self._stop_event.is_set():
            item = queue.pop()
            if item is None:
                time.sleep(IDLE_POLL_SEC)
                continue

            t0 = time.time()
            detections = detector.infer(item.frame, self.camera_id, self.roi_json)
            tracks = tracker.update(detections, self.camera_id)
            track_registry.step(self.camera_id, tracks)
            fence_monitor.check(tracks, self.fence_json, item.frame.shape)
            night_monitor.check(tracks)
            loitering_monitor.check(tracks)
            direction_monitor.check(tracks)

            face_monitor.check(item.frame, tracks)
            for t in tracks:
                if t.category != "person":
                    continue
                cached = face_monitor.identity_for(t.track_id)
                if cached:
                    t.identity = cached["identity"]
                    t.identity_score = cached["score"]

            anpr_monitor.check(item.frame, tracks)
            for t in tracks:
                if t.category != "vehicle":
                    continue
                cached = anpr_monitor.plate_for(t.track_id)
                if cached:
                    t.plate_number = cached["plate_number"]
                    t.plate_confidence = cached["confidence"]

            self.last_infer_ms = (time.time() - t0) * 1000
            self.frames_processed += 1

            if any(t.category in ("person", "animal") for t in tracks):
                scheduler.report_activity(self.camera_id, PERSON_DETECTED)

    def health(self) -> dict:
        return {
            "camera_id": self.camera_id,
            "frames_processed": self.frames_processed,
            "last_infer_ms": round(self.last_infer_ms, 1),
        }


class DetectionManager:
    def __init__(self):
        self._workers: dict = {}
        self._lock = threading.Lock()

    def start_worker(self, camera_id: str, roi_json: Optional[str] = None, fence_json: Optional[str] = None) -> DetectionWorker:
        with self._lock:
            existing = self._workers.get(camera_id)
            if existing:
                existing.stop()
            worker = DetectionWorker(camera_id, roi_json, fence_json)
            self._workers[camera_id] = worker
        worker.start()
        return worker

    def get_worker(self, camera_id: str) -> Optional[DetectionWorker]:
        with self._lock:
            return self._workers.get(camera_id)

    def stop_worker(self, camera_id: str):
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker:
            worker.stop()

    def all_workers(self):
        with self._lock:
            return list(self._workers.values())

    def stop_all(self):
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for w in workers:
            w.stop()


manager = DetectionManager()

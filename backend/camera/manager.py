"""Step 6 — Camera Manager.

Owns the fleet of CameraWorker instances (one per active camera) and starts /
stops them as cameras are added, removed, or the service boots.
"""
import logging
import threading

from backend.camera.worker import CameraWorker
from backend.queue.frame_queue import registry as queue_registry
from backend.queue.scheduler import scheduler

logger = logging.getLogger("ibvap.camera.manager")


class CameraManager:
    def __init__(self):
        self._workers: dict[str, CameraWorker] = {}
        self._lock = threading.Lock()

    def start_worker(self, camera_id: str, rtsp_url: str, username=None, password=None) -> CameraWorker:
        with self._lock:
            existing = self._workers.get(camera_id)
            if existing:
                existing.stop()
            worker = CameraWorker(camera_id, rtsp_url, username, password)
            self._workers[camera_id] = worker
        worker.start()
        return worker

    def stop_worker(self, camera_id: str) -> None:
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker:
            worker.stop()
        queue_registry.remove(camera_id)
        scheduler.unregister_camera(camera_id)

    def get_worker(self, camera_id: str):
        with self._lock:
            return self._workers.get(camera_id)

    def all_workers(self):
        with self._lock:
            return list(self._workers.values())

    def start_all_active(self, cameras):
        """cameras: iterable of Camera ORM rows with status == 'online'."""
        for cam in cameras:
            if cam.status == "online":
                self.start_worker(cam.camera_id, cam.rtsp_url, cam.username, cam.password)

    def stop_all(self):
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for w in workers:
            w.stop()


manager = CameraManager()

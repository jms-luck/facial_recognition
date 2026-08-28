"""Step 6 — Camera Workers.

One worker per active camera. A worker only connects to RTSP, reads frames,
stamps them with camera ID + timestamp, and pushes samples into that
camera's bounded frame queue (Step 7) at the CPU Scheduler's current target
FPS (Steps 8-9). It deliberately does NOT run any AI inference.
"""
import logging
import threading
import time
from collections import deque
from typing import Optional

import cv2

from backend.camera.stream import build_source
from backend.queue.frame_queue import registry as queue_registry
from backend.queue.scheduler import scheduler

logger = logging.getLogger("ibvap.camera.worker")

RECONNECT_BACKOFF_SEC = 3.0
CLIP_BUFFER_SEC = 8.0  # Step 31: how much recent video an evidence clip covers
CLIP_BUFFER_FPS = 8  # frames/sec kept for the clip buffer, independent of AI sampling rate


class CameraWorker:
    def __init__(self, camera_id: str, rtsp_url: str, username=None, password=None):
        self.camera_id = camera_id
        self.rtsp_url = rtsp_url
        self.username = username
        self.password = password

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        self.connected = False
        self.connecting = False
        self.last_frame_time: float = 0.0
        self.frames_read = 0
        self.frames_sampled = 0
        self._latest_frame = None
        self._clip_buffer = deque(maxlen=CLIP_BUFFER_FPS * int(CLIP_BUFFER_SEC + 1))
        self._achieved_fps = 0.0
        self._fps_window_start = time.time()
        self._fps_window_count = 0

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name=f"worker-{self.camera_id}", daemon=True)
        self._thread.start()
        logger.info("Started worker for %s", self.camera_id)

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.connected = False
        self.connecting = False
        logger.info("Stopped worker for %s", self.camera_id)

    def get_latest_frame(self):
        with self._lock:
            return None if self._latest_frame is None else self._latest_frame.copy()

    def get_clip_frames(self) -> list:
        """Returns the last ~CLIP_BUFFER_SEC seconds of frames as
        [(timestamp, frame), ...], oldest first, for Step 31 evidence clips.
        Stored JPEG-encoded to keep the buffer's memory footprint sane; this
        decodes them back to raw BGR frames on demand."""
        with self._lock:
            buffered = list(self._clip_buffer)
        return [(ts, cv2.imdecode(jpg, cv2.IMREAD_COLOR)) for ts, jpg in buffered]

    def health(self) -> dict:
        return {
            "camera_id": self.camera_id,
            "connected": self.connected,
            "frames_read": self.frames_read,
            "frames_sampled": self.frames_sampled,
            "achieved_fps": round(self._achieved_fps, 1),
            "last_frame_time": self.last_frame_time,
        }

    def _run(self):
        source = build_source(self.rtsp_url, self.username, self.password)
        queue = queue_registry.get_or_create(self.camera_id)
        scheduler.register_camera(self.camera_id)
        self.connecting = True

        while not self._stop_event.is_set():
            cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                self.connected = False
                self.connecting = True
                logger.warning("Camera %s: failed to open source, retrying in %ss", self.camera_id, RECONNECT_BACKOFF_SEC)
                cap.release()
                if self._stop_event.wait(RECONNECT_BACKOFF_SEC):
                    break
                continue

            self.connected = True
            self.connecting = False
            last_sample_time = 0.0
            last_clip_time = 0.0
            clip_interval = 1.0 / CLIP_BUFFER_FPS

            # A local test-video file decodes far faster than real time, which
            # would make achieved-FPS / CPU-scheduler metrics meaningless. Pace
            # it to its own native FPS so it behaves like a real camera feed.
            # Real RTSP/webcam sources are naturally paced by the source itself.
            is_local_file = isinstance(source, str) and not source.startswith(("rtsp://", "rtmp://", "rtsps://", "http://", "https://"))
            native_fps = cap.get(cv2.CAP_PROP_FPS) if is_local_file else 0
            if not native_fps or native_fps <= 0:
                native_fps = 25.0
            next_frame_due = time.time()

            while not self._stop_event.is_set():
                if is_local_file:
                    now = time.time()
                    if now < next_frame_due:
                        time.sleep(next_frame_due - now)
                    next_frame_due += 1.0 / native_fps

                ok, frame = cap.read()
                if not ok or frame is None:
                    # For a looping local test file, restart from the beginning
                    # instead of treating end-of-file as a disconnect.
                    if is_local_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        next_frame_due = time.time()
                        continue
                    logger.warning("Camera %s: lost stream, reconnecting", self.camera_id)
                    break

                now = time.time()
                self.frames_read += 1
                self.last_frame_time = now
                with self._lock:
                    self._latest_frame = frame

                if now - last_clip_time >= clip_interval:
                    ok_enc, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if ok_enc:
                        with self._lock:
                            self._clip_buffer.append((now, jpg))
                    last_clip_time = now

                self._track_achieved_fps(now)

                target_fps = scheduler.get_target_fps(self.camera_id)
                sample_interval = 1.0 / max(target_fps, 1)
                if now - last_sample_time >= sample_interval:
                    queue.push(frame, self.frames_read)
                    self.frames_sampled += 1
                    last_sample_time = now

            cap.release()
            self.connected = False
            self.connecting = True

    def _track_achieved_fps(self, now: float):
        self._fps_window_count += 1
        elapsed = now - self._fps_window_start
        if elapsed >= 1.0:
            self._achieved_fps = self._fps_window_count / elapsed
            self._fps_window_count = 0
            self._fps_window_start = now

"""RTSP/video-source connection helpers shared by the Add-Camera test flow (Step 4)
and the camera workers (Step 6).
"""
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from typing import Optional
from urllib.parse import quote, urlsplit, urlunsplit

import cv2

# NOTE: OPENCV_FFMPEG_CAPTURE_OPTIONS is NOT set globally — it interferes
# with RTMP and non-standard RTSP ports. Timeouts are instead enforced by
# the thread-based wrapper in test_connection() and the worker's reconnect loop.


def build_source(rtsp_url: str, username: Optional[str] = None, password: Optional[str] = None):
    """Return an OpenCV VideoCapture source.

    Accepts:
    - rtsp:// / rtsps:// (standard CCTV)
    - rtmp:// / rtmps:// (Wowza, YouTube Live, etc.)
    - http:// / https:// (MJPEG, HLS)
    - udp:// / tcp:// (raw transport streams)
    - Local video file path (for testing without hardware)
    - Bare integer string for webcam index (e.g. "0")
    """
    if re.fullmatch(r"\d+", rtsp_url.strip()):
        return int(rtsp_url.strip())

    schemes_with_auth = ("rtsp://", "rtsps://", "rtmp://", "rtmps://")
    if username and password and any(rtsp_url.startswith(s) for s in schemes_with_auth) and "@" not in rtsp_url:
        parts = urlsplit(rtsp_url)
        netloc = f"{quote(username)}:{quote(password)}@{parts.netloc}"
        rtsp_url = urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))

    return rtsp_url


# cv2.VideoCapture's open()/read() calls are blocking C calls that do not
# honor Python-level timeouts or GIL interruption, and FFmpeg's own timeout
# options are unreliable against a blackholed host (packets silently
# dropped) on Windows. Running the attempt in a worker thread with a hard
# future.result(timeout=...) is what actually guarantees Test Connection
# returns within a bounded time.
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ibvap-camtest")


def _attempt_open_and_read(source, read_timeout_sec: float):
    cap = cv2.VideoCapture(source)
    try:
        if not cap.isOpened():
            return False, "Unable to connect: stream could not be opened", None

        start = time.time()
        ok, frame = False, None
        while time.time() - start < read_timeout_sec:
            ok, frame = cap.read()
            if ok:
                break
        if not ok or frame is None:
            return False, "Unable to connect: no frames received before timeout", None
        return True, "Camera connection successful", tuple(frame.shape)
    finally:
        cap.release()


def test_connection(rtsp_url: str, username: Optional[str] = None, password: Optional[str] = None, timeout_sec: float = 12.0):
    """Attempt to open the stream and read a single frame.

    Returns (success: bool, message: str, frame_shape: tuple | None). Always
    returns within roughly timeout_sec, even against an unreachable/blackholed
    host, by bounding the blocking OpenCV call in a worker thread.
    """
    source = build_source(rtsp_url, username, password)
    future = _executor.submit(_attempt_open_and_read, source, timeout_sec)
    try:
        return future.result(timeout=timeout_sec)
    except FutureTimeoutError:
        return False, "Unable to connect: timed out", None

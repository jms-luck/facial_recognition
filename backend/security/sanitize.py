"""Input Sanitization Utilities.

Provides reusable validators for user-supplied inputs across
the API to prevent injection attacks at the application boundary.
"""
import os
import re
from typing import Optional

SAFE_STRING_PATTERN = re.compile(r"^[a-zA-Z0-9\s\-_.,;:!?@#%()\[\]{}/\\'+\"]*$")
CAMERA_ID_PATTERN = re.compile(r"^CAM-[A-Z0-9]{4,12}$")
EVENT_ID_PATTERN = re.compile(r"^EVT-\d{8}-\d{5}$")
PLATE_PATTERN = re.compile(r"^[A-Z0-9\- ]{2,15}$")


def sanitize_string(value: str, max_length: int = 500) -> str:
    """Strip control characters and limit length."""
    if not value:
        return ""
    cleaned = "".join(ch for ch in value if ch.isprintable())
    return cleaned[:max_length]


def is_safe_string(value: str) -> bool:
    """Check that a string contains no injection-risky characters."""
    return bool(SAFE_STRING_PATTERN.match(value))


def validate_camera_id(camera_id: str) -> bool:
    return bool(CAMERA_ID_PATTERN.match(camera_id))


def validate_event_id(event_id: str) -> bool:
    return bool(EVENT_ID_PATTERN.match(event_id))


def validate_plate_number(plate: str) -> bool:
    return bool(PLATE_PATTERN.match(plate.upper()))


def sanitize_filename(filename: str) -> str:
    """Remove path traversal attempts from filenames."""
    cleaned = filename.replace("..", "").replace("/", "").replace("\\", "")
    cleaned = re.sub(r"[^\w.\-]", "_", cleaned)
    return cleaned[:255]


def sanitize_url(url: str) -> Optional[str]:
    """Validate stream URLs — reject javascript: and data: schemes.
    Allows rtsp, rtsps, rtmp, rtmps, http, https, local files, and webcam indexes."""
    if not url:
        return None
    url = url.strip()
    if re.fullmatch(r"\d+", url):
        return url
    if os.path.exists(url):
        return url
    allowed_schemes = ("rtsp://", "rtsps://", "rtmp://", "rtmps://", "http://", "https://", "udp://", "tcp://")
    if not any(url.lower().startswith(s) for s in allowed_schemes):
        return None
    if any(c in url for c in ("<", ">", "'", '"', ";", "|", "`")):
        return None
    return url

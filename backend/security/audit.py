"""Security Audit Trail Middleware.

Logs all API requests with structured fields:
- Timestamp (ISO-8601), IP, method, path, status code
- User identity (from JWT if present)
- Request duration
- Threat flags from IDS

Provides both file-based persistent audit trail and in-memory queryable log.
"""
import json
import logging
import os
import time
from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from backend.security.intrusion import ids

logger = logging.getLogger("ibvap.security.audit")

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUDIT_LOG_DIR = os.path.join(IBVAP_ROOT, "storage", "audit_logs")
os.makedirs(AUDIT_LOG_DIR, exist_ok=True)

SENSITIVE_PATHS = {"/api/auth/login", "/api/auth/register", "/api/auth/face/login", "/api/auth/face/enroll"}
SKIP_PATHS = {"/api/system/status", "/ws", "/favicon.ico"}

MAX_MEMORY_ENTRIES = 500


class AuditStore:
    """In-memory + file-based audit trail."""

    def __init__(self):
        self._entries = deque(maxlen=MAX_MEMORY_ENTRIES)
        self._lock = Lock()
        self._log_file = os.path.join(AUDIT_LOG_DIR, f"audit_{datetime.now(timezone.utc).strftime('%Y%m%d')}.jsonl")

    def _rotate_file(self):
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        expected = os.path.join(AUDIT_LOG_DIR, f"audit_{today}.jsonl")
        if self._log_file != expected:
            self._log_file = expected

    def add(self, entry: dict):
        with self._lock:
            self._entries.append(entry)
        self._rotate_file()
        try:
            with open(self._log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, default=str) + "\n")
        except OSError:
            pass

    def recent(self, limit: int = 50) -> list:
        with self._lock:
            return list(self._entries)[-limit:]

    def search(self, ip: Optional[str] = None, path: Optional[str] = None, user: Optional[str] = None, limit: int = 50) -> list:
        with self._lock:
            entries = list(self._entries)
        results = []
        for e in reversed(entries):
            if ip and e.get("ip") != ip:
                continue
            if path and path not in e.get("path", ""):
                continue
            if user and e.get("user") != user:
                continue
            results.append(e)
            if len(results) >= limit:
                break
        return results


audit_store = AuditStore()


def _extract_user_from_request(request: Request) -> Optional[str]:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        return None
    try:
        import base64
        token = auth[7:]
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (4 - len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return payload.get("username")
    except Exception:
        return None


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        ip = ids.get_client_ip(request)
        path = request.url.path
        method = request.method

        if any(path.startswith(sp) for sp in SKIP_PATHS):
            return await call_next(request)

        threat = ids.check_request(request)
        if threat:
            logger.warning("THREAT [%s] from %s: %s %s", threat, ip, method, path)

        response: Response = await call_next(request)
        duration_ms = round((time.time() - start) * 1000, 1)
        status_code = response.status_code

        user = _extract_user_from_request(request)
        is_sensitive = any(path.startswith(sp) for sp in SENSITIVE_PATHS)

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ip": ip,
            "method": method,
            "path": path,
            "status": status_code,
            "duration_ms": duration_ms,
            "user": user,
            "sensitive": is_sensitive,
            "threat": threat,
        }

        if is_sensitive or status_code >= 400 or threat:
            level = "WARNING" if status_code >= 400 or threat else "INFO"
            entry["level"] = level
            audit_store.add(entry)
            logger.log(
                logging.WARNING if level == "WARNING" else logging.INFO,
                "AUDIT | %s %s %s | %d | %.0fms | user=%s | ip=%s%s",
                method, path,
                "[SENSITIVE]" if is_sensitive else "",
                status_code, duration_ms,
                user or "anonymous", ip,
                f" | THREAT={threat}" if threat else "",
            )
        else:
            entry["level"] = "DEBUG"
            audit_store.add(entry)

        return response

"""Intrusion Detection & Prevention System (IDS/IPS).

Tracks suspicious activity per IP:
- Failed login attempts -> temporary IP ban after threshold
- Request anomaly detection (unusual payload sizes, SQLi patterns)
- Brute-force protection with exponential backoff bans
"""
import logging
import re
import threading
import time
from collections import defaultdict
from typing import Optional

from fastapi import HTTPException, Request, status

logger = logging.getLogger("ibvap.security.ids")

SQLI_PATTERNS = [
    re.compile(r"(\b(SELECT|INSERT|UPDATE|DELETE|DROP|UNION|ALTER)\b.*\b(FROM|INTO|SET|TABLE|ALL)\b)", re.IGNORECASE),
    re.compile(r"('|\"|;|--|\b(OR|AND)\b\s+\d+\s*=\s*\d+)", re.IGNORECASE),
    re.compile(r"(/\*|\*/|xp_|exec\s*\(|execute\s*\()", re.IGNORECASE),
]

XSS_PATTERNS = [
    re.compile(r"<script[^>]*>", re.IGNORECASE),
    re.compile(r"(javascript|vbscript|data):", re.IGNORECASE),
    re.compile(r"on(load|error|click|mouseover|submit)\s*=", re.IGNORECASE),
]

PATH_TRAVERSAL_PATTERNS = [
    re.compile(r"\.\./"),
    re.compile(r"\\\.\\\.\\\\"),
    re.compile(r"%2e%2e[/\\]", re.IGNORECASE),
]


class IntrusionDetector:
    """Tracks failed attempts and bans IPs that exceed thresholds."""

    def __init__(
        self,
        max_failed_logins: int = 5,
        ban_duration_base_sec: int = 300,
        max_ban_duration_sec: int = 3600,
    ):
        self.max_failed_logins = max_failed_logins
        self.ban_duration_base = ban_duration_base_sec
        self.max_ban_duration = max_ban_duration_sec

        self._failed_logins: dict[str, list[float]] = defaultdict(list)
        self._bans: dict[str, float] = {}
        self._ban_counts: dict[str, int] = defaultdict(int)
        self._threat_log: list[dict] = []
        self._lock = threading.Lock()

    def get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def is_banned(self, ip: str) -> bool:
        with self._lock:
            if ip in self._bans:
                if time.time() < self._bans[ip]:
                    return True
                del self._bans[ip]
            return False

    def record_failed_login(self, ip: str, username: str):
        with self._lock:
            now = time.time()
            self._failed_logins[ip].append(now)

            window = [t for t in self._failed_logins[ip] if now - t < 600]
            self._failed_logins[ip] = window

            if len(window) >= self.max_failed_logins:
                self._ban_counts[ip] += 1
                ban_multiplier = min(self._ban_counts[ip], 4)
                ban_duration = min(
                    self.ban_duration_base * (2 ** (ban_multiplier - 1)),
                    self.max_ban_duration,
                )
                self._bans[ip] = now + ban_duration
                self._failed_logins[ip] = []
                self._log_threat(ip, "brute_force", f"Banned for {ban_duration}s after {len(window)} failed logins (user: {username})")
                logger.warning("IP %s banned for %ds — brute force on user '%s'", ip, ban_duration, username)

    def record_successful_login(self, ip: str):
        with self._lock:
            self._failed_logins.pop(ip, None)

    def check_request(self, request: Request) -> Optional[str]:
        """Inspect request for attack patterns. Returns threat type or None."""
        ip = self.get_client_ip(request)

        if self.is_banned(ip):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Your IP has been temporarily banned due to suspicious activity.",
            )

        url = str(request.url)
        for pattern in PATH_TRAVERSAL_PATTERNS:
            if pattern.search(url):
                self._log_threat(ip, "path_traversal", f"URL: {url[:200]}")
                return "path_traversal"

        return None

    def check_payload(self, ip: str, content: str) -> Optional[str]:
        """Check request body for injection attacks."""
        for pattern in SQLI_PATTERNS:
            if pattern.search(content):
                self._log_threat(ip, "sql_injection", f"Pattern matched in payload")
                return "sql_injection"

        for pattern in XSS_PATTERNS:
            if pattern.search(content):
                self._log_threat(ip, "xss_attempt", f"Pattern matched in payload")
                return "xss_attempt"

        return None

    def _log_threat(self, ip: str, threat_type: str, detail: str):
        entry = {
            "timestamp": time.time(),
            "ip": ip,
            "type": threat_type,
            "detail": detail,
        }
        self._threat_log.append(entry)
        if len(self._threat_log) > 10000:
            self._threat_log = self._threat_log[-5000:]

    def get_threat_log(self, limit: int = 100) -> list[dict]:
        return list(reversed(self._threat_log[-limit:]))

    def get_banned_ips(self) -> list[dict]:
        with self._lock:
            now = time.time()
            active = []
            for ip, expires in self._bans.items():
                if expires > now:
                    active.append({"ip": ip, "expires_in_sec": int(expires - now)})
            return active

    def unban_ip(self, ip: str) -> bool:
        with self._lock:
            if ip in self._bans:
                del self._bans[ip]
                self._ban_counts.pop(ip, None)
                return True
            return False

    def cleanup(self):
        """Remove expired bans and stale records."""
        now = time.time()
        with self._lock:
            expired = [ip for ip, t in self._bans.items() if t <= now]
            for ip in expired:
                del self._bans[ip]
            stale = [ip for ip, attempts in self._failed_logins.items() if not attempts or now - attempts[-1] > 600]
            for ip in stale:
                del self._failed_logins[ip]


ids = IntrusionDetector()

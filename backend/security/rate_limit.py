"""In-memory rate limiter for API endpoints.

Tracks requests per IP with a sliding window. No external dependencies needed.
"""
import time
import threading
from collections import defaultdict
from typing import Optional

from fastapi import HTTPException, Request, status


class RateLimiter:
    """Token bucket rate limiter per client IP."""

    def __init__(self, requests_per_minute: int = 60, burst: int = 10):
        self.rate = requests_per_minute / 60.0  # tokens per second
        self.burst = burst
        self._buckets = defaultdict(lambda: {"tokens": burst, "last": time.time()})
        self._lock = threading.Lock()

    def _get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def check(self, request: Request) -> bool:
        """Returns True if request is allowed, raises 429 if rate limited."""
        client_ip = self._get_client_ip(request)

        with self._lock:
            bucket = self._buckets[client_ip]
            now = time.time()
            elapsed = now - bucket["last"]
            bucket["last"] = now

            # Refill tokens
            bucket["tokens"] = min(self.burst, bucket["tokens"] + elapsed * self.rate)

            if bucket["tokens"] >= 1:
                bucket["tokens"] -= 1
                return True

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please slow down.",
            headers={"Retry-After": str(int(1 / self.rate))},
        )

    def cleanup(self):
        """Remove stale entries older than 5 minutes."""
        cutoff = time.time() - 300
        with self._lock:
            stale = [ip for ip, b in self._buckets.items() if b["last"] < cutoff]
            for ip in stale:
                del self._buckets[ip]


# Pre-configured limiters for different sensitivity levels
general_limiter = RateLimiter(requests_per_minute=120, burst=20)
auth_limiter = RateLimiter(requests_per_minute=10, burst=5)  # strict for login
sensitive_limiter = RateLimiter(requests_per_minute=30, burst=10)  # cameras, personnel

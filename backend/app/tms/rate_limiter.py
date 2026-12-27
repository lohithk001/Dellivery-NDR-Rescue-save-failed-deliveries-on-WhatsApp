"""Per-API-key async sliding-window rate limiter (strictly <= 30 req/min)."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections import deque


def key_fingerprint(api_key: str) -> str:
    """Return a short non-reversible SHA-256 fingerprint for keying/logging."""
    if not api_key:
        return "anon"
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


class SlidingWindowRateLimiter:
    """Async FIFO sliding-window limiter scoped per tenant API key."""

    def __init__(self, max_requests: int = 30, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = window_seconds
        self._lock = asyncio.Lock()
        self._buckets: dict[str, deque[float]] = {}

    async def acquire(self, api_key: str) -> float:
        """Wait until a request slot is available; returns total seconds waited."""
        bucket_id = key_fingerprint(api_key)
        waited = 0.0
        while True:
            async with self._lock:
                now = time.monotonic()
                q = self._buckets.setdefault(bucket_id, deque())
                cutoff = now - self.window_seconds
                while q and q[0] <= cutoff:
                    q.popleft()
                if len(q) < self.max_requests:
                    q.append(now)
                    return waited
                sleep_for = max(0.01, self.window_seconds - (now - q[0]) + 0.02)
            await asyncio.sleep(sleep_for)
            waited += sleep_for

    def current_usage(self, api_key: str) -> int:
        bucket_id = key_fingerprint(api_key)
        q = self._buckets.get(bucket_id)
        if not q:
            return 0
        cutoff = time.monotonic() - self.window_seconds
        return sum(1 for ts in q if ts > cutoff)


# Shared process-wide limiter so concurrent conversations using the same key respect 30 rpm
_shared_limiter: SlidingWindowRateLimiter | None = None


def get_shared_rate_limiter(max_requests: int = 30) -> SlidingWindowRateLimiter:
    global _shared_limiter
    if _shared_limiter is None or _shared_limiter.max_requests != max_requests:
        _shared_limiter = SlidingWindowRateLimiter(max_requests=max_requests, window_seconds=60.0)
    return _shared_limiter

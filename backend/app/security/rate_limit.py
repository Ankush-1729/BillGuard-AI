from collections import deque
from threading import Lock
import time
from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for hardware & auth endpoints."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: str, max_requests: int = 120, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets.setdefault(key, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Hardware rate limit exceeded. Please retry with exponential backoff.",
                )
            q.append(now)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


hardware_rate_limiter = SlidingWindowRateLimiter()

import re
import time
from collections import defaultdict, deque
from threading import Lock

from app.core.exceptions import AppError


_GEMINI_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z\-_]{20,}")


def mask_api_key(last_four: str | None) -> str | None:
    if not last_four:
        return None
    return f"••••••••{last_four}"


def sanitize_log_text(text: str) -> str:
    """Redact potential Gemini API keys or Bearer tokens from log strings."""
    sanitized = _GEMINI_KEY_PATTERN.sub("AIza••••••••", text)
    sanitized = re.sub(r"Bearer\s+[A-Za-z0-9\-_\.]+", "Bearer ••••••••", sanitized)
    return sanitized


class InMemoryRateLimiter:
    """Thread-safe per-user sliding-window rate limiter.

    Note: In-memory per-process limiter suitable for single-instance deployments.
    Multi-worker deployments should back rate limiting with Redis or an API gateway.
    """

    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, user_id: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[user_id]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise AppError(
                    status_code=429,
                    error_code="RATE_LIMITED",
                    message="Too many requests. Please wait a moment before sending another message.",
                    retryable=True,
                    action="retry",
                )
            bucket.append(now)


rate_limiter = InMemoryRateLimiter()

from collections import defaultdict, deque
from math import ceil
from threading import Lock
from time import monotonic


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Rate limit exceeded")


class SlidingWindowRateLimiter:
    def __init__(self, limit: int = 10, window_seconds: int = 60) -> None:
        if limit <= 0 or window_seconds <= 0:
            raise ValueError("Rate limit and window duration must be positive")
        self._limit = limit
        self._window_seconds = window_seconds
        self._requests: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._last_cleanup = monotonic()

    def check(self, user_id: str, client_ip: str) -> None:
        now = monotonic()
        keys = (("user", user_id), ("ip", client_ip))
        with self._lock:
            if now - self._last_cleanup >= self._window_seconds:
                for key, timestamps in tuple(self._requests.items()):
                    while timestamps and timestamps[0] <= now - self._window_seconds:
                        timestamps.popleft()
                    if not timestamps:
                        del self._requests[key]
                self._last_cleanup = now

            for key in keys:
                timestamps = self._requests[key]
                while timestamps and timestamps[0] <= now - self._window_seconds:
                    timestamps.popleft()

            retry_after = [
                max(1, ceil(timestamps[0] + self._window_seconds - now))
                for key in keys
                if len(timestamps := self._requests[key]) >= self._limit
            ]
            if retry_after:
                raise RateLimitExceeded(min(retry_after))

            for key in keys:
                self._requests[key].append(now)

    def reset(self) -> None:
        with self._lock:
            self._requests.clear()

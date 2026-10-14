"""Client-side rate limiting for Upstox REST calls.

Upstox limits standard APIs (historical candles included) to 50/s, 500/min and 2000/30 min per user.
We stay under all three windows at once; the per-second window is lowered to
`history.max_requests_per_second` from app.yaml.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence

from omf.config.schema import HistoryConfig

UPSTOX_STANDARD_WINDOWS: tuple[tuple[int, float], ...] = ((50, 1.0), (500, 60.0), (2000, 1800.0))

Monotonic = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


class RateLimiter:
    """Sliding-window limiter over several windows. Safe to share between coroutines."""

    def __init__(
        self,
        windows: Sequence[tuple[int, float]],
        *,
        monotonic: Monotonic = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if not windows:
            raise ValueError("at least one (limit, period) window is required")
        for limit, period in windows:
            if limit < 1 or period <= 0:
                raise ValueError(f"invalid rate window ({limit}, {period})")
        self._windows = tuple((int(limit), float(period)) for limit, period in windows)
        self._calls: tuple[deque[float], ...] = tuple(deque() for _ in self._windows)
        self._monotonic = monotonic
        self._sleep = sleep
        self._lock = asyncio.Lock()

    @property
    def windows(self) -> tuple[tuple[int, float], ...]:
        return self._windows

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = self._monotonic()
                wait = 0.0
                for (limit, period), calls in zip(self._windows, self._calls, strict=True):
                    while calls and calls[0] <= now - period:
                        calls.popleft()
                    if len(calls) >= limit:
                        wait = max(wait, calls[0] + period - now)
                if wait <= 0:
                    for calls in self._calls:
                        calls.append(now)
                    return
                await self._sleep(wait)


def limiter_for(
    history: HistoryConfig,
    *,
    monotonic: Monotonic = time.monotonic,
    sleep: Sleep = asyncio.sleep,
) -> RateLimiter:
    per_second = max(1, min(UPSTOX_STANDARD_WINDOWS[0][0], int(history.max_requests_per_second)))
    windows = ((per_second, 1.0), *UPSTOX_STANDARD_WINDOWS[1:])
    return RateLimiter(windows, monotonic=monotonic, sleep=sleep)

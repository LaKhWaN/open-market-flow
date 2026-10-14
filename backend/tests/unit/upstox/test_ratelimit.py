import asyncio

import pytest

from omf.adapters.upstox.ratelimit import UPSTOX_STANDARD_WINDOWS, RateLimiter, limiter_for
from omf.config.schema import HistoryConfig


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _limiter(windows: list[tuple[int, float]], ft: FakeTime) -> RateLimiter:
    return RateLimiter(windows, monotonic=ft.monotonic, sleep=ft.sleep)


async def test_burst_up_to_limit_then_waits_for_window() -> None:
    ft = FakeTime()
    limiter = _limiter([(2, 1.0)], ft)
    await limiter.acquire()
    await limiter.acquire()
    assert ft.sleeps == []
    await limiter.acquire()
    assert ft.sleeps == [1.0]
    assert ft.now == 1.0


async def test_longest_window_dominates() -> None:
    ft = FakeTime()
    limiter = _limiter([(10, 1.0), (12, 60.0)], ft)
    for _ in range(12):
        await limiter.acquire()
    assert ft.now == 1.0  # 10 at t=0, 2 more at t=1
    await limiter.acquire()
    assert ft.now == 60.0  # the 60 s window is full until the first call expires


async def test_concurrent_callers_never_exceed_limit() -> None:
    ft = FakeTime()
    limiter = _limiter([(2, 1.0)], ft)
    stamps: list[float] = []

    async def one() -> None:
        await limiter.acquire()
        stamps.append(ft.now)

    await asyncio.gather(*(one() for _ in range(5)))
    assert stamps == [0.0, 0.0, 1.0, 1.0, 2.0]


def test_limiter_for_uses_configured_per_second_and_upstox_long_windows() -> None:
    limiter = limiter_for(HistoryConfig(max_requests_per_second=20))
    assert limiter.windows[0] == (20, 1.0)
    assert limiter.windows[1:] == UPSTOX_STANDARD_WINDOWS[1:]
    assert UPSTOX_STANDARD_WINDOWS == ((50, 1.0), (500, 60.0), (2000, 1800.0))


@pytest.mark.parametrize("windows", [[], [(0, 1.0)], [(5, 0.0)]])
def test_invalid_windows_rejected(windows: list[tuple[int, float]]) -> None:
    with pytest.raises(ValueError):
        RateLimiter(windows)

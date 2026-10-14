from datetime import timedelta

import pytest

from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.runtime.freshness import compute_freshness
from tests.fixtures.synthetic import SESSION_DATE, ts

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"), REGULAR)


def fresh(
    now: str,
    last: str | None,
    *,
    session: SessionWindow | None = SESSION,
    holiday: bool = False,
    replay: bool = False,
    extra_seconds: float = 0.0,
) -> str:
    now_dt = ts(now) + timedelta(seconds=extra_seconds)
    return compute_freshness(
        now=now_dt,
        replay=replay,
        session=session,
        is_holiday=holiday,
        last_tick_at=ts(last) if last else None,
        stale_after_seconds=15,
    )


def test_replay_wins_over_everything() -> None:
    assert fresh("03:00", None, session=None, holiday=True, replay=True) == "REPLAY"


def test_holiday_and_weekend() -> None:
    assert fresh("10:00", None, session=None, holiday=True) == "HOLIDAY"
    assert fresh("10:00", None, session=None, holiday=False) == "MARKET_CLOSED"


@pytest.mark.parametrize("now", ["08:00", "09:00", "09:14"])
def test_before_open_is_closed(now: str) -> None:
    assert fresh(now, None) == "MARKET_CLOSED"


def test_at_and_after_close_is_closed() -> None:
    assert fresh("15:30", "15:29") == "MARKET_CLOSED"
    assert fresh("18:00", "15:29") == "MARKET_CLOSED"


def test_open_with_no_tick_is_stale() -> None:
    assert fresh("09:15", None) == "STALE"


def test_stale_boundary_is_strictly_greater() -> None:
    assert fresh("10:00", "10:00", extra_seconds=15) == "LIVE"  # exactly 15 s → still live
    assert fresh("10:00", "10:00", extra_seconds=15.001) == "STALE"

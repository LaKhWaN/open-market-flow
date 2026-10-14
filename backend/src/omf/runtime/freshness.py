"""Freshness badge rule (spec §5.13). Pure: the API calls it with the runner's clock."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from omf.market_calendar.calendar import SessionWindow

Freshness = Literal["LIVE", "STALE", "REPLAY", "MARKET_CLOSED", "HOLIDAY"]


def compute_freshness(
    *,
    now: datetime,
    replay: bool,
    session: SessionWindow | None,
    is_holiday: bool,
    last_tick_at: datetime | None,
    stale_after_seconds: float,
) -> Freshness:
    if replay:
        return "REPLAY"
    if session is None:
        return "HOLIDAY" if is_holiday else "MARKET_CLOSED"
    if now < session.open or now >= session.close:
        return "MARKET_CLOSED"
    if last_tick_at is None:
        return "STALE"
    age = (now - last_tick_at).total_seconds()
    return "LIVE" if age <= stale_after_seconds else "STALE"

"""Pre-market per-stock context (contracts §5 DayContext), fixed for the whole session."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from omf.config.schema import AdrConfig
from omf.history.adr import adjust_for_corporate_actions, compute_adr
from omf.models import Candle, DayContext
from omf.reference.corporate_actions import CorporateAction

PREV_MISSING_WARNING = "prev_session_missing"
PREV_FUTURE_MISSING_WARNING = "prev_future_session_missing"


def _previous(
    daily: Sequence[Candle],
    actions: Sequence[CorporateAction],
    session_date: date,
    expected_prev_date: date | None,
) -> Candle | None:
    before = [
        c for c in adjust_for_corporate_actions(daily, actions, session_date) if c.ts.date() < session_date
    ]
    if not before:
        return None
    last = before[-1]
    if expected_prev_date is not None and last.ts.date() != expected_prev_date:
        return None
    return last


AVG_VOLUME_SESSIONS = 20


def average_daily_volume(
    daily: Sequence[Candle], session_date: date, sessions: int = AVG_VOLUME_SESSIONS
) -> float | None:
    """Mean volume of the last `sessions` daily candles before `session_date` (zero-volume days skipped)."""
    before = [
        c.volume for c in sorted(daily, key=lambda c: c.ts) if c.ts.date() < session_date and c.volume > 0
    ]
    window = before[-sessions:]
    return sum(window) / len(window) if window else None


def build_day_context(
    symbol: str,
    session_date: date,
    *,
    equity_daily: Sequence[Candle],
    future_daily: Sequence[Candle],
    adr_config: AdrConfig,
    actions: Sequence[CorporateAction] = (),
    expected_prev_date: date | None,
) -> DayContext:
    adr = compute_adr(equity_daily, session_date, adr_config, actions)
    warnings = list(adr.warnings)
    prev = _previous(equity_daily, actions, session_date, expected_prev_date)
    if prev is None and expected_prev_date is not None:
        warnings.append(f"{PREV_MISSING_WARNING}:{expected_prev_date.isoformat()}")
    prev_fut = _previous(future_daily, actions, session_date, expected_prev_date)
    if prev_fut is None and expected_prev_date is not None:
        warnings.append(f"{PREV_FUTURE_MISSING_WARNING}:{expected_prev_date.isoformat()}")
    return DayContext(
        symbol=symbol,
        session_date=session_date,
        adr=adr.adr,
        adr_sessions_used=adr.sessions_used,
        prev_close=prev.close if prev else None,
        prev_high=prev.high if prev else None,
        prev_low=prev.low if prev else None,
        prev_fut_close=prev_fut.close if prev_fut else None,
        prev_fut_oi=prev_fut.oi if prev_fut else None,
        warnings=tuple(warnings),
        avg_daily_volume=average_daily_volume(equity_daily, session_date),
    )

"""Average daily range (spec §5.2): computed once before the open from corporate-action-adjusted
daily candles of completed sessions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from omf.config.schema import AdrConfig
from omf.models import Candle
from omf.reference.corporate_actions import CorporateAction

GAP_WARNING = "corporate_action_gap_truncated"
INSUFFICIENT_WARNING = "insufficient_history"
ZERO_RANGE_WARNING = "zero_range"


@dataclass(frozen=True, slots=True)
class AdrResult:
    adr: float | None
    sessions_used: int
    warnings: tuple[str, ...]


def adjust_for_corporate_actions(
    daily: Sequence[Candle], actions: Sequence[CorporateAction], session_date: date
) -> list[Candle]:
    applicable = [a for a in actions if a.ex_date <= session_date and a.ratio > 0 and a.ratio != 1.0]
    out: list[Candle] = []
    for candle in sorted(daily, key=lambda c: c.ts):
        day = candle.ts.date()
        factor = 1.0
        for action in applicable:
            if day < action.ex_date:
                factor *= action.ratio
        if factor == 1.0:
            out.append(candle)
            continue
        out.append(
            replace(
                candle,
                open=candle.open / factor,
                high=candle.high / factor,
                low=candle.low / factor,
                close=candle.close / factor,
                volume=round(candle.volume * factor),
                oi=None if candle.oi is None else candle.oi * factor,
            )
        )
    return out


def compute_adr(
    daily: Sequence[Candle],
    session_date: date,
    config: AdrConfig,
    actions: Sequence[CorporateAction] = (),
) -> AdrResult:
    window_start = session_date - timedelta(days=config.window_calendar_days)
    adjusted = adjust_for_corporate_actions(daily, actions, session_date)
    window = [c for c in adjusted if window_start <= c.ts.date() < session_date]
    warnings: list[str] = []
    ex_dates = {a.ex_date for a in actions}
    cut, gap_day = 0, None
    for i in range(1, len(window)):
        prev_close = window[i - 1].close
        if prev_close <= 0:
            continue
        day = window[i].ts.date()
        if abs(window[i].open / prev_close - 1.0) > config.gap_threshold and day not in ex_dates:
            cut, gap_day = i, day
    if gap_day is not None:
        window = window[cut:]
        warnings.append(f"{GAP_WARNING}:{gap_day.isoformat()}")
    sessions = len(window)
    if sessions < config.min_sessions:
        warnings.append(f"{INSUFFICIENT_WARNING}:{sessions}")
        return AdrResult(None, sessions, tuple(warnings))
    if config.method == "high_low":
        ranges = [c.high - c.low for c in window]
    else:
        ranges = [abs(c.close - c.open) for c in window]
    adr = sum(ranges) / sessions
    if adr <= 0:
        warnings.append(ZERO_RANGE_WARNING)
        return AdrResult(None, sessions, tuple(warnings))
    return AdrResult(adr, sessions, tuple(warnings))

"""Synthetic recording helpers for zone-statistics tests. All data is invented."""

from collections.abc import Sequence
from datetime import date

from omf.models import Candle
from tests.fixtures.synthetic import OHLC, SESSION_DATE, make_1m_series


def expand_5m_to_1m(
    key: str, bars5: Sequence[OHLC], *, start: str = "09:15", d: date = SESSION_DATE
) -> list[Candle]:
    """Five 1-min candles per 5-min bar: the first carries the bar's full range, the other four sit flat at its
    close. aggregate_5m() therefore rebuilds exactly the given 5-min bars."""
    bars1: list[OHLC] = []
    for open_, high, low, close in bars5:
        bars1.append((open_, high, low, close))
        bars1.extend([(close, close, close, close)] * 4)
    return make_1m_series(bars1, start=start, key=key, d=d)

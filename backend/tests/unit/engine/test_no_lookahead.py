"""Spec §8 Phase 2 'No-lookahead test': output at t never depends on data after t."""

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

import pytest

from omf.config.schema import ScoringConfig
from omf.engine.snapshot import EngineInput, build_snapshot, build_stock_detail
from omf.engine.types import MarketSnapshot
from omf.models import Candle
from tests.fixtures.engine import SyntheticDay, ist, synthetic_day

ONE_MIN = timedelta(minutes=1)


@pytest.fixture(scope="module")
def day() -> SyntheticDay:
    return synthetic_day(n_stocks=12, seed=3)


def _cut(candles: Mapping[str, Sequence[Candle]], t: datetime) -> dict[str, list[Candle]]:
    return {k: [c for c in v if c.ts + ONE_MIN <= t] for k, v in candles.items()}


def _input(day: SyntheticDay, t: datetime, truncate: bool, previous: MarketSnapshot | None) -> EngineInput:
    return EngineInput(
        t=t,
        universe=day.universe,
        day_context=day.day_context,
        candles_1m=_cut(day.candles_1m, t) if truncate else day.candles_1m,
        futures_1m=_cut(day.futures_1m, t) if truncate else day.futures_1m,
        previous=previous,
        config=ScoringConfig(),
        mode="replay",
    )


def _minutes(day: SyntheticDay) -> list[datetime]:
    open_ = ist("09:15", day.session_date)
    return [open_ + timedelta(minutes=m) for m in range(1, 376)]  # 09:16 … 15:30


def test_snapshot_equals_truncated_snapshot_every_minute(day: SyntheticDay) -> None:
    prev_full: MarketSnapshot | None = None
    prev_cut: MarketSnapshot | None = None
    for t in _minutes(day):
        full = build_snapshot(_input(day, t, truncate=False, previous=prev_full))
        cut = build_snapshot(_input(day, t, truncate=True, previous=prev_cut))
        assert full.model_dump_json() == cut.model_dump_json(), f"lookahead at {t:%H:%M}"
        prev_full, prev_cut = full, cut


def test_stock_detail_equals_truncated_detail(day: SyntheticDay) -> None:
    symbols = [m.symbol for m in day.universe[:3]]
    for t in _minutes(day)[::15]:
        for symbol in symbols:
            full = build_stock_detail(_input(day, t, truncate=False, previous=None), symbol)
            cut = build_stock_detail(_input(day, t, truncate=True, previous=None), symbol)
            assert full.model_dump_json() == cut.model_dump_json(), f"lookahead in {symbol} at {t:%H:%M}"


def test_snapshot_is_deterministic(day: SyntheticDay) -> None:
    t = ist("12:00", day.session_date)
    a = build_snapshot(_input(day, t, truncate=False, previous=None)).model_dump_json()
    b = build_snapshot(_input(day, t, truncate=False, previous=None)).model_dump_json()
    assert a == b

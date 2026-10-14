import pytest

from omf.stats.types import ZoneOutcome
from omf.stats.zone_stats import aggregate_outcomes, wilson_interval
from tests.fixtures.synthetic import SESSION_DATE, ts


def zo(
    symbol,
    direction,
    outcome,
    *,
    sector="Banks",
    bucket="09:15-10:15",
    displacement="fvg",
    on_board=None,
    minutes=None,
):  # type: ignore[no-untyped-def]
    return ZoneOutcome(
        session_date=SESSION_DATE,
        symbol=symbol,
        sector=sector,
        direction=direction,
        displacement=displacement,
        formed_at=ts("10:05"),
        time_bucket=bucket,
        outcome=outcome,
        minutes_to_invalidation=minutes,
        on_board=on_board,
    )


OUTCOMES = [
    zo("AAA", "bullish", "held", on_board=True),
    zo("BBB", "bullish", "invalidated", bucket="10:15-12:00", displacement="range", minutes=15),
    zo("CCC", "bearish", "untested", sector="IT", bucket="12:00-14:00", on_board=False),
    zo("DDD", "bearish", "held", sector="IT", bucket="14:00-15:30", on_board=True),
]


def _rows():  # type: ignore[no-untyped-def]
    return {(r.dimension, r.key): r for r in aggregate_outcomes(OUTCOMES, min_sample=2)}


def test_row_order() -> None:
    assert [(r.dimension, r.key) for r in aggregate_outcomes(OUTCOMES, min_sample=2)] == [
        ("all", "all"),
        ("direction", "bullish"),
        ("direction", "bearish"),
        ("sector", "Banks"),
        ("sector", "IT"),
        ("time_bucket", "09:15-10:15"),
        ("time_bucket", "10:15-12:00"),
        ("time_bucket", "12:00-14:00"),
        ("time_bucket", "14:00-15:30"),
        ("displacement", "fvg"),
        ("displacement", "range"),
        ("on_board", "on_board"),
        ("on_board", "off_board"),
        ("on_board", "unknown"),
    ]


def test_all_row_counts_rate_and_interval() -> None:
    row = _rows()[("all", "all")]
    assert (row.zones, row.held, row.invalidated, row.untested, row.resolved) == (4, 2, 1, 1, 3)
    assert row.sufficient and row.hold_rate == 0.667
    low, high = wilson_interval(2, 3)
    assert (row.ci_low, row.ci_high) == (round(low, 3), round(high, 3))
    assert row.median_minutes_to_invalidation == 15.0


def test_group_with_enough_resolved_zones() -> None:
    row = _rows()[("direction", "bullish")]
    assert (row.held, row.invalidated, row.hold_rate, row.median_minutes_to_invalidation) == (1, 1, 0.5, 15.0)


def test_insufficient_group_has_no_rate() -> None:
    row = _rows()[("direction", "bearish")]
    assert (row.zones, row.resolved, row.sufficient) == (2, 1, False)
    assert (row.hold_rate, row.ci_low, row.ci_high, row.median_minutes_to_invalidation) == (
        None,
        None,
        None,
        None,
    )


def test_empty_input() -> None:
    assert aggregate_outcomes([], min_sample=30) == []


def test_min_sample_must_be_positive() -> None:
    with pytest.raises(ValueError):
        aggregate_outcomes(OUTCOMES, min_sample=0)

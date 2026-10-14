from datetime import datetime

import pytest

from omf.config.schema import ScoringConfig
from omf.stats.types import BoardSides, RecordedDay, RecordedMember
from omf.stats.zone_stats import time_bucket, wilson_interval, zone_outcomes
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.engine import ob_series as S
from tests.unit.stats.helpers import expand_5m_to_1m

AAA = RecordedMember(symbol="AAA", sector="Banks", equity_key="NSE_EQ|AAA")
UNTESTED = [*S.BASE, (106.5, 107.5, 105.8, 107.0)]
HELD = [*S.BASE, (106.5, 107.5, 105.8, 107.0), (107.0, 107.2, 99.8, 100.5)]


def _day(
    bars: list[tuple[float, float, float, float]], boards: dict[datetime, BoardSides] | None = None
) -> RecordedDay:
    return RecordedDay(
        session_date=SESSION_DATE,
        members=(AAA,),
        candles_1m={AAA.equity_key: expand_5m_to_1m(AAA.equity_key, bars)},
        boards=boards or {},
    )


def _bullish(day: RecordedDay):  # type: ignore[no-untyped-def]
    return [z for z in zone_outcomes(day, ScoringConfig()) if z.direction == "bullish"]


def test_untested_zone() -> None:
    [z] = _bullish(_day(UNTESTED))
    assert (z.symbol, z.sector, z.outcome, z.formed_at) == ("AAA", "Banks", "untested", ts("10:05"))
    assert (z.time_bucket, z.displacement, z.minutes_to_invalidation, z.on_board) == (
        "09:15-10:15",
        "fvg",
        None,
        None,
    )
    assert z.session_date == SESSION_DATE


def test_held_zone() -> None:
    [z] = _bullish(_day(HELD))
    assert (z.outcome, z.minutes_to_invalidation) == ("held", None)


def test_invalidated_zone_reports_minutes() -> None:
    [z] = _bullish(_day(S.TEST_THEN_INVALID))
    assert (z.outcome, z.minutes_to_invalidation) == ("invalidated", 15)  # formed 10:05, invalidated 10:20


def test_same_candle_test_and_invalidation() -> None:
    [z] = _bullish(_day(S.SAME_CANDLE))
    assert (z.outcome, z.minutes_to_invalidation) == ("invalidated", 10)


def test_bearish_zone_from_the_same_day() -> None:
    bear = [z for z in zone_outcomes(_day(S.TEST_THEN_INVALID), ScoringConfig()) if z.direction == "bearish"]
    assert [(z.outcome, z.formed_at, z.displacement) for z in bear] == [("untested", ts("10:20"), "fvg")]


def test_on_board_flag() -> None:
    on = {ts("10:05"): BoardSides(bullish=frozenset({"AAA"}), bearish=frozenset())}
    off = {ts("10:05"): BoardSides(bullish=frozenset(), bearish=frozenset({"AAA"}))}
    assert _bullish(_day(UNTESTED, on))[0].on_board is True
    assert _bullish(_day(UNTESTED, off))[0].on_board is False
    assert _bullish(_day(UNTESTED, {ts("10:00"): on[ts("10:05")]}))[0].on_board is None


def test_member_without_candles_is_skipped() -> None:
    day = RecordedDay(
        session_date=SESSION_DATE,
        members=(AAA, RecordedMember("BBB", "IT", "NSE_EQ|BBB")),
        candles_1m={AAA.equity_key: expand_5m_to_1m(AAA.equity_key, UNTESTED)},
        boards={},
    )
    assert {z.symbol for z in zone_outcomes(day, ScoringConfig())} == {"AAA"}


def test_partial_last_bucket_is_ignored() -> None:
    candles = expand_5m_to_1m(AAA.equity_key, UNTESTED)[:-2]  # recording stopped mid-way through 10:05
    day = RecordedDay(
        session_date=SESSION_DATE, members=(AAA,), candles_1m={AAA.equity_key: candles}, boards={}
    )
    assert [z.outcome for z in zone_outcomes(day, ScoringConfig()) if z.direction == "bullish"] == [
        "untested"
    ]


@pytest.mark.parametrize(
    ("hhmm", "bucket"),
    [
        ("09:20", "09:15-10:15"),
        ("10:14", "09:15-10:15"),
        ("10:15", "10:15-12:00"),
        ("11:59", "10:15-12:00"),
        ("12:00", "12:00-14:00"),
        ("13:59", "12:00-14:00"),
        ("14:00", "14:00-15:30"),
        ("15:30", "14:00-15:30"),
    ],
)
def test_time_bucket(hhmm: str, bucket: str) -> None:
    assert time_bucket(ts(hhmm)) == bucket


def test_wilson_interval_known_values() -> None:
    assert wilson_interval(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    assert wilson_interval(0, 10) == pytest.approx((0.0, 0.2775), abs=1e-4)
    assert wilson_interval(10, 10) == pytest.approx((0.7225, 1.0), abs=1e-4)


def test_wilson_interval_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        wilson_interval(0, 0)
    with pytest.raises(ValueError):
        wilson_interval(3, 2)

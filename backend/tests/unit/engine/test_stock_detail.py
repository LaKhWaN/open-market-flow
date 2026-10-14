import pytest

from omf.engine.snapshot import EngineInput, build_snapshot, build_stock_detail
from tests.unit.engine.helpers import ctx, member
from tests.unit.engine.test_snapshot import scenario


def test_detail_agrees_with_board() -> None:
    inp = scenario()
    snap = build_snapshot(inp)
    d = build_stock_detail(inp, "UP")
    assert (d.board, d.board_rank) == ("bullish", 1)
    assert d.quality is not None and d.quality.total == snap.bullish[0].quality == 60.0
    assert [c.name for c in d.quality.components][0] == "strength"
    assert len(d.candles_1m) == 30 and len(d.candles_5m) == 6
    assert d.strength is not None and d.strength.strength == snap.bullish[0].strength
    assert d.pct_change == snap.bullish[0].pct_change
    assert d.adr == 2.0
    assert d.why[0].startswith("Up 3.0% from open, 1.5× its average daily range")
    assert d.why[1] == "No active bullish order block."
    assert d.active_zone_id is None
    assert d.levels.next_source == "none"
    assert d.vwap.vwap is not None and len(d.vwap_series) == 30
    assert d.as_of == inp.t


def test_detail_for_off_board_stock() -> None:
    d = build_stock_detail(scenario(), "NOADR")
    assert (d.board, d.board_rank, d.quality, d.adr) == (None, None, None, None)
    assert d.strength is not None and d.strength.direction == "bullish"
    assert "average daily range unavailable" in d.why[0]


def test_detail_for_stock_without_candles() -> None:
    inp = scenario()
    inp = EngineInput(
        t=inp.t,
        universe=[*inp.universe, member("GHOST")],
        day_context={**inp.day_context, "GHOST": ctx("GHOST")},
        candles_1m=inp.candles_1m,
        futures_1m={},
        previous=None,
        config=inp.config,
        mode="replay",
    )
    d = build_stock_detail(inp, "GHOST")
    assert d.candles_1m == [] and d.strength is None and d.quality is None
    assert d.why == ["No finished 1-minute candles yet for this stock."]
    assert d.vwap.relation == "unknown"


def test_unknown_symbol() -> None:
    with pytest.raises(KeyError):
        build_stock_detail(scenario(), "NOPE")

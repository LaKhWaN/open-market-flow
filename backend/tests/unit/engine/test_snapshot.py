from collections.abc import Mapping, Sequence
from datetime import datetime

from omf.config.schema import ScoringConfig
from omf.engine.snapshot import EngineInput, build_snapshot, finished_1m
from omf.engine.types import MarketSnapshot
from omf.models import Candle, DayContext, UniverseMember
from tests.fixtures.engine import ist, make_1m
from tests.unit.engine.helpers import ctx, eq_key, member, trend_bars

FLAT_BAR = (100.0, 100.5, 99.5, 100.0)


def engine_input(
    t: datetime,
    members: Sequence[UniverseMember],
    ctxs: Sequence[DayContext],
    candles: Mapping[str, Sequence[Candle]],
    previous: MarketSnapshot | None = None,
) -> EngineInput:
    return EngineInput(
        t=t,
        universe=list(members),
        day_context={c.symbol: c for c in ctxs},
        candles_1m=candles,
        futures_1m={},
        previous=previous,
        config=ScoringConfig(),
        mode="replay",
    )


def scenario(minutes: int = 30, t: str = "09:45") -> EngineInput:
    members = [
        member("UP", "IT"),
        member("DN", "BANK"),
        member("FLAT", "IT"),
        member("BAN", "IT", banned=True),
        member("NOADR", "IT"),
    ]
    ctxs = [ctx("UP"), ctx("DN"), ctx("FLAT"), ctx("BAN"), ctx("NOADR", adr=None)]
    up = trend_bars(100.0, 0.1, minutes)
    bars = {
        "UP": up,
        "DN": trend_bars(100.0, -0.1, minutes),
        "FLAT": [FLAT_BAR] * minutes,
        "BAN": up,
        "NOADR": up,
    }
    candles = {eq_key(s): make_1m(eq_key(s), "09:15", b) for s, b in bars.items()}
    return engine_input(ist(t), members, ctxs, candles)


def test_boards() -> None:
    snap = build_snapshot(scenario())
    assert [r.symbol for r in snap.bullish] == ["UP"]
    assert [r.symbol for r in snap.bearish] == ["DN"]
    up = snap.bullish[0]
    assert (up.rank, up.rank_change, up.new_in_top) == (1, None, True)
    assert (up.ltp, up.pct_change, up.strength) == (103.0, 3.0, 1.5)
    assert up.name == "UP Ltd" and up.sector == "IT"
    assert up.setup_label is None  # no futures candles
    assert up.spark == [100.5, 101.0, 101.5, 102.0, 102.5, 103.0]
    assert up.quality == 60.0  # strength 1.0×30 + market 1.0×15 + sector 1.0×15
    assert snap.bearish[0].quality == 45.0  # strength 30 + market 0 + sector 15


def test_market_strip() -> None:
    snap = build_snapshot(scenario())
    b = snap.breadth
    assert (b.up, b.down, b.unchanged, b.majority) == (3, 1, 1, "up")
    assert (b.bullish, b.bearish, b.choppy) == (3, 1, 1)
    assert [(s.sector, s.score, s.count, s.tag) for s in snap.sectors] == [
        ("IT", 1.0, 4, "leading"),
        ("BANK", -1.5, 1, "lagging"),
    ]
    assert snap.banned == ["BAN"]
    assert snap.excluded == {"NOADR": "no_adr"}
    assert [(p.symbol, p.direction, p.signed_strength) for p in snap.map] == [
        ("BAN", "bullish", 1.5),
        ("DN", "bearish", -1.5),
        ("FLAT", "choppy", 0.0),
        ("NOADR", "bullish", None),
        ("UP", "bullish", 1.5),
    ]
    assert snap.as_of == ist("09:45") and snap.mode == "replay"


def test_future_candles_are_ignored() -> None:
    assert build_snapshot(scenario(minutes=60, t="09:45")) == build_snapshot(scenario(minutes=30, t="09:45"))


def test_rank_change_uses_previous_snapshot() -> None:
    first = build_snapshot(scenario(minutes=30, t="09:45"))
    second = build_snapshot(_with_previous(scenario(minutes=31, t="09:46"), first))
    assert (second.bullish[0].rank_change, second.bullish[0].new_in_top) == (0, False)


def _with_previous(inp: EngineInput, previous: MarketSnapshot) -> EngineInput:
    return EngineInput(
        t=inp.t,
        universe=inp.universe,
        day_context=inp.day_context,
        candles_1m=inp.candles_1m,
        futures_1m=inp.futures_1m,
        previous=previous,
        config=inp.config,
        mode=inp.mode,
    )


def test_stock_without_candles_is_excluded_but_mapped() -> None:
    inp = scenario()
    ghost = member("GHOST", "METAL")
    inp = EngineInput(
        t=inp.t,
        universe=[*inp.universe, ghost],
        day_context={**inp.day_context, "GHOST": ctx("GHOST")},
        candles_1m=inp.candles_1m,
        futures_1m={},
        previous=None,
        config=inp.config,
        mode="replay",
    )
    snap = build_snapshot(inp)
    assert snap.excluded["GHOST"] == "no_data"
    point = next(p for p in snap.map if p.symbol == "GHOST")
    assert (point.direction, point.pct_change, point.signed_strength) == ("choppy", None, None)


def test_missing_day_context_and_prev_close() -> None:
    members = [member("NEWBIE"), member("NOPREV")]
    candles = {
        eq_key(s): make_1m(eq_key(s), "09:15", trend_bars(100.0, 0.1, 30)) for s in ("NEWBIE", "NOPREV")
    }
    snap = build_snapshot(engine_input(ist("09:45"), members, [ctx("NOPREV", prev_close=None)], candles))
    assert snap.excluded == {"NEWBIE": "no_adr", "NOPREV": "no_prev_close"}
    assert snap.bullish == []


def test_finished_1m_dedupes_and_sorts() -> None:
    cs = make_1m("K", "09:15", [(1.0, 2.0, 0.5, 1.5), (1.5, 2.5, 1.0, 2.0), (2.0, 3.0, 1.5, 2.5)])
    replacement = make_1m("K", "09:16", [(1.5, 2.6, 1.0, 2.2)])[0]
    out = finished_1m([cs[2], cs[1], cs[0], replacement], ist("09:18"))
    assert [c.ts for c in out] == [ist("09:15"), ist("09:16"), ist("09:17")]
    assert out[1].close == 2.2  # later duplicate wins
    assert [c.ts for c in finished_1m(cs, ist("09:17"))] == [ist("09:15"), ist("09:16")]

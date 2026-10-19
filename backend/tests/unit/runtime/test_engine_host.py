from datetime import timedelta

import pytest

import omf.runtime.engine_host as engine_host_module
from omf.config.schema import ScoringConfig
from omf.engine.snapshot import EngineInput, build_snapshot
from omf.engine.types import MarketSnapshot
from omf.runtime.engine_host import EngineError, EngineHost
from tests.fixtures.synthetic import make_1m_series, ts
from tests.unit.runtime.helpers import market, trend_bars

CFG = ScoringConfig()


def host_for(n: int = 30) -> EngineHost:
    m = market(n)
    host = EngineHost(m.universe, m.contexts, mode="live", session=m.session)
    host.add_candles(m.candles)
    return host


def direct(t_hhmm: str, previous: MarketSnapshot | None) -> MarketSnapshot:
    m = market(30)
    candles: dict[str, list] = {}
    for c in m.candles:
        candles.setdefault(c.instrument_key, []).append(c)
    return build_snapshot(
        EngineInput(
            t=ts(t_hhmm),
            universe=m.universe,
            day_context=m.contexts,
            candles_1m=candles,
            futures_1m={},
            previous=previous,
            config=CFG,
            mode="live",
        )
    )


def test_snapshot_matches_engine_called_directly() -> None:
    host = host_for()
    prev = direct("09:29", None)
    assert host.snapshot_at(ts("09:30"), CFG).model_dump_json() == direct("09:30", prev).model_dump_json()


def test_auto_previous_equals_runner_chain() -> None:
    host = host_for()
    chain: MarketSnapshot | None = None
    for i in range(15):  # 09:16 … 09:30, each with the real previous
        chain = host.snapshot_at(ts("09:16") + timedelta(minutes=i), CFG, previous=chain)
    assert chain is not None
    assert host.snapshot_at(ts("09:30"), CFG).model_dump_json() == chain.model_dump_json()


def test_first_minute_has_no_previous() -> None:
    snap = host_for().snapshot_at(ts("09:16"), CFG)
    assert all(row.rank_change is None for row in snap.bullish + snap.bearish)


def test_boards_have_expected_directions() -> None:
    snap = host_for().snapshot_at(ts("09:45"), CFG)
    assert [r.symbol for r in snap.bullish] == ["UPP"]
    assert [r.symbol for r in snap.bearish] == ["DWN"]


def test_unknown_keys_are_ignored() -> None:
    host = host_for()
    host.add_candles(make_1m_series(trend_bars(10, 1, 3), key="NSE_EQ|NOTINUNIVERSE"))
    assert host.candles_for("NSE_EQ|NOTINUNIVERSE") == []


def test_engine_error_isolated_to_one_stock(monkeypatch: pytest.MonkeyPatch) -> None:
    real = engine_host_module.build_snapshot

    def flaky(inp: EngineInput) -> MarketSnapshot:
        if any(m.symbol == "DWN" for m in inp.universe):
            raise ZeroDivisionError("synthetic failure")
        return real(inp)

    monkeypatch.setattr(engine_host_module, "build_snapshot", flaky)
    snap = host_for().snapshot_at(ts("09:45"), CFG)
    assert snap.excluded["DWN"] == "engine_error"
    assert [r.symbol for r in snap.bullish] == ["UPP"]
    assert snap.bearish == []


def test_unattributable_engine_error_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(inp: EngineInput) -> MarketSnapshot:
        if len(inp.universe) > 1:
            raise RuntimeError("only fails with several stocks")
        return engine_host_module.build_snapshot.__wrapped__(inp)  # type: ignore[attr-defined]

    broken.__wrapped__ = build_snapshot  # type: ignore[attr-defined]
    monkeypatch.setattr(engine_host_module, "build_snapshot", broken)
    with pytest.raises(RuntimeError, match="only fails"):
        host_for().snapshot_at(ts("09:45"), CFG)


def test_detail_is_cached_and_unknown_symbol_raises() -> None:
    host = host_for()
    a = host.detail_at(ts("09:45"), "UPP", CFG)
    b = host.detail_at(ts("09:45"), "UPP", CFG)
    assert a is b
    assert a.symbol == "UPP" and a.as_of == ts("09:45")
    with pytest.raises(KeyError):
        host.detail_at(ts("09:45"), "NOPE", CFG)


def test_detail_for_engine_error_stock_raises_engine_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_detail(inp: EngineInput, symbol: str) -> object:
        raise ValueError("synthetic")

    monkeypatch.setattr(engine_host_module, "build_stock_detail", failing_detail)
    with pytest.raises(EngineError):
        host_for().detail_at(ts("09:45"), "UPP", CFG)


async def test_async_variants_match_sync() -> None:
    host = host_for()
    sync = host.snapshot_at(ts("09:40"), CFG)
    assert (await host.asnapshot_at(ts("09:40"), CFG)).model_dump_json() == sync.model_dump_json()
    detail = await host.adetail_at(ts("09:40"), "DWN", CFG)
    assert detail.symbol == "DWN"


def test_flow_covers_universe_with_board_profiles_and_map_directions() -> None:
    host = host_for()
    snap = host.snapshot_at(ts("09:45"), CFG)
    flow = host.flow_at(snap)
    assert flow.as_of == snap.as_of and flow.mode == snap.mode
    assert flow.minutes == 30 and flow.session_open == ts("09:15")
    assert [s.symbol for s in flow.stocks] == sorted(m.symbol for m in host.members)
    board = {r.symbol for r in snap.bullish + snap.bearish}
    assert set(flow.profiles) == board
    by_map = {p.symbol: p for p in snap.map}
    for s in flow.stocks:
        assert s.direction == by_map[s.symbol].direction
        assert len(s.path) == 30
        if by_map[s.symbol].pct_change is not None:
            assert s.pct_change == by_map[s.symbol].pct_change


def test_flow_relative_volume_uses_the_nse_session_length_of_375_minutes() -> None:
    from dataclasses import replace

    m = market(30)
    sym = m.universe[0].symbol
    contexts = {**m.contexts, sym: replace(m.contexts[sym], avg_daily_volume=75_000.0)}
    host = EngineHost(m.universe, contexts, mode="live", session=m.session)
    host.add_candles(m.candles)
    flow = host.flow_at(host.snapshot_at(ts("09:45"), CFG))
    stock = next(s for s in flow.stocks if s.symbol == sym)
    assert stock.rel_volume == pytest.approx(stock.volume / (75_000.0 * 30 / 375))

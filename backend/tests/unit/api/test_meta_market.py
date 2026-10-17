from datetime import date, timedelta
from pathlib import Path

import httpx

from omf import __version__
from omf.api.app import create_app
from omf.config.loader import EnvSettings
from omf.config.schema import CalendarConfig, Holiday, ScoringConfig, YearCalendar
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.runtime.engine_host import EngineHost
from omf.runtime.live import LiveSession
from tests.fixtures.synthetic import ts
from tests.unit.api.conftest import Ctx, client_for
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in, market, write_recording


async def test_health(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True, "version": __version__}


async def test_methodology_has_full_scoring_config(client: httpx.AsyncClient) -> None:
    body = (await client.get("/api/methodology")).json()
    assert "Strength" in body["markdown"]
    assert body["config"]["board"]["highlight_top_n"] == 10
    assert body["config"] == ScoringConfig().model_dump(mode="json")


async def test_live_status_and_snapshot(client: httpx.AsyncClient) -> None:
    status = (await client.get("/api/status")).json()
    assert status["source"] == "live" and status["freshness"] == "LIVE"
    assert status["replay"] is None and status["broker"]["ok"] is True
    assert status["as_of"].startswith("2026-01-05T10:05")
    snap = (await client.get("/api/snapshot", params={"source": "live"})).json()
    assert snap["mode"] == "live" and snap["as_of"] == status["as_of"]
    assert snap["bullish"] or snap["bearish"]


async def test_replay_source_without_replay(client: httpx.AsyncClient) -> None:
    status = (await client.get("/api/status", params={"source": "replay"})).json()
    assert status["freshness"] == "REPLAY" and status["replay"] is None
    r = await client.get("/api/snapshot", params={"source": "replay"})
    assert r.status_code == 404 and r.json()["detail"] == "no replay is running"


async def test_bad_source_is_422(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/snapshot", params={"source": "paper"})).status_code == 422


async def test_stock_detail_and_interval(client: httpx.AsyncClient, ctx: Ctx) -> None:
    symbol = ctx.live.members()[0].symbol
    full = await client.get(f"/api/stocks/{symbol.lower()}")
    assert full.status_code == 200
    body = full.json()
    assert body["symbol"] == symbol and body["candles_1m"] and body["candles_5m"]
    slim = (await client.get(f"/api/stocks/{symbol}", params={"interval": "5m"})).json()
    assert slim["candles_1m"] == [] and slim["candles_5m"] == body["candles_5m"]


async def test_stock_detail_errors(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/stocks/NOPE")).status_code == 404
    r = await client.get("/api/stocks/NOPE", params={"as_of": "2026-01-05T03:00:00+05:30"})
    assert r.status_code == 404


async def test_board_row_matches_detail(client: httpx.AsyncClient) -> None:
    snap = (await client.get("/api/snapshot")).json()
    row = (snap["bullish"] or snap["bearish"])[0]
    detail = (await client.get(f"/api/stocks/{row['symbol']}")).json()
    assert detail["as_of"] == snap["as_of"]
    assert detail["strength"]["last"] == row["ltp"]  # contracts §11.10
    assert detail["board_rank"] == row["rank"]


async def test_universe(client: httpx.AsyncClient, ctx: Ctx) -> None:
    rows = (await client.get("/api/universe")).json()
    assert [r["symbol"] for r in rows] == sorted(m.symbol for m in ctx.live.members())
    assert all(r["has_future"] for r in rows)


async def test_status_and_snapshot_on_holiday(tmp_path: Path) -> None:
    """Review Focus 4: holiday shows the last recorded session's closing board, labelled HOLIDAY."""
    cfg = cfg_in(tmp_path)
    holiday = date(2026, 1, 6)
    cal = TradingCalendar(
        CalendarConfig(years={2026: YearCalendar(holidays=[Holiday(date=holiday, name="Test")])}),
        cfg.app.session,
    )
    m = market(30)
    host = EngineHost(m.universe, m.contexts, mode="live", session=m.session)
    host.add_candles(m.candles)
    lines = tuple(
        host.snapshot_at(ts("09:16") + timedelta(minutes=i), ScoringConfig()).model_dump_json()
        for i in range(30)
    )
    write_recording(cfg.resolve_path(cfg.app.paths.recordings_dir), m, snapshots=lines)
    clock = ManualClock(ts("11:00", holiday))
    live = LiveSession(
        cfg,
        EnvSettings(),
        ClockedFakeAdapter(clock),
        clock,
        calendar=cal,
        sleep=ClockSleep(clock),
        timer_interval=0.01,
    )
    await live.run(stop_at=clock.now())
    app = create_app(cfg, EnvSettings(), live=live, start_live=False)
    async with client_for(app) as client:
        status = (await client.get("/api/status")).json()
        assert status["freshness"] == "HOLIDAY" and status["session_date"] == "2026-01-06"
        snap = (await client.get("/api/snapshot")).json()
        assert snap["as_of"].startswith("2026-01-05T09:45")
        assert (await client.get("/api/stocks/UPP")).status_code == 200


async def test_flow_matches_snapshot_minute(client: httpx.AsyncClient, ctx: Ctx) -> None:
    snap = (await client.get("/api/snapshot")).json()
    flow = (await client.get("/api/flow")).json()
    assert flow["as_of"] == snap["as_of"] and flow["mode"] == "live"
    assert len(flow["stocks"]) == len(ctx.live.members())
    assert set(flow["profiles"]) == {r["symbol"] for r in snap["bullish"] + snap["bearish"]}
    same = (await client.get("/api/flow", params={"as_of": snap["as_of"]})).json()
    assert same["minutes"] == flow["minutes"] > 0
    assert all(len(st["path"]) == flow["minutes"] for st in flow["stocks"])


async def test_flow_errors(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/flow", params={"source": "replay"})).status_code == 404
    assert (await client.get("/api/flow", params={"as_of": "2026-01-05T03:00:00+05:30"})).status_code == 404


async def test_quotes(client: httpx.AsyncClient) -> None:
    body = (await client.get("/api/quotes")).json()
    assert [q["label"] for q in body["indices"]][:3] == ["NIFTY 50", "BANK NIFTY", "SENSEX"]
    assert body["indices"][0]["ltp"] is not None
    assert isinstance(body["prices"], dict)

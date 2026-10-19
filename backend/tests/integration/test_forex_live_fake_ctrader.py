"""Plan 09 acceptance: a forex session on cTrader, end to end against the in-process fake Open API server.

Real adapter, real WebSocket framing, real prepare/backfill/engine/recorder, forex config from a tmp copy of
config/forex; only the broker's far end and the clock are fake. Starts Monday 00:05 FX, so the first five
minutes come from M1 history and the rest from pushed spot ticks.
"""

import asyncio
import shutil
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
import yaml

from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from omf.api.app import create_app
from omf.config.loader import EnvSettings, LoadedConfig, load_config
from omf.engine.types import MarketSnapshot
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.recorder.layout import RecordingPaths
from omf.recorder.replay import ReplaySource
from omf.runtime.live import LiveSession
from omf.runtime.replay_session import ReplaySession
from omf.timeutil import at
from tests.adapters.ctrader.fake_server import FakeCTrader
from tests.adapters.ctrader.harness import build_adapter
from tests.unit.api.conftest import client_for
from tests.unit.runtime.helpers import ClockSleep

REPO_FOREX = Path(__file__).resolve().parents[3] / "config" / "forex"
MONDAY = date(2026, 10, 19)
IDS = {"EURUSD": 1, "GBPUSD": 2, "XAUUSD": 3}
START = {"EURUSD": 1.08, "GBPUSD": 1.27, "XAUUSD": 2650.0}
# fractional price move per minute: EURUSD trends up, XAUUSD down, GBPUSD only wiggles
STEP = {"EURUSD": 0.0004, "GBPUSD": 0.0, "XAUUSD": -0.0004}
MIDNIGHT = time(0)


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def _price(symbol: str, minute: float) -> float:
    wiggle = 0.0001 if symbol == "GBPUSD" and int(minute) % 2 else 0.0
    return round(START[symbol] * (1 + STEP[symbol] * minute) + wiggle, 5)


def _forex_config(tmp_path: Path) -> LoadedConfig:
    config_dir = tmp_path / "config" / "forex"  # app.yaml paths are ../../var/forex: they land in tmp_path
    shutil.copytree(REPO_FOREX, config_dir)
    app_yaml = config_dir / "app.yaml"
    raw = yaml.safe_load(app_yaml.read_text())
    raw["market"]["symbols"] = list(IDS)
    app_yaml.write_text(yaml.safe_dump(raw))
    return load_config(config_dir, env=EnvSettings())  # also switches the market time zone and price digits


def _seed_server(server: FakeCTrader) -> None:
    for symbol, symbol_id in IDS.items():
        server.add_symbol(symbol_id, symbol, 5, f"{symbol} test pair")
        start = START[symbol]
        day = MONDAY - timedelta(days=60)
        while day < MONDAY:
            if day.weekday() < 5:  # a D1 bar opens at 00:00 FX of its weekday
                server.add_bar(
                    symbol_id,
                    mm.D1,
                    _ms(at(day, MIDNIGHT)),
                    start,
                    start * 1.004,
                    start * 0.996,
                    start,
                    100_000,
                )
            day += timedelta(days=1)
        for minute in range(5):  # M1 for 00:00-00:04 of today
            o, c = _price(symbol, minute), _price(symbol, minute + 1)
            server.add_bar(
                symbol_id,
                mm.M1,
                _ms(at(MONDAY, MIDNIGHT) + timedelta(minutes=minute)),
                o,
                max(o, c),
                min(o, c),
                c,
                100,
            )


async def _push_minute(server: FakeCTrader, clock: ManualClock, ticks: list[int], minute: int) -> None:
    """Two spot ticks per symbol inside `minute`; waits until the adapter has stamped each batch."""
    for second in (10, 40):
        clock.set(at(MONDAY, MIDNIGHT) + timedelta(minutes=minute, seconds=second))
        expected = len(ticks) + len(IDS)
        for symbol, symbol_id in IDS.items():
            raw = round(_price(symbol, minute + second / 60) * 100_000)
            await server.push_spot(symbol_id, raw, raw, _ms(clock.now()))
        async with asyncio.timeout(5):
            while len(ticks) < expected:  # the adapter stamps a tick with clock.now() when it reads it
                await asyncio.sleep(0.005)


async def test_forex_session_on_fake_ctrader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _forex_config(tmp_path)
    clock = ManualClock(at(MONDAY, MIDNIGHT) + timedelta(minutes=5))
    ticks: list[int] = []
    async with FakeCTrader() as server:
        _seed_server(server)
        adapter, _ = build_adapter(server, tmp_path, clock, symbols=list(IDS))
        original = adapter._tick
        monkeypatch.setattr(adapter, "_tick", lambda *a: (ticks.append(1), original(*a))[1])
        live = LiveSession(
            cfg,
            EnvSettings(),
            adapter,
            clock,
            calendar=TradingCalendar(cfg.calendar, cfg.app.session),
            sleep=ClockSleep(clock),
            timer_interval=0.01,
        )
        stop_at = at(MONDAY, MIDNIGHT) + timedelta(minutes=20, seconds=2)
        run = asyncio.create_task(live.run(stop_at=stop_at))
        try:
            async with asyncio.timeout(10):
                while m.ProtoOASubscribeSpotsReq().payloadType not in server.received:
                    await asyncio.sleep(0.005)
            await asyncio.sleep(0.1)  # the adapter starts listening right after the subscribe reply
            for minute in range(5, 20):
                await _push_minute(server, clock, ticks, minute)
            clock.set(stop_at)
            async with asyncio.timeout(10):
                await run
        finally:
            run.cancel()
            await adapter.aclose()

    app = create_app(cfg, EnvSettings(), live=live, start_live=False, frontend_dist=tmp_path / "no-dist")
    async with client_for(app) as client:
        snap = (await client.get("/api/snapshot")).json()
        flow = (await client.get("/api/flow")).json()
    expected_as_of = at(MONDAY, MIDNIGHT) + timedelta(minutes=20)
    assert datetime.fromisoformat(snap["as_of"]) == expected_as_of
    assert datetime.fromisoformat(flow["as_of"]) == expected_as_of
    assert snap["bullish"][0]["symbol"] == "EURUSD"
    assert snap["bearish"][0]["symbol"] == "XAUUSD"
    assert len(flow["stocks"]) == 3
    for stock in flow["stocks"]:
        assert stock["last"] is not None and stock["last"] == round(stock["last"], 5)
    last = {s["symbol"]: s["last"] for s in flow["stocks"]}
    assert last["EURUSD"] == pytest.approx(_price("EURUSD", 19 + 40 / 60), abs=2e-5)

    day_dir = RecordingPaths.for_date(live.recordings_dir, MONDAY).day_dir
    assert day_dir.is_dir() and day_dir.is_relative_to(tmp_path / "var" / "forex")
    recorded = [MarketSnapshot.model_validate_json(x).as_of for x in ReplaySource(day_dir).snapshots()]
    assert recorded[-1] == expected_as_of

    replay = ReplaySession.from_source(ReplaySource(day_dir), sleep=ClockSleep(ManualClock(expected_as_of)))
    await replay.open()
    assert replay.state.latest is not None
    # a live recording replays from the first minute the engine evaluated (the backfill point), not the open
    assert replay.state.latest.as_of == at(MONDAY, MIDNIGHT) + timedelta(minutes=5)

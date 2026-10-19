"""LiveSession._prepare in forex mode: an empty universe (every configured symbol missing at the broker) is an
error that is retried, never a cached day; a partial universe still runs and is cached."""

import shutil
from datetime import date, time, timedelta
from pathlib import Path

import pytest
import yaml

from omf.adapters.base import AdapterError
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from omf.config.loader import EnvSettings, LoadedConfig, load_config
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.prepare import prepared_path
from omf.runtime.live import LiveSession
from omf.timeutil import at
from tests.adapters.ctrader.fake_server import FakeCTrader
from tests.adapters.ctrader.harness import build_adapter
from tests.unit.runtime.helpers import ClockSleep

REPO_FOREX = Path(__file__).resolve().parents[4] / "config" / "forex"
MONDAY = date(2026, 10, 19)


def _config(tmp_path: Path, symbols: list[str]) -> LoadedConfig:
    config_dir = tmp_path / "config" / "forex"  # app.yaml paths are ../../var/forex: they land in tmp_path
    shutil.copytree(REPO_FOREX, config_dir)
    raw = yaml.safe_load((config_dir / "app.yaml").read_text())
    raw["market"]["symbols"] = symbols
    (config_dir / "app.yaml").write_text(yaml.safe_dump(raw))
    return load_config(config_dir, env=EnvSettings())


def _live(
    tmp_path: Path, server: FakeCTrader, symbols: list[str], cfg: LoadedConfig
) -> tuple[LiveSession, ManualClock]:
    clock = ManualClock(at(MONDAY, time(0)) + timedelta(minutes=5))
    adapter, _ = build_adapter(server, tmp_path, clock, symbols=symbols)
    live = LiveSession(
        cfg,
        EnvSettings(),
        adapter,
        clock,
        calendar=TradingCalendar(cfg.calendar, cfg.app.session),
        sleep=ClockSleep(clock),
        timer_interval=0.01,
    )
    return live, clock


def _add_pair(server: FakeCTrader, symbol_id: int, name: str, *, history: bool) -> None:
    server.add_symbol(symbol_id, name, 5)
    day = MONDAY - timedelta(days=10)
    while history and day < MONDAY:
        if day.weekday() < 5:
            ms = int(at(day, time(0)).timestamp() * 1000)
            server.add_bar(symbol_id, mm.D1, ms, 1.08, 1.085, 1.075, 1.08, 1000)
        day += timedelta(days=1)


async def test_an_empty_forex_universe_is_an_error_and_is_not_cached(tmp_path: Path) -> None:
    cfg = _config(tmp_path, ["EURUSD", "GBPUSD"])
    async with FakeCTrader() as server:
        _add_pair(server, 1, "EURUSD.r", history=True)  # the broker suffixes every name
        _add_pair(server, 2, "GBPUSD.r", history=True)
        live, _ = _live(tmp_path, server, ["EURUSD", "GBPUSD"], cfg)
        try:
            with pytest.raises(AdapterError, match="symbols not offered by this broker: EURUSD, GBPUSD"):
                await live._prepare(MONDAY)
        finally:
            await live.adapter.aclose()  # type: ignore[attr-defined]
    assert not prepared_path(cfg, MONDAY).exists()


async def test_a_partial_forex_universe_runs_and_is_cached(tmp_path: Path) -> None:
    cfg = _config(tmp_path, ["EURUSD", "GBPUSD"])
    async with FakeCTrader() as server:
        _add_pair(server, 1, "EURUSD", history=True)
        _add_pair(server, 2, "GBPUSD.r", history=True)
        live, _ = _live(tmp_path, server, ["EURUSD", "GBPUSD"], cfg)
        try:
            prepared = await live._prepare(MONDAY)
        finally:
            await live.adapter.aclose()  # type: ignore[attr-defined]
    assert [m.symbol for m in prepared.universe] == ["EURUSD"]
    assert any("GBPUSD" in w for w in prepared.warnings)
    assert prepared_path(cfg, MONDAY).is_file()

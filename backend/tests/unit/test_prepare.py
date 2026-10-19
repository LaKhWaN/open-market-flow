import shutil
from dataclasses import replace
from datetime import date, time, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from omf.adapters.fake import FakeAdapter
from omf.cli import app
from omf.config.loader import EnvSettings, LoadedConfig, default_config_dir, load_config
from omf.config.schema import PathsConfig
from omf.history.store import HistoryStore
from omf.market_calendar.clock import ManualClock
from omf.models import Candle, Instrument
from omf.prepare import (
    NotATradingDayError,
    PreparedDay,
    load_prepared,
    prepare_day,
    prepared_path,
    previous_session_date,
    save_prepared,
)
from omf.recorder.meta import RecordingMeta
from omf.timeutil import at
from tests.unit.test_fx_universe import fx

D = date(2026, 1, 5)  # Monday; fake data ignores holidays


def fake_config(tmp_path: Path) -> LoadedConfig:
    base = load_config(default_config_dir(), env=EnvSettings(omf_broker="fake"))
    var = tmp_path / "var"
    paths = PathsConfig(data_dir=var, recordings_dir=var / "recordings", db_path=var / "omf.duckdb")
    return replace(base, app=base.app.model_copy(update={"paths": paths}))


async def _prepare(tmp_path: Path) -> tuple[LoadedConfig, FakeAdapter, PreparedDay]:
    cfg = fake_config(tmp_path)
    adapter = FakeAdapter(ManualClock(at(D, time(8, 30))))
    with HistoryStore(tmp_path / "history.duckdb") as store:
        prepared = await prepare_day(adapter, cfg, D, store=store)
    return cfg, adapter, prepared


async def test_prepare_day_builds_universe_and_contexts(tmp_path: Path) -> None:
    _, adapter, prepared = await _prepare(tmp_path)
    symbols = [m.symbol for m in prepared.universe]
    assert symbols == sorted(s.symbol for s in adapter.stocks)
    assert all(
        m.future is not None and m.future.expiry is not None and m.future.expiry > D
        for m in prepared.universe
    )
    assert [m.sector for m in prepared.universe] == [adapter.sector_map()[s] for s in symbols]
    assert set(prepared.day_context) == set(symbols)
    first = prepared.universe[0]
    ctx = prepared.day_context[first.symbol]
    assert ctx.adr is not None and ctx.adr > 0
    friday = await adapter.get_daily_history(first.equity.instrument_key, date(2026, 1, 2), date(2026, 1, 2))
    assert ctx.prev_close == friday[-1].close
    assert ctx.prev_fut_oi is not None
    assert prepared.ban_list.source == "disabled"
    assert prepared.session.open == at(D, time(9, 15))
    assert first.future is not None
    assert prepared.instrument_keys[:2] == [first.equity.instrument_key, first.future.instrument_key]
    assert len(prepared.instrument_keys) == 2 * len(symbols)


async def test_weekend_is_not_a_trading_day(tmp_path: Path) -> None:
    cfg = fake_config(tmp_path)
    adapter = FakeAdapter(ManualClock(at(date(2026, 1, 10), time(8, 30))))
    with HistoryStore(tmp_path / "history.duckdb") as store, pytest.raises(NotATradingDayError):
        await prepare_day(adapter, cfg, date(2026, 1, 10), store=store)


def test_previous_session_date_skips_weekend() -> None:
    adapter = FakeAdapter(ManualClock(at(D, time(8, 30))))
    assert previous_session_date(adapter.session_for, D) == date(2026, 1, 2)
    assert previous_session_date(lambda d: None, D) is None


async def test_save_load_round_trip(tmp_path: Path) -> None:
    cfg, _, prepared = await _prepare(tmp_path)
    path = prepared_path(cfg, D)
    assert path == tmp_path / "var" / "prepared" / "2026-01-05.json"
    save_prepared(path, prepared, at(D, time(8, 31)))
    assert load_prepared(path) == prepared
    assert not list(path.parent.glob("*.tmp"))


async def test_meta_from_prepared(tmp_path: Path) -> None:
    cfg, _, prepared = await _prepare(tmp_path)
    meta = RecordingMeta.from_prepared(prepared, cfg, broker="fake", started_at=at(D, time(9, 0)))
    assert [m.symbol for m in meta.members()] == [m.symbol for m in prepared.universe]
    assert meta.contexts() == dict(prepared.day_context)
    assert meta.grace_seconds == cfg.app.session.engine_delay_seconds
    assert meta.record_ticks is cfg.app.recording.ticks
    assert meta.scoring_config() == cfg.scoring
    assert meta.session_window().open == prepared.session.open
    assert meta.backfilled_until is None


def _copy_config(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    shutil.copytree(default_config_dir(), config_dir)
    return config_dir  # app.yaml paths (../var) now resolve to tmp_path/var; tmp_path/data does not exist


def test_cli_prepare_with_fake_broker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMF_BROKER", "fake")
    config_dir = _copy_config(tmp_path)
    result = CliRunner().invoke(app, ["prepare", "--date", "2026-01-05", "--config-dir", str(config_dir)])
    assert result.exit_code == 0, result.output
    assert "Prepared 2026-01-05: 12 stocks" in result.output
    assert (tmp_path / "var" / "prepared" / "2026-01-05.json").is_file()


def test_cli_prepare_rejects_weekend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMF_BROKER", "fake")
    config_dir = _copy_config(tmp_path)
    result = CliRunner().invoke(app, ["prepare", "--date", "2026-01-10", "--config-dir", str(config_dir)])
    assert result.exit_code == 1
    assert not (tmp_path / "var" / "prepared" / "2026-01-10.json").exists()


class StubFxAdapter:
    """Not a FakeAdapter: forces the real-broker path of prepare_day."""

    name = "stub-fx"

    def __init__(self, symbols: list[str]) -> None:
        self._instruments = [fx(s) for s in symbols]

    async def get_instruments(self) -> list[Instrument]:
        return self._instruments

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        days = [date(2026, 1, 1) + timedelta(days=i) for i in range(2)]  # Thu, Fri: FX days are Mon-Fri
        return [
            Candle(instrument_key, "1d", at(d, time(0, 0)), 1.10, 1.12, 1.09, 1.11, 1000, None)
            for d in days
            if start <= d <= end
        ]


async def test_forex_prepare_needs_no_sectors_or_ban_list(tmp_path: Path) -> None:
    base = load_config(
        default_config_dir().parent / "config" / "forex", env=EnvSettings(omf_broker="ctrader")
    )
    var = tmp_path / "var"
    paths = PathsConfig(data_dir=var, recordings_dir=var / "recordings", db_path=var / "omf.duckdb")
    cfg = replace(base, app=base.app.model_copy(update={"paths": paths}))
    assert cfg.app.market.kind == "forex"
    assert not cfg.reference_dir.exists()  # no sectors.csv, ban list or corporate actions to read
    wanted = list(cfg.app.market.symbols)
    adapter = StubFxAdapter([*wanted[:3], "GBPUSD.r"])
    with HistoryStore(tmp_path / "history.duckdb") as store:
        prepared = await prepare_day(adapter, cfg, D, store=store)  # type: ignore[arg-type]
    assert [m.symbol for m in prepared.universe] == wanted[:3]
    assert all(m.future is None and not m.banned for m in prepared.universe)
    assert prepared.ban_list.source == "disabled" and not prepared.ban_list.symbols
    assert prepared.instrument_keys == [f"FX|{s}" for s in wanted[:3]]
    assert set(prepared.day_context) == set(wanted[:3])
    assert prepared.day_context["EURUSD"].prev_close == 1.11
    assert "corporate_actions_missing" not in prepared.warnings
    assert any(w.startswith("symbols not offered by this broker") for w in prepared.warnings)

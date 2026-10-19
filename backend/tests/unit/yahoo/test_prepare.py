"""Prepare the forex day from Yahoo's (fake) data: the universe and previous closes the engine needs."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from omf.adapters.yahoo.adapter import YahooAdapter
from omf.config.loader import EnvSettings, default_config_dir, load_config
from omf.config.schema import PathsConfig
from omf.history.store import HistoryStore
from omf.prepare import prepare_day
from omf.timeutil import FX, set_market_tz
from tests.adapters.yahoo.fake import TODAY, FakeYahoo, clock, seed_eurusd


async def test_prepare_finds_the_universe_and_previous_closes(tmp_path: Path) -> None:
    set_market_tz(FX)
    base = load_config(default_config_dir().parent / "config" / "forex", env=EnvSettings(omf_broker="yahoo"))
    var = tmp_path / "var"
    paths = PathsConfig(data_dir=var, recordings_dir=var / "recordings", db_path=var / "omf.duckdb")
    cfg = replace(base, app=base.app.model_copy(update={"paths": paths}))
    fake = FakeYahoo(["EURUSD=X", "GBPUSD=X"])  # every other configured pair is "not found"
    for ticker in fake.tickers:
        seed_eurusd(fake, ticker)
    adapter = YahooAdapter.from_config(cfg, EnvSettings(), clock())
    adapter._http = fake.client()
    with HistoryStore(tmp_path / "history.duckdb") as store:
        prepared = await prepare_day(adapter, cfg, TODAY, store=store)
        last_cached = max(c.ts.date() for c in store.get_daily("FX|EURUSD", date(2026, 9, 1), TODAY))
    assert [m.symbol for m in prepared.universe] == ["EURUSD", "GBPUSD"]
    assert any(w.startswith("symbols not offered by this broker") for w in prepared.warnings)
    ctx = prepared.day_context["EURUSD"]
    assert ctx.prev_close == pytest.approx(1.1 + 11 / 1000 + 0.001)  # Fri 16 Oct: the last completed day
    assert (
        ctx.adr is not None and ctx.avg_daily_volume is None
    )  # no volume on Yahoo forex: not a rel-volume input
    assert last_cached == date(2026, 10, 16)  # the partial current day never reaches the cache

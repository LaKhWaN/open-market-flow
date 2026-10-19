"""Pick the market-data adapter named in app.yaml (or OMF_BROKER)."""

from __future__ import annotations

from omf.adapters.base import MarketDataAdapter
from omf.adapters.ctrader.adapter import CTraderAdapter
from omf.adapters.fake import FakeAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.adapters.yahoo.adapter import YahooAdapter
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.clock import Clock


def build_adapter(
    cfg: LoadedConfig, env: EnvSettings, clock: Clock, *, fake_realtime: bool = False
) -> MarketDataAdapter:
    if cfg.app.broker.name == "fake":
        return FakeAdapter(
            clock,
            session_open=cfg.app.session.open,
            session_close=cfg.app.session.close,
            realtime=fake_realtime,
        )
    if (
        cfg.app.broker.name == "ctrader"
    ):  # fake_realtime only applies to the fake broker, so it is ignored here
        return CTraderAdapter.from_config(cfg, env, clock)
    if cfg.app.broker.name == "yahoo":  # dev-only forex data, see docs/setup/forex-yahoo-dev.md
        return YahooAdapter.from_config(cfg, env, clock)
    return UpstoxAdapter.from_config(cfg, env, clock)

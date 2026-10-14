"""Pick the market-data adapter named in app.yaml (or OMF_BROKER)."""

from __future__ import annotations

from omf.adapters.base import MarketDataAdapter
from omf.adapters.fake import FakeAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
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
    return UpstoxAdapter.from_config(cfg, env, clock)

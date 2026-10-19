"""Builds a CTraderAdapter wired to a FakeCTrader and a temporary token store (shared by the adapter tests)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import SecretStr

from omf.adapters.ctrader.adapter import CTraderAdapter
from omf.adapters.ctrader.tokens import CTraderToken, CTraderTokenStore
from omf.market_calendar.clock import Clock
from omf.timeutil import FX
from tests.adapters.ctrader.fake_server import FakeCTrader

NOW = datetime(2026, 10, 19, 10, 0, 30, tzinfo=FX)  # a Monday; FX is UTC+3 in northern summer
ACCESS = "access-0"
REFRESH = "refresh-0"


def build_adapter(
    server: FakeCTrader,
    tmp_path: Path,
    clock: Clock,
    *,
    symbols: Sequence[str],
    environment: Literal["demo", "live"] = "demo",
    expires_in: timedelta | None = timedelta(days=10),
    account_id: int | None = None,
) -> tuple[CTraderAdapter, CTraderTokenStore]:
    """`expires_in=None` leaves the token store empty (not logged in)."""
    server.access_tokens.add(ACCESS)
    store = CTraderTokenStore(tmp_path / "ctrader_tokens.json")
    if expires_in is not None:
        store.save(CTraderToken(SecretStr(ACCESS), SecretStr(REFRESH), clock.now() + expires_in, account_id))
    adapter = CTraderAdapter(
        client_id=server.client_id,
        client_secret=SecretStr(server.client_secret),
        store=store,
        clock=clock,
        environment=environment,
        symbols=symbols,
        url=server.url,
    )
    return adapter, store

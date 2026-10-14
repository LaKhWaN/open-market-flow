"""Manual check: which Upstox APIs accept your configured token. Never prints token values.

Usage (from backend/):  uv run python ../scripts/check_upstox_access.py
Run once during market hours to also confirm the live feed sends data.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from omf.adapters.base import AdapterError
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.config.loader import load_config, load_env
from omf.market_calendar.clock import WallClock
from omf.models import Tick


async def main() -> None:
    env = load_env()
    cfg = load_config(env=env)
    clock = WallClock()
    adapter = UpstoxAdapter.from_config(cfg, env, clock)
    status = await adapter.ensure_auth()
    print(f"auth: ok={status.ok} method={status.method} ({status.message})")
    try:
        instruments = await adapter.get_instruments()
        future = next(i for i in instruments if i.segment == "NSE_FO")
        equity_key = future.underlying_key or ""
        print(f"PASS instruments: {len(instruments)} rows")
        today = clock.now().date()
        for label, call in (
            ("daily history (equity)", adapter.get_daily_history(equity_key, today - timedelta(days=10), today)),
            ("daily history (future, OI)", adapter.get_daily_history(future.instrument_key, today - timedelta(days=10), today)),
            ("intraday 1m (equity)", adapter.get_intraday_history(equity_key)),
        ):
            try:
                candles = await call
                print(f"PASS {label}: {len(candles)} candles")
            except AdapterError as exc:
                print(f"FAIL {label}: {exc}")
        try:
            async with asyncio.timeout(15):
                async for event in adapter.stream([equity_key, future.instrument_key]):
                    print(f"     feed event: {type(event).__name__}")
                    if isinstance(event, Tick):
                        print("PASS live feed: received a tick")
                        break
        except TimeoutError:
            print("INFO live feed: connected but no tick within 15 s (market closed?)")
        except AdapterError as exc:
            print(f"FAIL live feed: {exc}")
    finally:
        await adapter.aclose()


if __name__ == "__main__":
    asyncio.run(main())

"""UpstoxAdapter: the MarketDataAdapter implementation for Upstox (contracts §6.1)."""

from __future__ import annotations

import logging
import os
import tempfile
import urllib.parse
from collections.abc import AsyncIterator, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from omf.adapters.base import AdapterError, AuthStatus, FeedEvent
from omf.adapters.upstox.auth import TokenResolver
from omf.adapters.upstox.client import UpstoxHttp
from omf.adapters.upstox.feed import UpstoxFeed
from omf.adapters.upstox.history import (
    daily_candles_path,
    intraday_candles_path,
    minute_candles_path,
    parse_candles,
)
from omf.adapters.upstox.instruments import NSE_INSTRUMENTS_URL, decode_instrument_file, parse_instruments
from omf.adapters.upstox.ratelimit import limiter_for
from omf.adapters.upstox.token_store import TokenStore
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.clock import Clock
from omf.models import Candle, Instrument

log = logging.getLogger(__name__)

INSTRUMENT_CACHE_DAYS = 7


class UpstoxAdapter:
    name = "upstox"

    def __init__(
        self, http: UpstoxHttp, tokens: TokenResolver, feed: UpstoxFeed, clock: Clock, *, cache_dir: Path
    ) -> None:
        self._http = http
        self._tokens = tokens
        self._feed = feed
        self._clock = clock
        self._cache_dir = cache_dir

    @classmethod
    def from_config(cls, cfg: LoadedConfig, env: EnvSettings, clock: Clock) -> UpstoxAdapter:
        data_dir = cfg.resolve_path(cfg.app.paths.data_dir)
        tokens = TokenResolver(TokenStore(data_dir / "tokens.json"), env, clock)
        http = UpstoxHttp(tokens, limiter_for(cfg.app.history))
        return cls(http, tokens, UpstoxFeed(http, clock), clock, cache_dir=data_dir / "cache" / "instruments")

    @property
    def tokens(self) -> TokenResolver:
        return self._tokens

    async def ensure_auth(self) -> AuthStatus:
        return self._tokens.status()

    async def get_instruments(self) -> list[Instrument]:
        today = self._clock.now().date()
        cache = self._cache_dir / f"NSE-{today:%Y%m%d}.json.gz"
        if cache.exists():
            raw = cache.read_bytes()
        else:
            raw = await self._http.get_bytes(NSE_INSTRUMENTS_URL)
            _atomic_write(cache, raw)
            self._prune_cache(today)
        parsed = parse_instruments(decode_instrument_file(raw))
        if not parsed.instruments:
            raise AdapterError("instrument file contained no NSE equities or stock futures")
        return parsed.instruments

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        if start > end:
            return []
        payload = await self._http.get_json(daily_candles_path(instrument_key, start, end))
        return [c for c in parse_candles(payload, instrument_key, "1d") if start <= c.ts.date() <= end]

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        payload = await self._http.get_json(intraday_candles_path(instrument_key))
        return parse_candles(payload, instrument_key, "1m")

    async def get_quotes(
        self, instrument_keys: Sequence[str]
    ) -> dict[str, tuple[float | None, float | None]]:
        """(last price, previous close) per key from the V3 LTP quote; keys the broker doesn't know are left out."""
        if not instrument_keys:
            return {}
        query = urllib.parse.quote(",".join(instrument_keys), safe="")
        payload = await self._http.get_json(f"/v3/market-quote/ltp?instrument_key={query}")
        out: dict[str, tuple[float | None, float | None]] = {}
        for row in (payload.get("data") or {}).values():
            key = row.get("instrument_token")
            if key in instrument_keys:
                ltp, cp = row.get("last_price"), row.get("cp")
                out[key] = (float(ltp) if ltp else None, float(cp) if cp else None)
        return out

    async def get_minute_history(self, instrument_key: str, day: date) -> list[Candle]:
        # The historical-candle endpoint has no rows for the current day; the intraday one serves it.
        path = (
            intraday_candles_path(instrument_key)
            if day == self._clock.now().date()
            else minute_candles_path(instrument_key, day)
        )
        payload = await self._http.get_json(path)
        return [c for c in parse_candles(payload, instrument_key, "1m") if c.ts.date() == day]

    async def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        async for event in self._feed.events(instrument_keys):
            yield event

    async def aclose(self) -> None:
        await self._http.aclose()

    def _prune_cache(self, today: date) -> None:
        cutoff = today - timedelta(days=INSTRUMENT_CACHE_DAYS)
        for path in self._cache_dir.glob("NSE-*.json.gz"):
            try:
                stamp = datetime.strptime(path.name[4:12], "%Y%m%d").date()  # noqa: DTZ007 - date only
            except ValueError:
                continue
            if stamp < cutoff:
                path.unlink(missing_ok=True)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise

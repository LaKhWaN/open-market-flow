"""CTraderAdapter: read-only market data from a cTrader account over the Spotware Open API (spot ticks,
M1/D1 bars). It never sends a trading message: the connection allowlists read-only request types.

`from_config` builds it from app.yaml and the CTRADER_* environment settings.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

import httpx
from google.protobuf.message import Message
from pydantic import SecretStr

from omf.adapters.base import AdapterError, AuthStatus, ConnectionEvent, FeedEvent
from omf.adapters.ctrader import codec
from omf.adapters.ctrader.auth import refresh_token
from omf.adapters.ctrader.connection import CTraderConnection
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from omf.adapters.ctrader.tokens import (
    CTraderToken,
    CTraderTokenStore,
    CTraderTokenStoreError,
    ctrader_token_store,
)
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.clock import Clock
from omf.models import Candle, Instrument, Interval, Tick
from omf.timeutil import FX, at, from_epoch_ms

log = logging.getLogger(__name__)

URLS = {"demo": "wss://demo.ctraderapi.com:5035", "live": "wss://live.ctraderapi.com:5035"}
REFRESH_WITHIN = timedelta(days=1)
MAX_PAGES = 1000  # a bound on hasMore paging; a day of M1 bars is one page or two
ONE_DAY = timedelta(days=1)
MIDNIGHT = time(0)
SATURDAY = 5


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


class CTraderAdapter:
    name = "ctrader"

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: SecretStr,
        store: CTraderTokenStore,
        clock: Clock,
        environment: Literal["demo", "live"],
        symbols: Sequence[str],
        url: str | None = None,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._store = store
        self._clock = clock
        self._environment = environment
        self._symbols = list(symbols)
        self._url = url or URLS[environment]
        self._http = http or httpx.AsyncClient(timeout=15.0)
        self._owns_http = http is None
        self._refresh_lock = asyncio.Lock()  # a refresh invalidates the old pair, so it must never run twice
        self._conn_lock = asyncio.Lock()
        self._conn: CTraderConnection | None = None
        self._conn_token: SecretStr | None = None  # the access token the shared connection authorised with
        self._account_id: int | None = None
        self._ids: dict[str, int] = {}  # instrument key -> symbolId
        self._digits: dict[int, int] = {}
        self.on_new_token: Callable[[CTraderToken], None] | None = None  # e.g. feeds the log redactor

    @classmethod
    def from_config(cls, cfg: LoadedConfig, env: EnvSettings, clock: Clock) -> CTraderAdapter:
        """Never raises for missing credentials: `ensure_auth` reports them, so the API still boots."""
        return cls(
            client_id=env.ctrader_client_id or "",
            client_secret=env.ctrader_client_secret or SecretStr(""),
            store=ctrader_token_store(cfg),
            clock=clock,
            environment=cfg.app.broker.environment,
            symbols=cfg.app.market.symbols,
        )

    # -- auth -------------------------------------------------------------------------------------

    async def ensure_auth(self) -> AuthStatus:
        if not self._client_id or not self._client_secret.get_secret_value():
            return AuthStatus(False, "none", None, "Set CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET in .env")
        try:
            token = await self._token()
            if token is None:
                return AuthStatus(False, "none", None, "Log in with cTrader in Settings")
            await self._connection(token)
        except (AdapterError, CTraderTokenStoreError) as exc:  # messages never carry tokens or URLs
            relogin = "TOKEN_INVALID" in str(exc) or (
                "token request failed" in str(exc) and "network error" not in str(exc)
            )  # the pair is dead, retrying will not help
            hint = ": log in again" if relogin else ""
            return AuthStatus(False, "access_token", None, f"cTrader login failed: {exc}{hint}")
        return AuthStatus(
            True, "access_token", token.expires_at, f"cTrader {self._environment} account {self._account_id}"
        )

    async def _token(self, *, rejected: SecretStr | None = None) -> CTraderToken | None:
        """The stored token, refreshed (and saved at once) when it expires within a day or was `rejected`.

        Shielded: a cancelled caller (e.g. the status timeout) must not interrupt a refresh before its save,
        because the old pair is already dead at Spotware. The inner task keeps the lock until it finishes.
        """
        return await asyncio.shield(self._refresh_if_due(rejected))

    async def _refresh_if_due(self, rejected: SecretStr | None) -> CTraderToken | None:
        async with self._refresh_lock:
            token = self._store.load()  # re-read: a caller that waited on the lock finds the new pair
            if token is None:
                return None
            expires_in = token.expires_at.astimezone(UTC) - self._clock.now().astimezone(UTC)
            if expires_in < REFRESH_WITHIN or (rejected is not None and token.access_token == rejected):
                token = await refresh_token(
                    self._http,
                    token=token,
                    client_id=self._client_id,
                    client_secret=self._client_secret,
                    now=self._clock.now(),
                )
                self._store.save(token)  # before anything else: the old pair is already dead
                if self.on_new_token is not None:
                    self.on_new_token(token)
            return token

    async def _open_session(self, token: CTraderToken) -> tuple[CTraderConnection, int]:
        """A new connection, application- and account-authorised. Closes it again if any step fails."""
        conn = CTraderConnection(self._url)
        await conn.open()
        try:
            await conn.request(
                m.ProtoOAApplicationAuthReq(
                    clientId=self._client_id, clientSecret=self._client_secret.get_secret_value()
                ),
                m.ProtoOAApplicationAuthRes,
            )
            access = token.access_token.get_secret_value()
            listing = await conn.request(
                m.ProtoOAGetAccountListByAccessTokenReq(accessToken=access),
                m.ProtoOAGetAccountListByAccessTokenRes,
            )
            account_id = self._pick_account(token, listing.ctidTraderAccount)
            await conn.request(
                m.ProtoOAAccountAuthReq(ctidTraderAccountId=account_id, accessToken=access),
                m.ProtoOAAccountAuthRes,
            )
        except BaseException:
            await conn.close()
            raise
        return conn, account_id

    def _pick_account(self, token: CTraderToken, accounts: Sequence[mm.ProtoOACtidTraderAccount]) -> int:
        live = self._environment == "live"
        matching = {a.ctidTraderAccountId for a in accounts if a.isLive == live}
        if token.account_id is not None and token.account_id in matching:
            return token.account_id
        for account in accounts:
            if account.isLive == live:
                self._store.set_account(account.ctidTraderAccountId)
                return account.ctidTraderAccountId
        raise AdapterError(f"this cTrader login has no {self._environment} account")

    async def _connection(self, token: CTraderToken | None = None) -> CTraderConnection:
        """The shared request connection, opened (or reopened after a drop or a token change) on demand."""
        async with self._conn_lock:
            token = token or await self._token()
            if token is None:
                raise AdapterError("not logged in to cTrader: log in with cTrader in Settings")
            if self._conn is not None and self._conn.connected and self._conn_token == token.access_token:
                return self._conn
            await self._drop_connection()
            self._conn, self._account_id = await self._open_session(token)
            self._conn_token = token.access_token
            return self._conn

    async def _drop_connection(self) -> None:
        conn, self._conn, self._conn_token = self._conn, None, None
        if conn is not None:
            await conn.close()

    async def _request[M: Message](
        self, message: Message, response: type[M], *, historical: bool = False
    ) -> M:
        return await (await self._connection()).request(message, response, historical=historical)

    # -- instruments ------------------------------------------------------------------------------

    async def get_instruments(self) -> list[Instrument]:
        await self._connection()
        account = self._account_id
        assert account is not None
        listing = await self._request(
            m.ProtoOASymbolsListReq(ctidTraderAccountId=account), m.ProtoOASymbolsListRes
        )
        by_name = {s.symbolName: s for s in listing.symbol}
        found = [by_name[name] for name in self._symbols if name in by_name]  # exact names only
        for name in self._symbols:
            if name not in by_name:
                log.warning("cTrader symbol %s not found on this account", name)
        if not found:
            return []
        details = await self._request(
            m.ProtoOASymbolByIdReq(ctidTraderAccountId=account, symbolId=[s.symbolId for s in found]),
            m.ProtoOASymbolByIdRes,
        )
        digits = {s.symbolId: s.digits for s in details.symbol}
        ids: dict[str, int] = {}
        out: list[Instrument] = []
        for light in found:
            if light.symbolId not in digits:
                continue
            name = light.symbolName
            key = f"FX|{name}"
            ids[key] = light.symbolId
            out.append(
                Instrument(
                    key,
                    name,
                    name,
                    light.description or name,
                    "FX",
                    "SPOT",
                    1,
                    10 ** -digits[light.symbolId],
                    None,
                    None,
                )
            )
        self._ids, self._digits = ids, digits
        return out

    async def _resolve(self, key: str) -> tuple[int, int]:
        """(symbolId, digits) for an instrument key; AdapterError if the key is not one of the configured symbols."""
        if key not in self._ids:
            await self.get_instruments()
        symbol_id = self._ids.get(key)
        if symbol_id is None:
            raise AdapterError(f"unknown cTrader instrument {key}")
        return symbol_id, self._digits[symbol_id]

    # -- history ----------------------------------------------------------------------------------

    async def _bars(
        self, key: str, period: mm.ProtoOATrendbarPeriod, interval: Interval, start: datetime, end: datetime
    ) -> list[Candle]:
        """Bars opening in [start, end], oldest first. A response holds only the newest chunk, so page back."""
        symbol_id, digits = await self._resolve(key)
        account = self._account_id
        assert account is not None
        found: dict[int, Candle] = {}
        upper = _ms(end)
        for _ in range(MAX_PAGES):
            res = await self._request(
                m.ProtoOAGetTrendbarsReq(
                    ctidTraderAccountId=account,
                    fromTimestamp=_ms(start),
                    toTimestamp=upper,
                    period=period,
                    symbolId=symbol_id,
                ),
                m.ProtoOAGetTrendbarsRes,
                historical=True,
            )
            for bar in res.trendbar:
                found[bar.utcTimestampInMinutes] = codec.trendbar_candle(
                    bar, key=key, interval=interval, digits=digits
                )
            if not (res.hasMore and res.trendbar):
                break
            upper = min(b.utcTimestampInMinutes for b in res.trendbar) * 60_000 - 1
        return [found[k] for k in sorted(found)]

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        if start > end:
            await self._resolve(instrument_key)
            return []
        bars = await self._bars(
            instrument_key,
            mm.D1,
            "1d",
            at(start, MIDNIGHT),
            at(end + ONE_DAY, MIDNIGHT) - timedelta(milliseconds=1),
        )
        out: list[Candle] = []
        for bar in bars:
            # A D1 bar opens at 17:00 New York, which is 00:00 FX of its market date.
            fx_day = bar.ts.astimezone(FX).date()
            if fx_day.weekday() >= SATURDAY or not start <= fx_day <= end:
                continue  # the engine's previous-session logic is weekday-based
            out.append(replace(bar, ts=at(fx_day, MIDNIGHT)))
        return out

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        now = self._clock.now()
        candles = await self._bars(instrument_key, mm.M1, "1m", at(now.date(), MIDNIGHT), now)
        return [c for c in candles if c.ts + timedelta(minutes=1) <= now]  # finished minutes only

    async def get_minute_history(self, instrument_key: str, day: date) -> list[Candle]:
        candles = await self._bars(
            instrument_key,
            mm.M1,
            "1m",
            at(day, MIDNIGHT),
            at(day + ONE_DAY, MIDNIGHT) - timedelta(milliseconds=1),
        )
        return [c for c in candles if c.ts.date() == day]

    # -- stream -----------------------------------------------------------------------------------

    def _event(
        self, state: Literal["connected", "disconnected", "reconnecting"], detail: str
    ) -> ConnectionEvent:
        return ConnectionEvent(self._clock.now(), state, detail)

    async def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        resolved = [(key, *await self._resolve(key)) for key in instrument_keys]
        by_id = {symbol_id: (key, digits) for key, symbol_id, digits in resolved}
        rejected: SecretStr | None = None
        while True:
            if rejected is not None:
                yield self._event("reconnecting", "access token invalidated, refreshing")
            try:
                token = await self._token(rejected=rejected)
                if token is None:
                    raise AdapterError("not logged in to cTrader: log in with cTrader in Settings")
            except (AdapterError, CTraderTokenStoreError) as exc:
                yield self._event(
                    "disconnected", "token invalid: log in again" if rejected is not None else str(exc)
                )
                return
            if rejected is not None:
                await self._drop_connection()  # the shared request connection holds the dead token too
            try:
                conn, account = await self._open_session(token)
            except AdapterError as exc:
                yield self._event("disconnected", f"cannot connect to cTrader: {exc}")
                return
            rejected = None
            sides: dict[int, dict[str, float]] = {}  # per symbol: the last known bid and ask
            try:
                yield self._event("connected", f"cTrader {self._environment} account {account}")
                await conn.request(
                    m.ProtoOASubscribeSpotsReq(
                        ctidTraderAccountId=account, symbolId=list(by_id), subscribeToSpotTimestamp=True
                    ),
                    m.ProtoOASubscribeSpotsRes,
                )
                async with contextlib.aclosing(conn.events()) as events:
                    async for event in events:
                        if isinstance(
                            event, m.ProtoOAAccountDisconnectEvent | m.ProtoOAClientDisconnectEvent
                        ):
                            # a new session must be authorised: end the stream, the runtime restarts it
                            yield self._event("disconnected", type(event).__name__)
                            return
                        if isinstance(event, m.ProtoOAAccountsTokenInvalidatedEvent):
                            rejected = token.access_token
                            break
                        if isinstance(event, m.ProtoOASpotEvent) and event.symbolId in by_id:
                            key, digits = by_id[event.symbolId]
                            seen = sides.setdefault(event.symbolId, {})
                            if event.HasField("bid"):
                                seen["bid"] = codec.price(event.bid, digits)
                            if event.HasField("ask"):
                                seen["ask"] = codec.price(event.ask, digits)
                            if len(seen) == 2:
                                yield self._tick(key, digits, seen, event)
                    else:
                        yield self._event("disconnected", "cTrader connection closed")
                        return
            except AdapterError as exc:
                yield self._event("disconnected", f"cTrader connection failed: {exc}")
                return
            finally:
                await conn.close()

    def _tick(self, key: str, digits: int, seen: dict[str, float], event: m.ProtoOASpotEvent) -> Tick:
        received = self._clock.now()
        return Tick(
            key,
            from_epoch_ms(event.timestamp) if event.HasField("timestamp") else received,
            received,
            round((seen["bid"] + seen["ask"]) / 2, digits),
            1,
            None,
            None,
            None,
        )

    async def aclose(self) -> None:
        async with self._conn_lock:
            await self._drop_connection()
        if self._owns_http:
            await self._http.aclose()

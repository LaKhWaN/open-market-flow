import asyncio
import contextlib
import logging
import socket
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import AdapterError, AuthStatus, ConnectionEvent, FeedEvent
from omf.adapters.ctrader.adapter import CTraderAdapter
from omf.adapters.ctrader.auth import TOKEN_URL
from omf.adapters.ctrader.connection import ALLOWED_REQUESTS
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from omf.adapters.ctrader.tokens import CTraderTokenStore
from omf.market_calendar.clock import ManualClock
from omf.models import Instrument, Tick
from omf.timeutil import FX, at, set_market_tz
from tests.adapters.ctrader.fake_server import FakeCTrader
from tests.adapters.ctrader.harness import ACCESS, NOW, REFRESH, build_adapter

WAIT = 2.0
EUR = "FX|EURUSD"
SUBSCRIBE = m.ProtoOASubscribeSpotsReq().payloadType
APP_AUTH = m.ProtoOAApplicationAuthReq().payloadType
SECRETS = ("client-secret-xyz", "new-access", "new-refresh", ACCESS, REFRESH)


@pytest.fixture
async def server() -> AsyncIterator[FakeCTrader]:
    async with FakeCTrader(client_id="id", client_secret="client-secret-xyz") as fake:
        yield fake


@pytest.fixture
def clock() -> ManualClock:
    set_market_tz(FX)  # conftest resets it after each test
    return ManualClock(NOW)


@pytest.fixture
async def adapter_and_server(
    server: FakeCTrader, clock: ManualClock, tmp_path: Path
) -> AsyncIterator[Callable[..., tuple[CTraderAdapter, FakeCTrader]]]:
    built: list[CTraderAdapter] = []

    def make(
        *,
        symbols: list[str] | None = None,
        server_symbols: dict[int, tuple[str, int]] | None = None,
        **kw: object,
    ) -> tuple[CTraderAdapter, FakeCTrader]:
        for symbol_id, (name, digits) in (server_symbols or {1: ("EURUSD", 5)}).items():
            server.add_symbol(symbol_id, name, digits, f"{name} description")
        adapter, _ = build_adapter(server, tmp_path, clock, symbols=symbols or ["EURUSD"], **kw)  # type: ignore[arg-type]
        built.append(adapter)
        return adapter, server

    yield make
    for adapter in built:
        await adapter.aclose()


def _store(tmp_path: Path) -> CTraderTokenStore:
    return CTraderTokenStore(tmp_path / "ctrader_tokens.json")


def _token_ok(**over: object) -> httpx.Response:
    body = {"accessToken": "new-access", "refreshToken": "new-refresh", "expiresIn": 2628000, **over}
    return httpx.Response(200, json=body)


def _ms(*args: int) -> int:
    return int(datetime(*args, tzinfo=UTC).timestamp() * 1000)


class Feed:
    """Pumps a stream into a queue from a background task, so a test can interleave pushes and reads."""

    _END = object()

    def __init__(self, stream: AsyncIterator[FeedEvent]) -> None:
        self._stream = stream
        self._queue: asyncio.Queue[object] = asyncio.Queue()
        self._task = asyncio.create_task(self._pump())

    async def _pump(self) -> None:
        try:
            async for event in self._stream:
                self._queue.put_nowait(event)
        finally:
            self._queue.put_nowait(self._END)

    async def next(self) -> FeedEvent:
        async with asyncio.timeout(WAIT):
            item = await self._queue.get()
        assert item is not self._END, "the stream ended"
        return item  # type: ignore[return-value]

    async def ended(self) -> bool:
        async with asyncio.timeout(WAIT):
            return await self._queue.get() is self._END

    async def close(self) -> None:
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        aclose = getattr(self._stream, "aclose", None)
        if aclose is not None:
            await aclose()


@contextlib.asynccontextmanager
async def streaming(adapter: CTraderAdapter, server: FakeCTrader, keys: list[str]) -> AsyncIterator[Feed]:
    feed = Feed(adapter.stream(keys))
    try:
        yield feed
    finally:
        await feed.close()


async def subscribed(server: FakeCTrader, times: int = 1) -> None:
    async with asyncio.timeout(WAIT):
        while server.received.count(SUBSCRIBE) < times:
            await asyncio.sleep(0.005)


# -- auth ---------------------------------------------------------------------------------------


async def test_no_token_means_log_in(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(expires_in=None)
    assert await adapter.ensure_auth() == AuthStatus(False, "none", None, "Log in with cTrader in Settings")
    assert server.received == []


async def test_auth_picks_the_first_account_of_the_environment_and_stores_it(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server()
    server.accounts = [
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=5, isLive=True),
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=6, isLive=False),
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=7, isLive=False),
    ]
    status = await adapter.ensure_auth()
    assert status.ok and status.method == "access_token"
    assert status.message == "cTrader demo account 6"
    assert status.expires_at == NOW + timedelta(days=10)
    stored = _store(tmp_path).load()
    assert stored is not None and stored.account_id == 6


async def test_live_environment_picks_a_live_account(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(environment="live")
    server.accounts = [
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=6, isLive=False),
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=5, isLive=True),
    ]
    assert (await adapter.ensure_auth()).message == "cTrader live account 5"


async def test_a_stored_account_wins(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(account_id=7)
    server.accounts = [
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=6, isLive=False),
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=7, isLive=False),
    ]
    assert (await adapter.ensure_auth()).message == "cTrader demo account 7"


async def test_no_account_for_the_environment_is_a_failed_status(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(environment="live")
    server.accounts = [mm.ProtoOACtidTraderAccount(ctidTraderAccountId=6, isLive=False)]
    status = await adapter.ensure_auth()
    assert not status.ok and "live" in status.message


async def test_ensure_auth_reuses_the_connection_and_reconnects_after_a_drop(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    assert (await adapter.ensure_auth()).ok and (await adapter.ensure_auth()).ok
    assert server.received.count(APP_AUTH) == 1
    await server.drop()
    async with asyncio.timeout(WAIT):
        while adapter._conn is not None and adapter._conn.connected:
            await asyncio.sleep(0.005)
    assert (await adapter.ensure_auth()).ok
    assert server.received.count(APP_AUTH) == 2


async def _wait_dead(adapter: CTraderAdapter) -> None:
    async with asyncio.timeout(WAIT):
        while adapter._conn is not None and adapter._conn.connected:
            await asyncio.sleep(0.005)


@pytest.mark.parametrize("push", ["push_account_disconnect", "push_client_disconnect"])
async def test_a_disconnect_push_on_the_shared_connection_means_a_transparent_reconnect(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], push: str
) -> None:
    adapter, server = adapter_and_server()
    assert (await adapter.ensure_auth()).ok
    await getattr(server, push)()
    await _wait_dead(adapter)
    assert [i.symbol for i in await adapter.get_instruments()] == ["EURUSD"]
    assert server.received.count(APP_AUTH) == 2


@respx.mock
async def test_ensure_auth_fails_once_a_failed_refresh_ended_the_session(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(account_id=1)
    respx.get(TOKEN_URL).mock(return_value=httpx.Response(400, json={"errorCode": "ACCESS_DENIED"}))
    assert (await adapter.ensure_auth()).ok  # the shared connection is open
    async with streaming(adapter, server, [EUR]) as feed:
        await feed.next()
        await subscribed(server)
        server.access_tokens = set()  # revoked: the old pair is dead
        await server.invalidate_token()
        assert [(await feed.next()).state, (await feed.next()).state] == ["reconnecting", "disconnected"]  # type: ignore[attr-defined]
    await _wait_dead(adapter)
    status = await adapter.ensure_auth()
    assert not status.ok and "log in again" in status.message
    assert all(secret not in status.message for secret in SECRETS)


async def test_a_stored_account_of_the_wrong_environment_is_ignored(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server(account_id=5)  # environment is demo
    server.accounts = [
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=5, isLive=True),
        mm.ProtoOACtidTraderAccount(ctidTraderAccountId=6, isLive=False),
    ]
    assert (await adapter.ensure_auth()).message == "cTrader demo account 6"
    stored = _store(tmp_path).load()
    assert stored is not None and stored.account_id == 6


async def test_a_rejected_token_is_a_failed_status_without_secrets(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    adapter, server = adapter_and_server()
    server.access_tokens = {"something-else"}
    status = await adapter.ensure_auth()
    assert not status.ok and "CH_ACCESS_TOKEN_INVALID" in status.message
    for secret in (ACCESS, REFRESH, "client-secret-xyz"):
        assert secret not in status.message
    assert ACCESS not in caplog.text and REFRESH not in caplog.text


async def test_only_read_only_requests_are_ever_sent(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    await adapter.ensure_auth()
    await adapter.get_instruments()
    await adapter.get_intraday_history(EUR)
    assert server.received and set(server.received) <= ALLOWED_REQUESTS


# -- token refresh ------------------------------------------------------------------------------


@respx.mock
async def test_expired_token_is_refreshed_before_connect(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server(expires_in=timedelta(hours=1), account_id=1)
    server.access_tokens = {"new-access"}
    route = respx.get(TOKEN_URL).mock(return_value=_token_ok())
    status = await adapter.ensure_auth()
    assert status.ok
    q = route.calls.last.request.url.params
    assert q["grant_type"] == "refresh_token" and q["refresh_token"] == REFRESH
    stored = _store(tmp_path).load()
    assert stored is not None and stored.access_token.get_secret_value() == "new-access"
    assert stored.refresh_token.get_secret_value() == "new-refresh" and stored.account_id == 1
    assert status.expires_at == NOW + timedelta(seconds=2628000)


@respx.mock
@pytest.mark.parametrize(
    ("expires_in", "refreshed"), [(timedelta(hours=23), True), (timedelta(hours=25), False)]
)
async def test_refresh_happens_within_a_day_of_expiry(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
    expires_in: timedelta,
    refreshed: bool,
) -> None:
    adapter, server = adapter_and_server(expires_in=expires_in)
    server.access_tokens = {"new-access", ACCESS}
    route = respx.get(TOKEN_URL).mock(return_value=_token_ok())
    await adapter.ensure_auth()
    assert route.called is refreshed


@respx.mock
async def test_concurrent_callers_refresh_once(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, _ = adapter_and_server(expires_in=timedelta(hours=1))
    entered, gate = asyncio.Event(), asyncio.Event()

    async def slow(_: httpx.Request) -> httpx.Response:
        entered.set()
        await gate.wait()  # hold the first refresh open while the second caller arrives
        return _token_ok()

    route = respx.get(TOKEN_URL).mock(side_effect=slow)
    first = asyncio.create_task(adapter._token())
    second = asyncio.create_task(adapter._token())
    await asyncio.wait_for(entered.wait(), WAIT)
    await asyncio.sleep(0.02)  # the second caller is now queued on the lock
    gate.set()
    tokens = await asyncio.wait_for(asyncio.gather(first, second), WAIT)
    assert route.call_count == 1
    assert all(t is not None and t.access_token.get_secret_value() == "new-access" for t in tokens)


@respx.mock
async def test_new_tokens_are_saved_even_if_the_connection_then_fails(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server(expires_in=timedelta(hours=1))
    server.access_tokens = set()  # the connection step will fail after the refresh succeeded
    respx.get(TOKEN_URL).mock(return_value=_token_ok())
    assert not (await adapter.ensure_auth()).ok
    stored = _store(tmp_path).load()
    assert stored is not None and stored.refresh_token.get_secret_value() == "new-refresh"


@respx.mock
async def test_a_failed_refresh_is_a_failed_status_without_secrets(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, _ = adapter_and_server(expires_in=timedelta(hours=1))
    respx.get(TOKEN_URL).mock(return_value=httpx.Response(400, json={"errorCode": "ACCESS_DENIED"}))
    status = await adapter.ensure_auth()
    assert not status.ok and "ACCESS_DENIED" in status.message
    assert all(s not in status.message for s in SECRETS)
    stored = _store(tmp_path).load()
    assert stored is not None and stored.access_token.get_secret_value() == ACCESS  # untouched


# -- instruments --------------------------------------------------------------------------------


async def test_instruments_match_exact_names_only(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(
        symbols=["EURUSD", "GBPUSD"], server_symbols={1: ("EURUSD", 5), 2: ("GBPUSD.r", 5)}
    )
    await adapter.ensure_auth()
    assert [i.instrument_key for i in await adapter.get_instruments()] == ["FX|EURUSD"]


async def test_instrument_fields_come_from_the_symbol_details(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, _ = adapter_and_server(
        symbols=["USDJPY", "EURUSD"], server_symbols={1: ("EURUSD", 5), 2: ("USDJPY", 3)}
    )
    instruments = await adapter.get_instruments()
    assert instruments == [  # in the order configured
        Instrument(
            "FX|USDJPY", "USDJPY", "USDJPY", "USDJPY description", "FX", "SPOT", 1, 10**-3, None, None
        ),
        Instrument(
            "FX|EURUSD", "EURUSD", "EURUSD", "EURUSD description", "FX", "SPOT", 1, 10**-5, None, None
        ),
    ]


async def test_a_missing_description_falls_back_to_the_name(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(server_symbols={})
    server.add_symbol(1, "EURUSD", 5)
    assert [i.name for i in await adapter.get_instruments()] == ["EURUSD"]


async def test_instruments_without_a_login_raise(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, _ = adapter_and_server(expires_in=None)
    with pytest.raises(AdapterError, match="log in"):
        await adapter.get_instruments()


# -- history ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("monday", "open_hour_utc"),
    [
        (date(2026, 10, 19), 21),  # New York on summer time: 17:00 NY is 21:00 UTC
        (date(2026, 11, 16), 22),  # New York on winter time: 17:00 NY is 22:00 UTC
    ],
)
async def test_daily_bars_are_stamped_at_market_midnight_and_weekends_dropped(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], monday: date, open_hour_utc: int
) -> None:
    adapter, server = adapter_and_server()
    # D1 bars open at 17:00 New York, which is 00:00 FX of the next calendar day.
    for back_days, price in ((4, 1.10), (3, 1.11), (2, 1.12), (1, 1.13), (0, 1.14)):
        opened = monday - timedelta(days=back_days)
        server.add_bar(
            1,
            mm.D1,
            _ms(opened.year, opened.month, opened.day, open_hour_utc),
            price,
            price + 0.01,
            price - 0.01,
            price,
        )
    # open Thu 17:00 NY -> FX Fri; Fri -> FX Sat (dropped); Sat -> FX Sun (dropped); Sun -> FX Mon; Mon -> FX Tue
    friday, tuesday = monday - timedelta(days=3), monday + timedelta(days=1)
    candles = await adapter.get_daily_history(EUR, friday, tuesday)
    assert [c.ts for c in candles] == [at(friday, time(0)), at(monday, time(0)), at(tuesday, time(0))]
    assert [c.ts.date().weekday() for c in candles] == [4, 0, 1]
    assert [c.interval for c in candles] == ["1d"] * 3
    assert [c.close for c in candles] == [1.10, 1.13, 1.14]
    assert candles[1].open == 1.13 and candles[1].high == 1.14 and candles[1].low == 1.12


async def test_daily_history_respects_the_requested_dates(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    for day in (13, 14, 15, 16):  # open 17:00 NY (21:00 UTC) on Oct 13..16 -> FX Oct 14..17 (Sat dropped)
        server.add_bar(1, mm.D1, _ms(2026, 10, day, 21), 1.1, 1.2, 1.0, 1.1)
    candles = await adapter.get_daily_history(EUR, date(2026, 10, 15), date(2026, 10, 15))
    assert [c.ts for c in candles] == [at(date(2026, 10, 15), time(0))]
    assert await adapter.get_daily_history(EUR, date(2026, 10, 16), date(2026, 10, 15)) == []


async def test_intraday_history_is_todays_finished_minutes(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    # now is Mon 10:00:30 FX = 07:00:30 UTC; 10:00 is still forming
    for minute, hour in ((59, 6), (58, 6), (0, 7)):
        server.add_bar(1, mm.M1, _ms(2026, 10, 19, hour, minute), 1.1, 1.2, 1.0, 1.15, volume=5)
    server.add_bar(1, mm.M1, _ms(2026, 10, 18, 20, 59), 1.1, 1.2, 1.0, 1.15)  # FX Sunday 23:59: yesterday
    candles = await adapter.get_intraday_history(EUR)
    assert [c.ts for c in candles] == [
        at(date(2026, 10, 19), time(9, 58)),
        at(date(2026, 10, 19), time(9, 59)),
    ]
    assert {c.interval for c in candles} == {"1m"} and candles[0].volume == 5


async def test_minute_history_is_one_market_day(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    # FX Friday Oct 16: 00:00 FX = Thu 21:00 UTC; the day ends at Fri 21:00 UTC (exclusive)
    for ms in (
        _ms(2026, 10, 15, 20, 59),  # FX Thursday 23:59
        _ms(2026, 10, 15, 21, 0),  # FX Friday 00:00
        _ms(2026, 10, 16, 20, 59),  # FX Friday 23:59
        _ms(2026, 10, 16, 21, 0),  # FX Saturday 00:00
    ):
        server.add_bar(1, mm.M1, ms, 1.1, 1.2, 1.0, 1.15)
    candles = await adapter.get_minute_history(EUR, date(2026, 10, 16))
    assert [c.ts for c in candles] == [at(date(2026, 10, 16), time(0)), at(date(2026, 10, 16), time(23, 59))]


async def test_history_pages_through_has_more(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    server.chunk = 3
    for minute in range(8):
        server.add_bar(1, mm.M1, _ms(2026, 10, 16, 1, minute), 1.1, 1.2, 1.0, 1.15)
    candles = await adapter.get_minute_history(EUR, date(2026, 10, 16))
    assert [c.ts.minute for c in candles] == list(range(8))
    assert server.received.count(m.ProtoOAGetTrendbarsReq().payloadType) == 3


async def test_unknown_keys_raise(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, _ = adapter_and_server()
    day = date(2026, 10, 16)
    for call in (
        adapter.get_intraday_history("FX|NOPE"),
        adapter.get_daily_history("FX|NOPE", day, day),
        adapter.get_minute_history("FX|NOPE", day),
        anext(adapter.stream(["FX|NOPE"])),
    ):
        with pytest.raises(AdapterError, match="unknown"):
            await call


# -- stream -------------------------------------------------------------------------------------


async def test_stream_connects_subscribes_with_timestamps_and_yields_ticks(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], clock: ManualClock
) -> None:
    adapter, server = adapter_and_server()
    async with streaming(adapter, server, [EUR]) as feed:
        event = await feed.next()
        assert isinstance(event, ConnectionEvent) and event.state == "connected" and event.received_ts == NOW
        await subscribed(server)
        await server.push_spot(1, 108543, 108547, _ms(2026, 10, 19, 7, 0))
        assert await feed.next() == Tick(
            EUR,
            exchange_ts=datetime(2026, 10, 19, 7, 0, tzinfo=UTC),
            received_ts=NOW,
            ltp=1.08545,
            ltq=1,
            volume_today=None,
            oi=None,
            prev_close=None,
        )


async def test_spot_with_one_side_uses_last_known_other_side(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    async with streaming(adapter, server, [EUR]) as feed:
        await feed.next()
        await subscribed(server)
        await server.push_spot(1, 108540, None, 1)  # only a bid: no mid price yet
        await server.push_spot(1, 108543, 108547, 2)
        await server.push_spot(1, 108551, None, 3)  # only a bid: the last ask stands
        await server.push_spot(1, None, 108555, 4)  # only an ask: the last bid stands
        ticks = [await feed.next() for _ in range(3)]
        assert [t.ltp for t in ticks if isinstance(t, Tick)] == [1.08545, 1.08549, 1.08553]


async def test_ltp_is_rounded_to_the_symbol_digits(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(server_symbols={1: ("USDJPY", 3)}, symbols=["USDJPY"])
    async with streaming(adapter, server, ["FX|USDJPY"]) as feed:
        await feed.next()
        await subscribed(server)
        await server.push_spot(1, 15000001, 15000004, 1)  # 150.00001 / 150.00004 -> mid 150.000025
        tick = await feed.next()
        assert isinstance(tick, Tick) and tick.ltp == 150.0


async def test_only_requested_symbols_are_subscribed_and_ticked(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(
        symbols=["EURUSD", "GBPUSD"], server_symbols={1: ("EURUSD", 5), 2: ("GBPUSD", 5)}
    )
    async with streaming(adapter, server, ["FX|GBPUSD"]) as feed:
        await feed.next()
        await subscribed(server)
        await server.push_spot(1, 108543, 108547, 1)  # not subscribed: never delivered
        await server.push_spot(2, 126000, 126010, 2)
        tick = await feed.next()
        assert isinstance(tick, Tick) and tick.instrument_key == "FX|GBPUSD" and tick.ltp == 1.26005


@respx.mock
async def test_token_invalidated_event_triggers_refresh_and_reconnect(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server(account_id=1)
    route = respx.get(TOKEN_URL).mock(return_value=_token_ok())
    async with streaming(adapter, server, [EUR]) as feed:
        await feed.next()
        await subscribed(server)
        await server.push_spot(1, 108543, 108547, 1)
        assert isinstance(await feed.next(), Tick)

        server.access_tokens = {"new-access"}  # the old pair is dead from now on
        await server.invalidate_token()
        states = [await feed.next(), await feed.next()]
        assert [e.state for e in states if isinstance(e, ConnectionEvent)] == ["reconnecting", "connected"]
        assert route.call_count == 1 and route.calls.last.request.url.params["grant_type"] == "refresh_token"
        stored = _store(tmp_path).load()
        assert stored is not None and stored.access_token.get_secret_value() == "new-access"

        await subscribed(server, 2)  # resubscribed on the new connection
        await server.push_spot(1, 108561, None, 2)  # a stale ask carried over would make a tick here
        await server.push_spot(1, None, 108565, 3)
        tick = await feed.next()
        assert isinstance(tick, Tick) and tick.ltp == 1.08563


@respx.mock
async def test_failed_refresh_after_invalidation_ends_the_stream(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server(account_id=1)
    respx.get(TOKEN_URL).mock(return_value=httpx.Response(400, json={"errorCode": "ACCESS_DENIED"}))
    async with streaming(adapter, server, [EUR]) as feed:
        await feed.next()
        await subscribed(server)
        await server.invalidate_token()
        reconnecting = await feed.next()
        assert isinstance(reconnecting, ConnectionEvent) and reconnecting.state == "reconnecting"
        gone = await feed.next()
        assert isinstance(gone, ConnectionEvent)
        assert (gone.state, gone.detail) == ("disconnected", "token invalid: log in again")
        assert await feed.ended()


async def test_stream_without_a_login_raises(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, _ = adapter_and_server(expires_in=None)
    with pytest.raises(AdapterError, match="log in"):
        await anext(adapter.stream([EUR]))


async def test_a_dropped_socket_ends_the_stream_with_a_disconnect(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server()
    async with streaming(adapter, server, [EUR]) as feed:
        await feed.next()
        await subscribed(server)
        await server.drop()
        gone = await feed.next()
        assert isinstance(gone, ConnectionEvent) and gone.state == "disconnected"
        assert await feed.ended()


async def test_aclose_is_idempotent(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, _ = adapter_and_server()
    await adapter.ensure_auth()
    await adapter.aclose()
    await adapter.aclose()


def _closed_port_url() -> str:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return f"ws://127.0.0.1:{probe.getsockname()[1]}"


async def test_unreachable_server_is_a_failed_status_like_a_rejected_token(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, _ = adapter_and_server()
    adapter._url = _closed_port_url()
    status = await adapter.ensure_auth()
    assert not status.ok and "CONNECT_FAILED" in status.message and "127.0.0.1" not in status.message
    with pytest.raises(AdapterError, match="CONNECT_FAILED"):
        await adapter.get_instruments()


@pytest.mark.parametrize("push", ["push_account_disconnect", "push_client_disconnect"])
async def test_a_server_side_disconnect_event_ends_the_stream_and_a_new_stream_recovers(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], push: str
) -> None:
    adapter, server = adapter_and_server()
    async with streaming(adapter, server, [EUR]) as feed:
        await feed.next()
        await subscribed(server)
        await getattr(server, push)()
        gone = await feed.next()
        assert isinstance(gone, ConnectionEvent) and gone.state == "disconnected"
        assert gone.detail == (
            "ProtoOAAccountDisconnectEvent" if "account" in push else "ProtoOAClientDisconnectEvent"
        )
        assert await feed.ended()
    async with streaming(
        adapter, server, [EUR]
    ) as again:  # the runtime calls stream() again after a back-off
        connected = await again.next()
        assert isinstance(connected, ConnectionEvent) and connected.state == "connected"
        await subscribed(server, 2)
        await server.push_spot(1, 108543, 108547, 1)
        tick = await again.next()
        assert isinstance(tick, Tick) and tick.ltp == 1.08545


# -- config wiring ------------------------------------------------------------------------------


async def test_missing_client_credentials_are_a_failed_status_not_a_crash(tmp_path: Path) -> None:
    adapter = CTraderAdapter(
        client_id="",
        client_secret=SecretStr(""),
        store=_store(tmp_path),
        clock=ManualClock(NOW),
        environment="demo",
        symbols=["EURUSD"],
    )
    assert await adapter.ensure_auth() == AuthStatus(
        False, "none", None, "Set CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET in .env"
    )
    await adapter.aclose()


@respx.mock
async def test_refreshed_tokens_are_handed_to_the_on_new_token_hook(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]],
) -> None:
    adapter, server = adapter_and_server(expires_in=timedelta(hours=1), account_id=1)
    server.access_tokens = {"new-access"}
    respx.get(TOKEN_URL).mock(return_value=_token_ok())
    seen: list[str] = []
    adapter.on_new_token = lambda token: seen.extend(
        [token.access_token.get_secret_value(), token.refresh_token.get_secret_value()]
    )
    await adapter.ensure_auth()
    assert seen == ["new-access", "new-refresh"]


@respx.mock
async def test_a_cancelled_caller_does_not_lose_a_refreshed_pair(
    adapter_and_server: Callable[..., tuple[CTraderAdapter, FakeCTrader]], tmp_path: Path
) -> None:
    adapter, server = adapter_and_server(expires_in=timedelta(hours=1), account_id=1)
    server.access_tokens = {"new-access"}
    started, gate = asyncio.Event(), asyncio.Event()

    async def slow_token(_: httpx.Request) -> httpx.Response:
        started.set()
        await gate.wait()
        return _token_ok()

    route = respx.get(TOKEN_URL).mock(side_effect=slow_token)
    caller = asyncio.create_task(adapter.ensure_auth())
    await started.wait()
    caller.cancel()  # e.g. the /status timeout, while the old pair is already dead at Spotware
    with pytest.raises(asyncio.CancelledError):
        await caller
    gate.set()
    async with (
        asyncio.timeout(5),
        adapter._refresh_lock,
    ):  # the lock is held until the refresh and save finish
        pass
    stored = _store(tmp_path).load()
    assert stored is not None and stored.access_token.get_secret_value() == "new-access"
    assert stored.refresh_token.get_secret_value() == "new-refresh"
    assert (await adapter.ensure_auth()).ok
    assert route.call_count == 1

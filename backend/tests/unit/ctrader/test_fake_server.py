"""The fake cTrader server itself: protocol order, unsupported requests, targeted spots, and its data handlers."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from omf.adapters.ctrader.connection import CTraderConnection, CTraderError
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from tests.adapters.ctrader.fake_server import FakeCTrader

WAIT = 2.0
M1, D1 = mm.M1, mm.D1
MINUTE_MS = 60_000


@pytest.fixture
async def server() -> AsyncIterator[FakeCTrader]:
    async with FakeCTrader(client_id="id", client_secret="s") as fake:
        fake.add_symbol(1, "EURUSD", 5, "Euro vs US Dollar")
        fake.add_symbol(2, "GBPUSD", 5)
        yield fake


async def _open(server: FakeCTrader, *, app: bool = True, account: bool = True) -> CTraderConnection:
    conn = CTraderConnection(server.url)
    await conn.open()
    if app:
        await conn.request(
            m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s"), m.ProtoOAApplicationAuthRes
        )
    if account:
        await conn.request(
            m.ProtoOAAccountAuthReq(ctidTraderAccountId=1, accessToken="token"), m.ProtoOAAccountAuthRes
        )
    return conn


async def _code(conn: CTraderConnection, message: object, response: type) -> str:
    with pytest.raises(CTraderError) as err:
        await conn.request(message, response)  # type: ignore[arg-type]
    return err.value.code


async def test_unsupported_requests_get_an_error_reply_not_silence(server: FakeCTrader) -> None:
    conn = await _open(server)
    try:
        code = await _code(conn, m.ProtoOAAssetListReq(ctidTraderAccountId=1), m.ProtoOAAssetListRes)
        assert code == "UNSUPPORTED_BY_FAKE"
    finally:
        await conn.close()


async def test_account_requests_need_application_auth_first(server: FakeCTrader) -> None:
    conn = await _open(server, app=False, account=False)
    try:
        assert (
            await _code(
                conn,
                m.ProtoOAGetAccountListByAccessTokenReq(accessToken="token"),
                m.ProtoOAGetAccountListByAccessTokenRes,
            )
            == "CH_CLIENT_NOT_AUTHENTICATED"
        )
        assert (
            await _code(
                conn,
                m.ProtoOAAccountAuthReq(ctidTraderAccountId=1, accessToken="token"),
                m.ProtoOAAccountAuthRes,
            )
            == "CH_CLIENT_NOT_AUTHENTICATED"
        )
    finally:
        await conn.close()


async def test_market_data_needs_account_auth_first(server: FakeCTrader) -> None:
    conn = await _open(server, account=False)
    try:
        for message, response in (
            (m.ProtoOASymbolsListReq(ctidTraderAccountId=1), m.ProtoOASymbolsListRes),
            (m.ProtoOASymbolByIdReq(ctidTraderAccountId=1, symbolId=[1]), m.ProtoOASymbolByIdRes),
            (
                m.ProtoOAGetTrendbarsReq(
                    ctidTraderAccountId=1, period=M1, symbolId=1, fromTimestamp=0, toTimestamp=1
                ),
                m.ProtoOAGetTrendbarsRes,
            ),
            (m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=1, symbolId=[1]), m.ProtoOASubscribeSpotsRes),
        ):
            assert await _code(conn, message, response) == "ACCOUNT_NOT_AUTHORIZED"
    finally:
        await conn.close()


async def test_push_spot_reaches_only_clients_subscribed_to_that_symbol(server: FakeCTrader) -> None:
    eur, gbp, none = await _open(server), await _open(server), await _open(server)
    try:
        await eur.request(
            m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=1, symbolId=[1]), m.ProtoOASubscribeSpotsRes
        )
        await gbp.request(
            m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=1, symbolId=[2]), m.ProtoOASubscribeSpotsRes
        )
        await server.push_spot(1, 108543, 108547, 1_700_000_000_000)
        event = await asyncio.wait_for(anext(eur.events()), WAIT)
        assert isinstance(event, m.ProtoOASpotEvent) and event.symbolId == 1
        for other in (gbp, none):
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(anext(other.events()), 0.1)
    finally:
        for conn in (eur, gbp, none):
            await conn.close()


async def test_spot_timestamp_only_when_requested(server: FakeCTrader) -> None:
    conn = await _open(server)
    try:
        await conn.request(
            m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=1, symbolId=[1]), m.ProtoOASubscribeSpotsRes
        )
        await server.push_spot(1, 1, 2, 3)
        plain = await asyncio.wait_for(anext(conn.events()), WAIT)
        await conn.request(
            m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=1, symbolId=[1], subscribeToSpotTimestamp=True),
            m.ProtoOASubscribeSpotsRes,
        )
        await server.push_spot(1, 1, 2, 3)
        stamped = await asyncio.wait_for(anext(conn.events()), WAIT)
        assert isinstance(plain, m.ProtoOASpotEvent) and not plain.HasField("timestamp")
        assert isinstance(stamped, m.ProtoOASpotEvent) and stamped.timestamp == 3
    finally:
        await conn.close()


async def test_symbols_list_returns_the_light_symbols(server: FakeCTrader) -> None:
    conn = await _open(server)
    try:
        res = await conn.request(m.ProtoOASymbolsListReq(ctidTraderAccountId=1), m.ProtoOASymbolsListRes)
        assert [(s.symbolId, s.symbolName, s.description) for s in res.symbol] == [
            (1, "EURUSD", "Euro vs US Dollar"),
            (2, "GBPUSD", ""),
        ]
    finally:
        await conn.close()


async def test_symbol_by_id_returns_only_known_requested_ids(server: FakeCTrader) -> None:
    conn = await _open(server)
    try:
        res = await conn.request(
            m.ProtoOASymbolByIdReq(ctidTraderAccountId=1, symbolId=[2, 99]), m.ProtoOASymbolByIdRes
        )
        assert [(s.symbolId, s.digits) for s in res.symbol] == [(2, 5)]
    finally:
        await conn.close()


async def _bars(conn: CTraderConnection, **req: int) -> m.ProtoOAGetTrendbarsRes:
    return await conn.request(
        m.ProtoOAGetTrendbarsReq(ctidTraderAccountId=1, **req), m.ProtoOAGetTrendbarsRes
    )


def _minutes(res: m.ProtoOAGetTrendbarsRes) -> list[int]:
    return [b.utcTimestampInMinutes for b in res.trendbar]


async def test_trendbars_honour_period_range_count_and_has_more(server: FakeCTrader) -> None:
    for i in range(10):
        server.add_bar(1, M1, i * MINUTE_MS, 1.1, 1.2, 1.0, 1.15)
    server.add_bar(1, D1, 0, 1.1, 1.2, 1.0, 1.15)
    server.add_bar(2, M1, 0, 1.1, 1.2, 1.0, 1.15)
    conn = await _open(server)
    try:
        everything = await _bars(conn, period=M1, symbolId=1, fromTimestamp=0, toTimestamp=10 * MINUTE_MS)
        assert _minutes(everything) == list(range(10)) and not everything.hasMore
        assert everything.period == M1 and everything.symbolId == 1

        window = await _bars(
            conn, period=M1, symbolId=1, fromTimestamp=2 * MINUTE_MS, toTimestamp=4 * MINUTE_MS
        )
        assert _minutes(window) == [2, 3, 4]  # both ends inclusive

        latest = await _bars(
            conn, period=M1, symbolId=1, fromTimestamp=0, toTimestamp=10 * MINUTE_MS, count=3
        )
        assert _minutes(latest) == [7, 8, 9]  # `count` counts back from toTimestamp

        assert len((await _bars(conn, period=D1, symbolId=1, fromTimestamp=0, toTimestamp=1)).trendbar) == 1
        assert (await _bars(conn, period=D1, symbolId=2, fromTimestamp=0, toTimestamp=1)).trendbar == []

        server.chunk = 4
        first = await _bars(conn, period=M1, symbolId=1, fromTimestamp=0, toTimestamp=10 * MINUTE_MS)
        assert _minutes(first) == [6, 7, 8, 9] and first.hasMore  # the newest chunk, then more
        rest = await _bars(conn, period=M1, symbolId=1, fromTimestamp=0, toTimestamp=6 * MINUTE_MS - 1)
        assert _minutes(rest) == [2, 3, 4, 5] and rest.hasMore
    finally:
        await conn.close()

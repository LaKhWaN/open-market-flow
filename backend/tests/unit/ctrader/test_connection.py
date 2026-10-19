import asyncio
import logging
import socket
from collections.abc import AsyncIterator

import pytest

from omf.adapters.ctrader.connection import CTraderConnection, CTraderError
from omf.adapters.ctrader.proto import OpenApiCommonMessages_pb2 as cm
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from tests.adapters.ctrader.fake_server import FakeCTrader

WAIT = 2.0
HEARTBEAT = cm.ProtoHeartbeatEvent().payloadType


@pytest.fixture
async def server() -> AsyncIterator[FakeCTrader]:
    async with FakeCTrader(client_id="id", client_secret="s") as fake:
        yield fake


async def _app_auth(conn: CTraderConnection) -> None:
    await conn.request(
        m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s"), m.ProtoOAApplicationAuthRes
    )


async def test_requests_match_responses_and_errors_raise(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _app_auth(conn)
        with pytest.raises(CTraderError) as err:
            await conn.request(
                m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="wrong"), m.ProtoOAApplicationAuthRes
            )
        assert err.value.code == "CH_CLIENT_AUTH_FAILURE"
    finally:
        await conn.close()


async def test_concurrent_requests_each_get_their_own_response(server: FakeCTrader) -> None:
    server.accounts = [mm.ProtoOACtidTraderAccount(ctidTraderAccountId=7, isLive=False)]
    server.access_tokens = {"tok"}
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _app_auth(conn)
        results = await asyncio.wait_for(
            asyncio.gather(
                conn.request(
                    m.ProtoOAGetAccountListByAccessTokenReq(accessToken="tok"),
                    m.ProtoOAGetAccountListByAccessTokenRes,
                ),
                conn.request(
                    m.ProtoOAAccountAuthReq(ctidTraderAccountId=7, accessToken="tok"), m.ProtoOAAccountAuthRes
                ),
            ),
            WAIT,
        )
        assert results[0].ctidTraderAccount[0].ctidTraderAccountId == 7
        assert results[1].ctidTraderAccountId == 7
    finally:
        await conn.close()


async def _subscribe(conn: CTraderConnection, server: FakeCTrader) -> None:
    """Spots reach only subscribed clients, and subscribing needs an authorised account."""
    await _app_auth(conn)
    await conn.request(
        m.ProtoOAAccountAuthReq(ctidTraderAccountId=1, accessToken="token"), m.ProtoOAAccountAuthRes
    )
    await conn.request(
        m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=1, symbolId=[1]), m.ProtoOASubscribeSpotsRes
    )


async def test_spot_events_arrive_on_the_event_stream(server: FakeCTrader) -> None:
    server.accounts = [mm.ProtoOACtidTraderAccount(ctidTraderAccountId=7, isLive=False)]
    server.access_tokens = {"tok"}
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _app_auth(conn)
        await conn.request(
            m.ProtoOAAccountAuthReq(ctidTraderAccountId=7, accessToken="tok"), m.ProtoOAAccountAuthRes
        )
        await conn.request(
            m.ProtoOASubscribeSpotsReq(ctidTraderAccountId=7, symbolId=[1], subscribeToSpotTimestamp=True),
            m.ProtoOASubscribeSpotsRes,
        )
        await server.push_spot(1, 108543, 108547, 1_700_000_000_000)
        event = await asyncio.wait_for(anext(conn.events()), WAIT)
        assert isinstance(event, m.ProtoOASpotEvent)
        assert (event.symbolId, event.bid, event.ask, event.timestamp) == (
            1,
            108543,
            108547,
            1_700_000_000_000,
        )
    finally:
        await conn.close()


async def test_token_invalidation_is_an_event(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _app_auth(conn)
        await server.invalidate_token()
        event = await asyncio.wait_for(anext(conn.events()), WAIT)
        assert isinstance(event, m.ProtoOAAccountsTokenInvalidatedEvent)
    finally:
        await conn.close()


async def test_unknown_payload_types_are_ignored(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _subscribe(conn, server)
        await server.push_frame(cm.ProtoMessage(payloadType=9999, payload=b"x").SerializeToString())
        await server.push_spot(1, 1, 2, 3)
        event = await asyncio.wait_for(anext(conn.events()), WAIT)
        assert isinstance(event, m.ProtoOASpotEvent)
    finally:
        await conn.close()


async def test_undecodable_frames_are_skipped(server: FakeCTrader, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="omf.adapters.ctrader.connection")
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _subscribe(conn, server)
        await server.push_frame(b"\xff\xff\xff")  # not even a ProtoMessage envelope
        # a known payload type whose body is garbage
        garbage = cm.ProtoMessage(payloadType=m.ProtoOASpotEvent().payloadType, payload=b"\xff\xff\xff")
        await server.push_frame(garbage.SerializeToString())
        await server.push_spot(1, 1, 2, 3)
        event = await asyncio.wait_for(anext(conn.events()), WAIT)  # the reader survived both
        assert isinstance(event, m.ProtoOASpotEvent)
        assert sum("undecodable" in r.getMessage() for r in caplog.records) == 2
    finally:
        await conn.close()


async def test_heartbeats_are_sent_while_idle(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url, heartbeat_seconds=0.02)
    await conn.open()
    try:
        async with asyncio.timeout(WAIT):
            while server.received.count(HEARTBEAT) < 2:
                await asyncio.sleep(0.01)
    finally:
        await conn.close()


async def test_incoming_heartbeats_are_not_events(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        await _subscribe(conn, server)
        await server.push(cm.ProtoHeartbeatEvent())
        await server.push_spot(1, 1, 2, 3)
        event = await asyncio.wait_for(anext(conn.events()), WAIT)
        assert isinstance(event, m.ProtoOASpotEvent)
    finally:
        await conn.close()


async def test_disconnect_fails_pending_requests_and_ends_events(server: FakeCTrader) -> None:
    server.mute = True
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        pending = asyncio.create_task(
            conn.request(
                m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s"), m.ProtoOAApplicationAuthRes
            )
        )
        async with asyncio.timeout(WAIT):
            while not server.received:
                await asyncio.sleep(0.01)
        await server.drop()
        with pytest.raises(CTraderError) as err:
            await asyncio.wait_for(pending, WAIT)
        assert err.value.code == "DISCONNECTED"
        assert [e async for e in conn.events()] == []
        with pytest.raises(CTraderError) as again:
            await _app_auth(conn)
        assert again.value.code == "DISCONNECTED"
    finally:
        await conn.close()


async def test_request_times_out(server: FakeCTrader) -> None:
    server.mute = True
    conn = CTraderConnection(server.url, timeout_seconds=0.05)
    await conn.open()
    try:
        with pytest.raises(CTraderError) as err:
            await _app_auth(conn)
        assert err.value.code == "TIMEOUT"
    finally:
        await conn.close()


async def test_trading_messages_are_never_sent(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url)
    await conn.open()
    try:
        with pytest.raises(CTraderError) as err:
            await conn.request(m.ProtoOANewOrderReq(ctidTraderAccountId=7, symbolId=1), m.ProtoOANewOrderReq)
        assert err.value.code == "NOT_ALLOWED"
        await asyncio.sleep(0.05)
        assert server.received == []
    finally:
        await conn.close()


async def test_close_is_idempotent(server: FakeCTrader) -> None:
    conn = CTraderConnection(server.url, heartbeat_seconds=0.01)
    await conn.open()
    await conn.close()
    await conn.close()
    assert [e async for e in conn.events()] == []


class _StubLimiter:
    def __init__(self, name: str, calls: list[str]) -> None:
        self._name = name
        self._calls = calls

    async def acquire(self) -> None:
        self._calls.append(self._name)


async def _limited_request(server: FakeCTrader, *, historical: bool) -> list[str]:
    calls: list[str] = []
    conn = CTraderConnection(server.url)
    conn.limiter = _StubLimiter("general", calls)  # type: ignore[assignment]
    conn.historical_limiter = _StubLimiter("historical", calls)  # type: ignore[assignment]
    await conn.open()
    try:
        await conn.request(
            m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s"),
            m.ProtoOAApplicationAuthRes,
            historical=historical,
        )
    finally:
        await conn.close()
    return calls


async def test_normal_requests_acquire_only_the_general_limiter(server: FakeCTrader) -> None:
    assert await _limited_request(server, historical=False) == ["general"]


async def test_historical_requests_acquire_both_limiters_historical_first(server: FakeCTrader) -> None:
    assert await _limited_request(server, historical=True) == ["historical", "general"]


def test_limiter_windows() -> None:
    conn = CTraderConnection("ws://unused")
    assert conn.limiter.windows == ((50, 1.0),)
    assert conn.historical_limiter.windows == ((5, 1.0),)


async def test_connect_failure_is_a_ctrader_error_without_the_url() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]  # closed again on leaving the block, so nothing listens here
    conn = CTraderConnection(f"ws://127.0.0.1:{port}/secret-path")
    with pytest.raises(CTraderError) as err:
        await conn.open()
    assert err.value.code == "CONNECT_FAILED"
    assert str(port) not in str(err.value) and "secret-path" not in str(err.value)
    assert not conn.connected
    await conn.close()

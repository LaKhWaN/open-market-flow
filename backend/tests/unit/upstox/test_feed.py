import asyncio
import json
from contextlib import aclosing
from datetime import date, time

import pytest

from omf.adapters.base import AdapterError, ConnectionEvent
from omf.adapters.upstox.client import UpstoxAuthError
from omf.adapters.upstox.feed import (
    FEED_AUTHORIZE_PATH,
    MAX_KEYS_PER_CONNECTION,
    UpstoxFeed,
    chunk_keys,
    subscribe_frame,
)
from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb
from omf.market_calendar.clock import ManualClock
from omf.models import Tick
from omf.timeutil import at

NOW = at(date(2026, 1, 5), time(9, 20))


def _tick_bytes(key: str, ltp: float) -> bytes:
    response = pb.FeedResponse()
    market = response.feeds[key].fullFeed.marketFF
    market.ltpc.ltp = ltp
    market.ltpc.ltt = int(NOW.timestamp() * 1000)
    market.vtt = 100
    return response.SerializeToString()


class FakeSocket:
    def __init__(self, messages: list[bytes | str], *, then_block: bool = False) -> None:
        self.messages = list(messages)
        self.then_block = then_block  # True: stay open (idle) after the scripted messages
        self.sent: list[bytes] = []
        self.closed = False

    async def send(self, message: bytes) -> None:
        self.sent.append(message)

    async def recv(self) -> bytes | str:
        if not self.messages:
            if self.then_block:
                await asyncio.Event().wait()  # never set; cancelled when the stream closes
            raise ConnectionError("server closed the connection")
        return self.messages.pop(0)

    async def close(self) -> None:
        self.closed = True


class FakeHttp:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.calls = 0
        self.fail_with = fail_with

    async def get_json(self, path: str) -> dict[str, object]:
        assert path == FEED_AUTHORIZE_PATH
        if self.fail_with is not None:
            raise self.fail_with
        self.calls += 1
        return {"status": "success", "data": {"authorized_redirect_uri": f"wss://feed.example/{self.calls}"}}


class FakeConnector:
    def __init__(self, sockets: list[FakeSocket]) -> None:
        self.sockets = list(sockets)
        self.urls: list[str] = []
        self.opened: list[FakeSocket] = []

    async def __call__(self, url: str) -> FakeSocket:
        self.urls.append(url)
        socket = self.sockets.pop(0)
        self.opened.append(socket)
        return socket


class Sleeps:
    def __init__(self) -> None:
        self.values: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.values.append(seconds)


def _feed(http: FakeHttp, connector: FakeConnector, sleeps: Sleeps, **kwargs: object) -> UpstoxFeed:
    return UpstoxFeed(
        http,  # type: ignore[arg-type]
        ManualClock(NOW),
        connector=connector,  # type: ignore[arg-type]
        sleep=sleeps,
        guid_factory=lambda: "guid-1",
        **kwargs,  # type: ignore[arg-type]
    )


def test_subscribe_frame_is_binary_json() -> None:
    frame = subscribe_frame(["NSE_EQ|TEST0001"], guid="g")
    assert isinstance(frame, bytes)
    assert json.loads(frame) == {
        "guid": "g",
        "method": "sub",
        "data": {"mode": "full", "instrumentKeys": ["NSE_EQ|TEST0001"]},
    }


def test_chunk_keys_dedupes_and_splits() -> None:
    keys = [f"NSE_FO|{i}" for i in range(MAX_KEYS_PER_CONNECTION + 10)] + ["NSE_FO|0"]
    chunks = chunk_keys(keys)
    assert [len(c) for c in chunks] == [MAX_KEYS_PER_CONNECTION, 10]
    with pytest.raises(AdapterError, match="at most"):
        chunk_keys([f"K|{i}" for i in range(2 * MAX_KEYS_PER_CONNECTION + 1)])


async def test_reconnects_with_fresh_authorize_url() -> None:
    first = FakeSocket([_tick_bytes("NSE_EQ|TEST0001", 100.0), "text frame ignored", b"\xff\xff garbage"])
    second = FakeSocket([_tick_bytes("NSE_EQ|TEST0001", 101.0)])
    connector, http, sleeps = FakeConnector([first, second]), FakeHttp(), Sleeps()
    feed = _feed(http, connector, sleeps)
    seen: list[object] = []
    async with aclosing(feed.events(["NSE_EQ|TEST0001"])) as stream:
        async for event in stream:
            seen.append(event)
            if isinstance(event, Tick) and event.ltp == 101.0:
                break
    kinds = [e.state if isinstance(e, ConnectionEvent) else type(e).__name__ for e in seen]
    assert kinds == ["connected", "Tick", "disconnected", "reconnecting", "connected", "Tick"]
    assert connector.urls == ["wss://feed.example/1", "wss://feed.example/2"]
    assert http.calls == 2
    assert sleeps.values == [1.0]
    for socket in (first, second):
        assert socket.closed
        assert json.loads(socket.sent[0])["data"]["instrumentKeys"] == ["NSE_EQ|TEST0001"]
    assert feed.decode_errors == 1


async def test_backoff_grows_and_max_attempts_stops() -> None:
    sockets = [FakeSocket([]) for _ in range(3)]
    feed = _feed(FakeHttp(), FakeConnector(sockets), Sleeps(), max_attempts=2)
    sleeps = feed._sleep  # type: ignore[attr-defined]
    with pytest.raises(AdapterError, match="giving up"):
        async for _ in feed.events(["NSE_EQ|TEST0001"]):
            pass
    assert sleeps.values == [1.0, 2.0]


async def test_auth_error_is_fatal_with_login_hint() -> None:
    feed = _feed(FakeHttp(fail_with=UpstoxAuthError("GET x: HTTP 401", 401)), FakeConnector([]), Sleeps())
    with pytest.raises(UpstoxAuthError, match="daily login"):
        async for _ in feed.events(["NSE_EQ|TEST0001"]):
            pass


async def test_two_connections_when_keys_exceed_one_connection() -> None:
    keys = [f"NSE_FO|{i}" for i in range(MAX_KEYS_PER_CONNECTION + 1)]
    sockets = [
        FakeSocket([_tick_bytes(keys[0], 1.0)], then_block=True),
        FakeSocket([_tick_bytes(keys[-1], 2.0)], then_block=True),
    ]
    connector = FakeConnector(sockets)
    feed = _feed(FakeHttp(), connector, Sleeps())
    ticks: list[Tick] = []
    async with aclosing(feed.events(keys)) as stream:
        async for event in stream:
            if isinstance(event, Tick):
                ticks.append(event)
            if len(ticks) == 2:
                break
    assert sorted(t.instrument_key for t in ticks) == sorted([keys[0], keys[-1]])
    assert sorted(len(json.loads(s.sent[0])["data"]["instrumentKeys"]) for s in connector.opened) == [
        1,
        MAX_KEYS_PER_CONNECTION,
    ]

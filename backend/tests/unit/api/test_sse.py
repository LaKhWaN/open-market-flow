import asyncio
import contextlib
import json
from collections.abc import AsyncIterator

import httpx
import pytest
import uvicorn

import omf.api.sse as sse
from omf.api.deps import AppServices
from omf.engine.types import MarketSnapshot
from omf.runtime.events import SnapshotEvent
from tests.unit.api.conftest import Ctx


def services_of(ctx: Ctx) -> AppServices:
    services: AppServices = ctx.app.state.services
    return services


class Disconnect:
    def __init__(self) -> None:
        self.now = False

    async def __call__(self) -> bool:
        return self.now


async def take(gen: AsyncIterator[dict[str, str]], n: int) -> list[dict[str, str]]:
    return [await asyncio.wait_for(gen.__anext__(), 2) for _ in range(n)]


async def test_initial_status_then_snapshot(ctx: Ctx) -> None:
    gen = sse.event_stream(services_of(ctx), "live", Disconnect())
    first, second = await take(gen, 2)
    assert first["event"] == "status" and json.loads(first["data"])["freshness"] == "LIVE"
    assert second["event"] == "snapshot"
    assert MarketSnapshot.model_validate_json(second["data"]).as_of == ctx.live.latest_snapshot().as_of  # type: ignore[union-attr]
    await gen.aclose()


async def test_new_snapshots_are_forwarded(ctx: Ctx) -> None:
    gen = sse.event_stream(services_of(ctx), "live", Disconnect())
    await take(gen, 3)
    snap = ctx.live.latest_snapshot()
    assert snap is not None
    ctx.live.events.publish(SnapshotEvent(snap))
    (event,) = await take(gen, 1)
    assert event["event"] == "snapshot"
    await gen.aclose()


async def test_status_change_and_heartbeat(ctx: Ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sse, "STATUS_POLL_SECONDS", 0.01)
    monkeypatch.setattr(sse, "HEARTBEAT_SECONDS", 0.05)
    gen = sse.event_stream(services_of(ctx), "live", Disconnect())
    await take(gen, 3)
    ctx.clock.advance(60)  # no ticks for 60 s → STALE
    events = await take(gen, 2)
    kinds = [e["event"] for e in events]
    assert "status" in kinds
    status = next(json.loads(e["data"]) for e in events if e["event"] == "status")
    assert status["freshness"] == "STALE"
    later = await take(gen, 1)
    assert later[0] == {"event": "heartbeat", "data": "{}"}
    await gen.aclose()


async def test_disconnect_closes_subscription(ctx: Ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sse, "STATUS_POLL_SECONDS", 0.01)
    disconnect = Disconnect()
    gen = sse.event_stream(services_of(ctx), "live", disconnect)
    await take(gen, 3)
    assert ctx.live.events.subscriber_count == 1
    disconnect.now = True
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(gen.__anext__(), 2)
    assert ctx.live.events.subscriber_count == 0


async def test_stream_over_real_http(ctx: Ctx) -> None:
    server = uvicorn.Server(
        uvicorn.Config(ctx.app, host="127.0.0.1", port=0, log_level="warning", lifespan="on")
    )
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            async with client.stream("GET", "/api/stream", params={"source": "live"}) as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")
                lines: list[str] = []
                async for line in response.aiter_lines():
                    if line.startswith("event:"):
                        lines.append(line)
                    if len(lines) == 2:
                        break
        assert lines == ["event: status", "event: snapshot"]
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            r = await client.get("/api/stream", params={"source": "replay"})
            assert r.status_code == 404
    finally:
        server.should_exit = True
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def test_live_stream_sends_quotes_after_the_snapshot_and_forwards_new_ones(ctx: Ctx) -> None:
    from omf.runtime.events import QuotesEvent

    gen = sse.event_stream(services_of(ctx), "live", Disconnect())
    events = await take(gen, 3)
    assert [e["event"] for e in events] == ["status", "snapshot", "quotes"]
    assert json.loads(events[2]["data"])["indices"][0]["label"] == "NIFTY 50"
    ctx.live.events.publish(QuotesEvent(ctx.live.quotes.snapshot()))
    (event,) = await take(gen, 1)
    assert event["event"] == "quotes"
    await gen.aclose()

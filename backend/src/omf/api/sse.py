"""GET /api/stream — Server-Sent Events: status, snapshot, heartbeat (contracts §7.1)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sse_starlette.sse import EventSourceResponse

from omf.api.deps import AppServices, get_services
from omf.api.routes_market import active_replay, build_status, snapshot_for
from omf.api.schemas import Source, StatusOut
from omf.runtime.events import QuotesEvent, SnapshotEvent

HEARTBEAT_SECONDS = 15.0
STATUS_POLL_SECONDS = 1.0

router = APIRouter(prefix="/api", tags=["stream"])


async def event_stream(
    services: AppServices, source: Source, is_disconnected: Callable[[], Awaitable[bool]]
) -> AsyncIterator[dict[str, str]]:
    hub = active_replay(services).events if source == "replay" else services.live.events
    sub = hub.subscribe()
    loop = asyncio.get_running_loop()
    try:
        last_status: StatusOut = await build_status(services, source)
        yield {"event": "status", "data": last_status.model_dump_json()}
        current = snapshot_for(services, source)
        if current is not None:
            yield {"event": "snapshot", "data": current.model_dump_json()}
        if source == "live":  # replay has no live prices
            yield {"event": "quotes", "data": services.live.quotes.snapshot().model_dump_json()}
        last_beat = loop.time()
        while not await is_disconnected():
            try:
                event = await asyncio.wait_for(sub.__anext__(), timeout=STATUS_POLL_SECONDS)
            except TimeoutError:
                event = None
            except StopAsyncIteration:
                return
            if isinstance(event, SnapshotEvent):
                yield {"event": "snapshot", "data": event.snapshot.model_dump_json()}
            elif isinstance(event, QuotesEvent):
                yield {"event": "quotes", "data": event.quotes.model_dump_json()}
            status = await build_status(services, source)
            if status != last_status:
                last_status = status
                yield {"event": "status", "data": status.model_dump_json()}
            if loop.time() - last_beat >= HEARTBEAT_SECONDS:
                last_beat = loop.time()
                yield {"event": "heartbeat", "data": "{}"}
    finally:
        sub.close()


@router.get(
    "/stream",
    response_class=EventSourceResponse,
    responses={
        200: {"content": {"text/event-stream": {}}, "description": "status / snapshot / heartbeat events"}
    },
)
async def stream(
    request: Request,
    services: Annotated[AppServices, Depends(get_services)],
    source: Annotated[Source, Query()] = "live",
) -> EventSourceResponse:
    if source == "replay":
        active_replay(services)  # 404 before the stream starts
    return EventSourceResponse(event_stream(services, source, request.is_disconnected))

"""Upstox V3 market-data websocket: authorize → connect → subscribe → decode, with reconnect.

Authorize URLs are single-use, so every (re)connection fetches a new one.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from typing import Protocol

from omf.adapters.base import AdapterError, ConnectionEvent, FeedEvent
from omf.adapters.upstox.client import UpstoxAuthError, UpstoxHttp
from omf.adapters.upstox.feed_decode import FeedDecodeError, decode_message
from omf.market_calendar.clock import Clock

log = logging.getLogger(__name__)

FEED_AUTHORIZE_PATH = "/v3/feed/market-data-feed/authorize"
FEED_MODE = "full"
MAX_KEYS_PER_CONNECTION = 1500  # "full" mode limit when modes are combined (contracts §1)
MAX_CONNECTIONS = 2


class WebSocketLike(Protocol):
    async def send(self, message: bytes) -> None: ...
    async def recv(self) -> bytes | str: ...
    async def close(self) -> None: ...


Connector = Callable[[str], Awaitable[WebSocketLike]]


async def websockets_connector(url: str) -> WebSocketLike:
    from websockets.asyncio.client import connect

    connection = await connect(url, max_size=None, open_timeout=15, ping_interval=20)
    return connection


def subscribe_frame(keys: Sequence[str], *, guid: str, mode: str = FEED_MODE) -> bytes:
    body = {"guid": guid, "method": "sub", "data": {"mode": mode, "instrumentKeys": list(keys)}}
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def chunk_keys(keys: Sequence[str]) -> list[list[str]]:
    unique = list(dict.fromkeys(keys))
    limit = MAX_KEYS_PER_CONNECTION * MAX_CONNECTIONS
    if len(unique) > limit:
        raise AdapterError(f"feed supports at most {limit} instruments ({len(unique)} requested)")
    return [unique[i : i + MAX_KEYS_PER_CONNECTION] for i in range(0, len(unique), MAX_KEYS_PER_CONNECTION)]


@dataclass(frozen=True, slots=True)
class _Done:
    error: BaseException | None


class UpstoxFeed:
    def __init__(
        self,
        http: UpstoxHttp,
        clock: Clock,
        *,
        connector: Connector = websockets_connector,
        backoff_initial: float = 1.0,
        backoff_max: float = 30.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_attempts: int | None = None,
        guid_factory: Callable[[], str] = lambda: uuid.uuid4().hex,
    ) -> None:
        self._http = http
        self._clock = clock
        self._connector = connector
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max
        self._sleep = sleep
        self._max_attempts = max_attempts
        self._guid = guid_factory
        self._decode_errors = 0

    @property
    def decode_errors(self) -> int:
        return self._decode_errors

    async def authorize(self) -> str:
        try:
            payload = await self._http.get_json(FEED_AUTHORIZE_PATH)
        except UpstoxAuthError as exc:
            raise UpstoxAuthError(
                f"{exc}. The live feed may need the daily login token (Settings → Log in with Upstox).",
                exc.status,
            ) from None
        data = payload.get("data")
        url = None
        if isinstance(data, dict):
            url = data.get("authorized_redirect_uri") or data.get("authorizedRedirectUri")
        if not isinstance(url, str) or not url.startswith("wss://"):
            raise AdapterError("feed authorize: response has no wss:// URL")
        return url

    async def events(self, keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        chunks = chunk_keys(keys)
        if not chunks:
            return
        if len(chunks) == 1:
            async with aclosing(self._connection_loop(chunks[0], 0)) as inner:
                async for event in inner:
                    yield event
            return
        queue: asyncio.Queue[FeedEvent | _Done] = asyncio.Queue()

        async def pump(chunk: list[str], index: int) -> None:
            error: BaseException | None = None
            try:
                async with aclosing(self._connection_loop(chunk, index)) as inner:
                    async for event in inner:
                        await queue.put(event)
            except Exception as exc:  # forwarded to the consumer below
                error = exc
            finally:
                queue.put_nowait(_Done(error))

        tasks = [asyncio.create_task(pump(chunk, i)) for i, chunk in enumerate(chunks)]
        remaining = len(tasks)
        try:
            while remaining:
                item = await queue.get()
                if isinstance(item, _Done):
                    remaining -= 1
                    if item.error is not None:
                        raise item.error
                    continue
                yield item
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _connection_loop(self, keys: list[str], index: int) -> AsyncGenerator[FeedEvent, None]:
        label = f"connection {index + 1}"
        attempt = 0
        while True:
            detail = "connect failed"
            socket: WebSocketLike | None = None
            try:
                url = await self.authorize()
                socket = await self._connector(url)
            except UpstoxAuthError:
                raise
            except Exception as exc:  # network / handshake problems → retry
                detail = f"{label}: connect failed ({type(exc).__name__})"
            if socket is not None:
                yield ConnectionEvent(self._clock.now(), "connected", f"{label}: {len(keys)} instruments")
                try:
                    await socket.send(subscribe_frame(keys, guid=self._guid()))
                    while True:
                        message = await socket.recv()
                        attempt = 0  # consecutive-failure counter resets only once data flows
                        if isinstance(message, str):
                            continue
                        try:
                            decoded = decode_message(message, self._clock.now())
                        except FeedDecodeError:
                            self._decode_errors += 1
                            continue
                        for event in decoded:
                            yield event
                except Exception as exc:  # socket closed / errored → reconnect
                    detail = f"{label}: {type(exc).__name__}"
                finally:
                    await _close_quietly(socket)
                yield ConnectionEvent(self._clock.now(), "disconnected", detail)
            attempt += 1
            if self._max_attempts is not None and attempt > self._max_attempts:
                raise AdapterError(f"feed {label}: giving up after {self._max_attempts} reconnect attempts")
            delay = min(self._backoff_max, self._backoff_initial * 2 ** (attempt - 1))
            log.warning("market feed %s lost (%s); reconnecting in %.0fs", label, detail, delay)
            yield ConnectionEvent(self._clock.now(), "reconnecting", f"{label}: retry in {delay:.0f}s")
            await self._sleep(delay)


async def _close_quietly(socket: WebSocketLike) -> None:
    try:
        await socket.close()
    except Exception:
        log.debug("ignored error while closing feed socket")

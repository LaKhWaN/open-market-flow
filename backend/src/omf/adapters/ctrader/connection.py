"""cTrader Open API WebSocket connection: request/response matching, an event stream, heartbeat and rate limits.

Read-only by construction: only the request types in `ALLOWED_REQUESTS` can ever be sent.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import logging
from collections.abc import AsyncGenerator
from typing import Any

from google.protobuf.message import DecodeError, Message
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from omf.adapters.base import AdapterError
from omf.adapters.ctrader import codec
from omf.adapters.ctrader.proto import OpenApiCommonMessages_pb2 as cm
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.upstox.ratelimit import RateLimiter

log = logging.getLogger(__name__)

ALLOWED_REQUESTS: frozenset[int] = frozenset(
    cls().payloadType
    for cls in (
        cm.ProtoHeartbeatEvent,
        m.ProtoOAApplicationAuthReq,
        m.ProtoOAAccountAuthReq,
        m.ProtoOAGetAccountListByAccessTokenReq,
        m.ProtoOARefreshTokenReq,
        m.ProtoOAAssetListReq,
        m.ProtoOASymbolsListReq,
        m.ProtoOASymbolByIdReq,
        m.ProtoOASubscribeSpotsReq,
        m.ProtoOAUnsubscribeSpotsReq,
        m.ProtoOASubscribeLiveTrendbarReq,
        m.ProtoOAGetTrendbarsReq,
    )
)
_ERROR_TYPES = (m.ProtoOAErrorRes().payloadType, cm.ProtoErrorRes().payloadType)
_HEARTBEAT = cm.ProtoHeartbeatEvent().payloadType
_SESSION_ENDED = (
    m.ProtoOAAccountDisconnectEvent,
    m.ProtoOAClientDisconnectEvent,
    m.ProtoOAAccountsTokenInvalidatedEvent,
)


class CTraderError(AdapterError):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class CTraderConnection:
    def __init__(self, url: str, *, heartbeat_seconds: float = 10.0, timeout_seconds: float = 15.0) -> None:
        self._url = url
        self._heartbeat_seconds = heartbeat_seconds
        self._timeout = timeout_seconds
        self.limiter = RateLimiter(((50, 1.0),))
        self.historical_limiter = RateLimiter(((5, 1.0),))
        self._ws: ClientConnection | None = None
        self._pending: dict[str, asyncio.Future[Message]] = {}
        self._events: asyncio.Queue[Message | None] = asyncio.Queue()
        self._ids = itertools.count(1)
        self._tasks: list[asyncio.Task[None]] = []
        self._closed = False
        self._dead = False  # socket gone, by close() or by the server

    @property
    def connected(self) -> bool:
        return self._ws is not None and not self._dead

    async def open(self) -> None:
        try:
            self._ws = await connect(self._url, max_size=None, open_timeout=self._timeout, ping_interval=None)
        except (OSError, TimeoutError, InvalidHandshake) as exc:  # str(exc) can embed the URL
            raise CTraderError("CONNECT_FAILED", type(exc).__name__) from None
        self._tasks = [asyncio.create_task(self._read()), asyncio.create_task(self._heartbeat())]

    async def request[M: Message](
        self, message: Message, response: type[M], *, historical: bool = False
    ) -> M:
        self._check_allowed(message)
        if historical:  # the stricter limiter first, so the general slot is stamped just before the send
            await self.historical_limiter.acquire()
        await self.limiter.acquire()
        client_msg_id = f"omf-{next(self._ids)}"
        future: asyncio.Future[Message] = asyncio.get_running_loop().create_future()
        self._pending[client_msg_id] = future
        try:
            await self._send(message, client_msg_id)
            result = await asyncio.wait_for(future, self._timeout)
        except TimeoutError:
            raise CTraderError("TIMEOUT", f"no response to {type(message).__name__}") from None
        finally:
            self._pending.pop(client_msg_id, None)
        if not isinstance(result, response):
            raise CTraderError("UNEXPECTED_RESPONSE", type(result).__name__)
        return result

    async def events(self) -> AsyncGenerator[Message]:
        while (event := await self._events.get()) is not None:
            yield event
        self._events.put_nowait(None)  # later iterators end too

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._ws is not None:
            await self._ws.close()
        self._finish()

    @staticmethod
    def _check_allowed(message: Message) -> None:
        if getattr(message, "payloadType", None) not in ALLOWED_REQUESTS:
            raise CTraderError(
                "NOT_ALLOWED", f"{type(message).__name__} is not an allowed request (read-only app)"
            )

    async def _send(self, message: Message, client_msg_id: str | None = None) -> None:
        self._check_allowed(message)  # the single choke point for everything written to the socket
        if self._ws is None or self._dead:
            raise CTraderError("DISCONNECTED", "connection is not open")
        try:
            await self._ws.send(codec.encode(message, client_msg_id))
        except ConnectionClosed:
            raise CTraderError("DISCONNECTED", "socket closed") from None

    async def _heartbeat(self) -> None:
        with contextlib.suppress(CTraderError):
            while True:
                await asyncio.sleep(self._heartbeat_seconds)
                await self._send(cm.ProtoHeartbeatEvent())

    async def _read(self) -> None:
        assert self._ws is not None
        try:
            async for frame in self._ws:
                if isinstance(frame, bytes):
                    self._dispatch(frame)
        except ConnectionClosed:
            pass
        finally:
            self._finish()

    def _dispatch(self, frame: bytes) -> None:
        try:
            payload_type, payload, client_msg_id = codec.decode(frame)
            message = codec.parse(payload_type, payload)
        except DecodeError:  # one bad frame must not kill the reader task
            log.debug("skipping undecodable cTrader frame (%d bytes)", len(frame))
            return
        except KeyError:
            log.debug("ignoring unknown cTrader payload type %s", payload_type)
            return
        if payload_type == _HEARTBEAT:
            return
        future = self._pending.get(client_msg_id) if client_msg_id else None
        if future is None or future.done():
            if isinstance(message, _SESSION_ENDED):
                self._dead = (
                    True  # the account session is gone: the owner must re-authorise on a new connection
                )
            self._events.put_nowait(message)
        elif payload_type in _ERROR_TYPES:
            err: Any = message
            future.set_exception(CTraderError(err.errorCode, err.description))
        else:
            future.set_result(message)

    def _finish(self) -> None:
        """Socket gone: fail what is waiting and end the event stream."""
        self._dead = True
        for future in self._pending.values():
            if not future.done():
                future.set_exception(CTraderError("DISCONNECTED", "socket closed"))
        self._events.put_nowait(None)

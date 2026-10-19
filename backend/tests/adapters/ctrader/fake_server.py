"""In-process fake cTrader Open API server for tests: speaks the real framing over a local WebSocket."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field
from types import TracebackType
from typing import ClassVar, Self

from google.protobuf.message import Message
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from omf.adapters.ctrader import codec
from omf.adapters.ctrader.proto import OpenApiCommonMessages_pb2 as cm
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm


class FakeError(Exception):
    def __init__(self, code: str, description: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.description = description


@dataclass
class _Session:
    """What one client connection has done so far: the real protocol makes each step require the last."""

    app_authed: bool = False
    account_id: int | None = None
    subscribed: set[int] = field(default_factory=set)
    spot_timestamps: bool = False


class FakeCTrader:
    """State is plain attributes: tests set `symbols`, `bars`, `access_tokens`, `accounts` before connecting
    (or use `add_symbol` / `add_bar`).

    Add a request by writing an `_on_*(req, session)` method and registering it in `HANDLERS` (payloadType ->
    method name); return the response message, raise `FakeError` for an error response, or return None to
    stay silent. Requests with no handler get an `UNSUPPORTED_BY_FAKE` error, never silence. The protocol
    order is enforced: `NEEDS_APP` requests need ApplicationAuth, `NEEDS_ACCOUNT` ones also need AccountAuth.
    """

    def __init__(self, *, client_id: str = "id", client_secret: str = "secret") -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.access_tokens: set[str] = {"token"}
        self.accounts: list[mm.ProtoOACtidTraderAccount] = [
            mm.ProtoOACtidTraderAccount(ctidTraderAccountId=1)
        ]
        self.symbols: list[mm.ProtoOALightSymbol] = []
        self.symbol_details: dict[int, mm.ProtoOASymbol] = {}
        self.bars: dict[
            tuple[int, int], list[mm.ProtoOATrendbar]
        ] = {}  # (symbolId, period) -> bars, oldest first
        self.received: list[int] = []
        self.mute = False  # swallow every request (for timeout and disconnect tests)
        self.chunk = 5000  # most bars one trendbar response carries; more sets hasMore
        self._clients: dict[ServerConnection, _Session] = {}
        self._server: Server | None = None
        self.url = ""

    HANDLERS: ClassVar[dict[int, str]] = {
        cm.ProtoHeartbeatEvent().payloadType: "_on_heartbeat",
        m.ProtoOAApplicationAuthReq().payloadType: "_on_app_auth",
        m.ProtoOAGetAccountListByAccessTokenReq().payloadType: "_on_account_list",
        m.ProtoOAAccountAuthReq().payloadType: "_on_account_auth",
        m.ProtoOASymbolsListReq().payloadType: "_on_symbols_list",
        m.ProtoOASymbolByIdReq().payloadType: "_on_symbol_by_id",
        m.ProtoOAGetTrendbarsReq().payloadType: "_on_trendbars",
        m.ProtoOASubscribeSpotsReq().payloadType: "_on_subscribe_spots",
    }

    NEEDS_APP: ClassVar[frozenset[int]] = frozenset(
        {
            m.ProtoOAGetAccountListByAccessTokenReq().payloadType,
            m.ProtoOAAccountAuthReq().payloadType,
        }
    )
    NEEDS_ACCOUNT: ClassVar[frozenset[int]] = frozenset(
        {
            m.ProtoOASymbolsListReq().payloadType,
            m.ProtoOASymbolByIdReq().payloadType,
            m.ProtoOAGetTrendbarsReq().payloadType,
            m.ProtoOASubscribeSpotsReq().payloadType,
        }
    )

    async def __aenter__(self) -> Self:
        self._server = await serve(self._serve, "127.0.0.1", 0, max_size=None)
        port = self._server.sockets[0].getsockname()[1]
        self.url = f"ws://127.0.0.1:{port}"
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        assert self._server is not None
        self._server.close()
        await self._server.wait_closed()

    # -- test data ------------------------------------------------------------------------------

    def add_symbol(self, symbol_id: int, name: str, digits: int, description: str = "") -> None:
        self.symbols.append(
            mm.ProtoOALightSymbol(symbolId=symbol_id, symbolName=name, description=description or None)
        )
        self.symbol_details[symbol_id] = mm.ProtoOASymbol(symbolId=symbol_id, digits=digits, pipPosition=4)

    def add_bar(
        self,
        symbol_id: int,
        period: int,
        open_ms: int,
        o: float,
        h: float,
        low: float,
        c: float,
        volume: int = 1,
    ) -> None:
        """Prices are plain floats; the bar is stored the way cTrader sends it (low plus unsigned deltas)."""
        raw = {name: round(v * codec.PRICE_SCALE) for name, v in (("o", o), ("h", h), ("l", low), ("c", c))}
        self.bars.setdefault((symbol_id, period), []).append(
            mm.ProtoOATrendbar(
                volume=volume,
                period=period,
                low=raw["l"],
                deltaOpen=raw["o"] - raw["l"],
                deltaHigh=raw["h"] - raw["l"],
                deltaClose=raw["c"] - raw["l"],
                utcTimestampInMinutes=open_ms // 60_000,
            )
        )

    # -- pushes ---------------------------------------------------------------------------------

    async def push(self, message: Message) -> None:
        await self.push_frame(codec.encode(message))

    async def push_frame(self, frame: bytes, *, symbol_id: int | None = None) -> None:
        """To every client, or (with `symbol_id`) only those subscribed to that symbol."""
        for ws, session in list(self._clients.items()):
            if symbol_id is None or symbol_id in session.subscribed:
                with contextlib.suppress(ConnectionClosed):  # a client mid-reconnect may already be gone
                    await ws.send(frame)

    async def push_spot(self, symbol_id: int, bid: int | None, ask: int | None, ts_ms: int) -> None:
        """bid/ask are raw cTrader integers (price * 1e5); None leaves that side out of the event.

        Reaches only clients subscribed to `symbol_id`; the timestamp only those that asked for it.
        """
        account = self.accounts[0].ctidTraderAccountId
        for ws, session in list(self._clients.items()):
            if symbol_id in session.subscribed:
                event = m.ProtoOASpotEvent(
                    ctidTraderAccountId=account,
                    symbolId=symbol_id,
                    bid=bid,
                    ask=ask,
                    timestamp=ts_ms if session.spot_timestamps else None,
                )
                with contextlib.suppress(ConnectionClosed):
                    await ws.send(codec.encode(event))

    async def invalidate_token(self, reason: str = "token revoked") -> None:
        await self.push(
            m.ProtoOAAccountsTokenInvalidatedEvent(
                ctidTraderAccountIds=[a.ctidTraderAccountId for a in self.accounts], reason=reason
            )
        )

    async def push_account_disconnect(self) -> None:
        await self.push(
            m.ProtoOAAccountDisconnectEvent(ctidTraderAccountId=self.accounts[0].ctidTraderAccountId)
        )

    async def push_client_disconnect(self, reason: str = "idle") -> None:
        await self.push(m.ProtoOAClientDisconnectEvent(reason=reason))

    async def drop(self) -> None:
        """Close every client socket, as a network failure or server restart would."""
        for ws in list(self._clients):
            await ws.close()

    # -- request handling -----------------------------------------------------------------------

    async def _serve(self, ws: ServerConnection) -> None:
        session = self._clients[ws] = _Session()
        try:
            async for frame in ws:
                if isinstance(frame, bytes):
                    await self._handle(ws, session, frame)
        except ConnectionClosed:
            pass
        finally:
            self._clients.pop(ws, None)

    async def _handle(self, ws: ServerConnection, session: _Session, frame: bytes) -> None:
        payload_type, payload, client_msg_id = codec.decode(frame)
        self.received.append(payload_type)
        if self.mute:
            return
        try:
            if payload_type not in self.HANDLERS:
                raise FakeError("UNSUPPORTED_BY_FAKE", f"no fake handler for payload type {payload_type}")
            if payload_type in self.NEEDS_APP | self.NEEDS_ACCOUNT and not session.app_authed:
                raise FakeError("CH_CLIENT_NOT_AUTHENTICATED", "application is not authenticated")
            if payload_type in self.NEEDS_ACCOUNT and session.account_id is None:
                raise FakeError("ACCOUNT_NOT_AUTHORIZED", "account is not authorized")
            handler: Callable[[Message, _Session], Message | None] = getattr(
                self, self.HANDLERS[payload_type]
            )
            reply = handler(codec.parse(payload_type, payload), session)
        except FakeError as err:
            reply = m.ProtoOAErrorRes(errorCode=err.code, description=err.description)
        if reply is not None:
            await ws.send(codec.encode(reply, client_msg_id))

    def _on_heartbeat(self, req: Message, session: _Session) -> None:
        return None

    def _on_app_auth(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOAApplicationAuthReq)
        if (req.clientId, req.clientSecret) != (self.client_id, self.client_secret):
            raise FakeError("CH_CLIENT_AUTH_FAILURE", "invalid client credentials")
        session.app_authed = True
        return m.ProtoOAApplicationAuthRes()

    def _check_token(self, token: str) -> None:
        if token not in self.access_tokens:
            raise FakeError("CH_ACCESS_TOKEN_INVALID", "unknown access token")

    def _on_account_list(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOAGetAccountListByAccessTokenReq)
        self._check_token(req.accessToken)
        return m.ProtoOAGetAccountListByAccessTokenRes(
            accessToken=req.accessToken, ctidTraderAccount=self.accounts
        )

    def _on_account_auth(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOAAccountAuthReq)
        self._check_token(req.accessToken)
        if req.ctidTraderAccountId not in {a.ctidTraderAccountId for a in self.accounts}:
            raise FakeError("CANT_ROUTE_REQUEST", "unknown account")
        session.account_id = req.ctidTraderAccountId
        return m.ProtoOAAccountAuthRes(ctidTraderAccountId=req.ctidTraderAccountId)

    def _on_symbols_list(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOASymbolsListReq)
        return m.ProtoOASymbolsListRes(ctidTraderAccountId=req.ctidTraderAccountId, symbol=self.symbols)

    def _on_symbol_by_id(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOASymbolByIdReq)
        found = [self.symbol_details[i] for i in req.symbolId if i in self.symbol_details]
        return m.ProtoOASymbolByIdRes(ctidTraderAccountId=req.ctidTraderAccountId, symbol=found)

    def _on_trendbars(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOAGetTrendbarsReq)
        bars = sorted(
            (
                b
                for b in self.bars.get((req.symbolId, req.period), [])
                if req.fromTimestamp <= b.utcTimestampInMinutes * 60_000 <= req.toTimestamp
            ),
            key=lambda b: b.utcTimestampInMinutes,
        )
        if req.HasField("count"):
            bars = bars[-req.count :] if req.count else []  # counted back from toTimestamp
        has_more = len(bars) > self.chunk
        if has_more:
            bars = bars[-self.chunk :]  # the newest chunk; the caller pages back with a smaller toTimestamp
        return m.ProtoOAGetTrendbarsRes(
            ctidTraderAccountId=req.ctidTraderAccountId,
            period=req.period,
            symbolId=req.symbolId,
            trendbar=bars,
            hasMore=has_more,
        )

    def _on_subscribe_spots(self, req: Message, session: _Session) -> Message:
        assert isinstance(req, m.ProtoOASubscribeSpotsReq)
        session.subscribed.update(req.symbolId)
        session.spot_timestamps = req.subscribeToSpotTimestamp
        return m.ProtoOASubscribeSpotsRes(ctidTraderAccountId=req.ctidTraderAccountId)

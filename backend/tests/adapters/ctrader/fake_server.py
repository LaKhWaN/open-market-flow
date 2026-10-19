"""In-process fake cTrader Open API server for tests: speaks the real framing over a local WebSocket."""

from __future__ import annotations

from collections.abc import Callable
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


class FakeCTrader:
    """State is plain attributes: tests set `symbols`, `bars`, `access_tokens`, `accounts` before connecting.

    Add a request by writing a `_on_*` method and registering it in `HANDLERS` (payloadType -> method name);
    return the response message, raise `FakeError` for an error response, or return None to stay silent.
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
        self._clients: set[ServerConnection] = set()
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

    # -- pushes ---------------------------------------------------------------------------------

    async def push(self, message: Message) -> None:
        await self.push_frame(codec.encode(message))

    async def push_frame(self, frame: bytes) -> None:
        for ws in list(self._clients):
            await ws.send(frame)

    async def push_spot(self, symbol_id: int, bid: int, ask: int, ts_ms: int) -> None:
        """bid/ask are raw cTrader integers (price * 1e5)."""
        await self.push(
            m.ProtoOASpotEvent(
                ctidTraderAccountId=self.accounts[0].ctidTraderAccountId,
                symbolId=symbol_id,
                bid=bid,
                ask=ask,
                timestamp=ts_ms,
            )
        )

    async def invalidate_token(self, reason: str = "token revoked") -> None:
        await self.push(
            m.ProtoOAAccountsTokenInvalidatedEvent(
                ctidTraderAccountIds=[a.ctidTraderAccountId for a in self.accounts], reason=reason
            )
        )

    async def drop(self) -> None:
        """Close every client socket, as a network failure or server restart would."""
        for ws in list(self._clients):
            await ws.close()

    # -- request handling -----------------------------------------------------------------------

    async def _serve(self, ws: ServerConnection) -> None:
        self._clients.add(ws)
        try:
            async for frame in ws:
                if isinstance(frame, bytes):
                    await self._handle(ws, frame)
        except ConnectionClosed:
            pass
        finally:
            self._clients.discard(ws)

    async def _handle(self, ws: ServerConnection, frame: bytes) -> None:
        payload_type, payload, client_msg_id = codec.decode(frame)
        self.received.append(payload_type)
        if self.mute or payload_type not in self.HANDLERS:
            return
        handler: Callable[[Message], Message | None] = getattr(self, self.HANDLERS[payload_type])
        try:
            reply = handler(codec.parse(payload_type, payload))
        except FakeError as err:
            reply = m.ProtoOAErrorRes(errorCode=err.code, description=err.description)
        if reply is not None:
            await ws.send(codec.encode(reply, client_msg_id))

    def _on_heartbeat(self, req: Message) -> None:
        return None

    def _on_app_auth(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOAApplicationAuthReq)
        if (req.clientId, req.clientSecret) != (self.client_id, self.client_secret):
            raise FakeError("CH_CLIENT_AUTH_FAILURE", "invalid client credentials")
        return m.ProtoOAApplicationAuthRes()

    def _check_token(self, token: str) -> None:
        if token not in self.access_tokens:
            raise FakeError("CH_ACCESS_TOKEN_INVALID", "unknown access token")

    def _on_account_list(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOAGetAccountListByAccessTokenReq)
        self._check_token(req.accessToken)
        return m.ProtoOAGetAccountListByAccessTokenRes(
            accessToken=req.accessToken, ctidTraderAccount=self.accounts
        )

    def _on_account_auth(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOAAccountAuthReq)
        self._check_token(req.accessToken)
        if req.ctidTraderAccountId not in {a.ctidTraderAccountId for a in self.accounts}:
            raise FakeError("CANT_ROUTE_REQUEST", "unknown account")
        return m.ProtoOAAccountAuthRes(ctidTraderAccountId=req.ctidTraderAccountId)

    def _on_symbols_list(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOASymbolsListReq)
        return m.ProtoOASymbolsListRes(ctidTraderAccountId=req.ctidTraderAccountId, symbol=self.symbols)

    def _on_symbol_by_id(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOASymbolByIdReq)
        found = [self.symbol_details[i] for i in req.symbolId if i in self.symbol_details]
        return m.ProtoOASymbolByIdRes(ctidTraderAccountId=req.ctidTraderAccountId, symbol=found)

    def _on_trendbars(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOAGetTrendbarsReq)
        bars = [
            b
            for b in self.bars.get((req.symbolId, req.period), [])
            if req.fromTimestamp <= b.utcTimestampInMinutes * 60_000 <= req.toTimestamp
        ]
        return m.ProtoOAGetTrendbarsRes(
            ctidTraderAccountId=req.ctidTraderAccountId,
            period=req.period,
            symbolId=req.symbolId,
            trendbar=bars,
        )

    def _on_subscribe_spots(self, req: Message) -> Message:
        assert isinstance(req, m.ProtoOASubscribeSpotsReq)
        return m.ProtoOASubscribeSpotsRes(ctidTraderAccountId=req.ctidTraderAccountId)

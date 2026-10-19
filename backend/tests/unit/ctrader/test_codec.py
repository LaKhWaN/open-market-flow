import pytest

from omf.adapters.ctrader import codec
from omf.adapters.ctrader.proto import OpenApiCommonMessages_pb2 as cm
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm


def test_frame_round_trip_keeps_type_payload_and_client_id() -> None:
    req = m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s")
    payload_type, payload, cid = codec.decode(codec.encode(req, "c-1"))
    assert (payload_type, cid) == (2100, "c-1")
    assert codec.parse(payload_type, payload) == req


def test_frame_without_client_id_decodes_to_none() -> None:
    _, _, cid = codec.decode(codec.encode(cm.ProtoHeartbeatEvent()))
    assert cid is None


def test_every_message_the_connection_layers_need_is_registered() -> None:
    needed = [
        cm.ProtoHeartbeatEvent,
        cm.ProtoErrorRes,
        m.ProtoOAApplicationAuthReq,
        m.ProtoOAApplicationAuthRes,
        m.ProtoOAAccountAuthReq,
        m.ProtoOAAccountAuthRes,
        m.ProtoOAGetAccountListByAccessTokenReq,
        m.ProtoOAGetAccountListByAccessTokenRes,
        m.ProtoOARefreshTokenReq,
        m.ProtoOARefreshTokenRes,
        m.ProtoOAAssetListReq,
        m.ProtoOAAssetListRes,
        m.ProtoOASymbolsListReq,
        m.ProtoOASymbolsListRes,
        m.ProtoOASymbolByIdReq,
        m.ProtoOASymbolByIdRes,
        m.ProtoOASubscribeSpotsReq,
        m.ProtoOASubscribeSpotsRes,
        m.ProtoOAUnsubscribeSpotsReq,
        m.ProtoOAUnsubscribeSpotsRes,
        m.ProtoOASpotEvent,
        m.ProtoOASubscribeLiveTrendbarReq,
        m.ProtoOASubscribeLiveTrendbarRes,
        m.ProtoOAGetTrendbarsReq,
        m.ProtoOAGetTrendbarsRes,
        m.ProtoOAErrorRes,
        m.ProtoOAAccountsTokenInvalidatedEvent,
        m.ProtoOAClientDisconnectEvent,
    ]
    for cls in needed:
        assert codec.PAYLOAD_TYPES[cls().payloadType] is cls  # type: ignore[attr-defined]


def test_parse_unknown_payload_type_is_an_error() -> None:
    with pytest.raises(KeyError):
        codec.parse(999_999, b"")


def test_prices_are_scaled_and_rounded_to_symbol_digits() -> None:
    assert codec.price(108543, 5) == 1.08543
    assert codec.price(15012345, 3) == 150.123


def test_trendbar_becomes_a_candle_in_market_time() -> None:
    bar = mm.ProtoOATrendbar(
        volume=42,
        period=mm.M1,
        low=108500,
        deltaOpen=10,
        deltaHigh=50,
        deltaClose=30,
        utcTimestampInMinutes=29_000_000,
    )
    c = codec.trendbar_candle(bar, key="FX|EURUSD", interval="1m", digits=5)
    assert (c.open, c.high, c.low, c.close, c.volume, c.oi) == (1.0851, 1.0855, 1.085, 1.0853, 42, None)
    assert c.ts.timestamp() == 29_000_000 * 60
    assert (c.instrument_key, c.interval) == ("FX|EURUSD", "1m")

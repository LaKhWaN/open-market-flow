"""cTrader Open API wire codec: ProtoMessage framing, payload-type registry and price/candle helpers."""

from __future__ import annotations

from google.protobuf.message import Message

from omf.adapters.ctrader.proto import (
    OpenApiCommonMessages_pb2,
    OpenApiMessages_pb2,
)
from omf.adapters.ctrader.proto.OpenApiModelMessages_pb2 import ProtoOATrendbar
from omf.models import Candle, Interval
from omf.timeutil import from_epoch_ms

PRICE_SCALE = 100_000  # cTrader sends prices as integers scaled by 1e5, whatever the symbol's digits


def _registry() -> dict[int, type[Message]]:
    """Every generated message whose `payloadType` field has a default (the ProtoMessage envelope has none)."""
    out: dict[int, type[Message]] = {}
    for module in (OpenApiCommonMessages_pb2, OpenApiMessages_pb2):
        for name, descriptor in module.DESCRIPTOR.message_types_by_name.items():
            field = descriptor.fields_by_name.get("payloadType")
            if field is not None and field.has_default_value:
                out[field.default_value] = getattr(module, name)
    return out


PAYLOAD_TYPES: dict[int, type[Message]] = _registry()


def encode(message: Message, client_msg_id: str | None = None) -> bytes:
    return OpenApiCommonMessages_pb2.ProtoMessage(
        payloadType=message.payloadType,  # type: ignore[attr-defined]
        payload=message.SerializeToString(),
        clientMsgId=client_msg_id,
    ).SerializeToString()


def decode(frame: bytes) -> tuple[int, bytes, str | None]:
    envelope = OpenApiCommonMessages_pb2.ProtoMessage.FromString(frame)
    return (
        envelope.payloadType,
        envelope.payload,
        envelope.clientMsgId if envelope.HasField("clientMsgId") else None,
    )


def parse(payload_type: int, payload: bytes) -> Message:
    return PAYLOAD_TYPES[payload_type].FromString(payload)


def price(raw: int, digits: int) -> float:
    return round(raw / PRICE_SCALE, digits)


def trendbar_candle(bar: ProtoOATrendbar, *, key: str, interval: Interval, digits: int) -> Candle:
    """Trendbar deltas are unsigned ticks above the bar's low."""
    return Candle(
        instrument_key=key,
        interval=interval,
        ts=from_epoch_ms(bar.utcTimestampInMinutes * 60_000),
        open=price(bar.low + bar.deltaOpen, digits),
        high=price(bar.low + bar.deltaHigh, digits),
        low=price(bar.low, digits),
        close=price(bar.low + bar.deltaClose, digits),
        volume=bar.volume,
        oi=None,
    )

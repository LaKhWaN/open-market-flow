"""Decode Upstox V3 market-data feed messages (protobuf) into Ticks and MarketStatusEvents."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from google.protobuf.message import DecodeError

from omf.adapters.base import AdapterError, FeedEvent, MarketStatusEvent
from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb
from omf.models import Tick
from omf.timeutil import from_epoch_ms


class FeedDecodeError(AdapterError):
    """A websocket message could not be parsed as a FeedResponse."""


def decode_message(data: bytes, received_ts: datetime) -> list[FeedEvent]:
    response = pb.FeedResponse()
    try:
        response.ParseFromString(data)
    except DecodeError:
        raise FeedDecodeError("malformed market-data feed message") from None
    events: list[FeedEvent] = []
    if response.HasField("marketInfo") and len(response.marketInfo.segmentStatus) > 0:
        status = {
            segment: pb.MarketStatus.Name(value)
            for segment, value in response.marketInfo.segmentStatus.items()
        }
        events.append(MarketStatusEvent(received_ts=received_ts, segment_status=dict(sorted(status.items()))))
    for key in sorted(response.feeds):
        tick = _tick(key, response.feeds[key], received_ts)
        if tick is not None:
            events.append(tick)
    return events


def _tick(key: str, feed: Any, received_ts: datetime) -> Tick | None:
    volume_today: int | None = None
    oi: float | None = None
    if feed.HasField("fullFeed") and feed.fullFeed.HasField("marketFF"):
        market = feed.fullFeed.marketFF
        ltpc = market.ltpc
        volume_today = int(market.vtt) if market.vtt > 0 else None
        if market.oi > 0 and not key.startswith("NSE_EQ|"):
            oi = float(market.oi)
    elif feed.HasField("fullFeed") and feed.fullFeed.HasField("indexFF"):
        ltpc = feed.fullFeed.indexFF.ltpc  # indices: price only, no volume or OI
    elif feed.HasField("ltpc"):
        ltpc = feed.ltpc
    else:
        return None
    if ltpc.ltt <= 0 or ltpc.ltp <= 0:
        return None
    return Tick(
        instrument_key=key,
        exchange_ts=from_epoch_ms(int(ltpc.ltt)),
        received_ts=received_ts,
        ltp=float(ltpc.ltp),
        ltq=int(ltpc.ltq) if ltpc.ltq > 0 else None,
        volume_today=volume_today,
        oi=oi,
        prev_close=float(ltpc.cp) if ltpc.cp > 0 else None,
    )

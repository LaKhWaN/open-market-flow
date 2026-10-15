from datetime import date, time, timedelta

import pytest

from omf.adapters.base import MarketStatusEvent
from omf.adapters.upstox.feed_decode import FeedDecodeError, decode_message
from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb
from omf.models import Tick
from omf.timeutil import at

D = date(2026, 1, 5)
LTT = at(D, time(9, 15, 5))
RECEIVED = LTT + timedelta(milliseconds=120)
LTT_MS = int(LTT.timestamp() * 1000)


def _full_feed(
    response: object, key: str, *, ltp: float, vtt: int, oi: float, ltq: int = 10, cp: float = 100.0
) -> None:
    market = response.feeds[key].fullFeed.marketFF  # type: ignore[attr-defined]
    market.ltpc.ltp = ltp
    market.ltpc.ltt = LTT_MS
    market.ltpc.ltq = ltq
    market.ltpc.cp = cp
    market.vtt = vtt
    market.oi = oi


def _ltpc_feed(response: object, key: str, *, ltp: float, ltt_ms: int = LTT_MS) -> None:
    feed = response.feeds[key]  # type: ignore[attr-defined]
    feed.ltpc.ltp = ltp
    feed.ltpc.ltt = ltt_ms


def test_full_feed_equity_and_future() -> None:
    response = pb.FeedResponse()
    _full_feed(response, "NSE_FO|900001", ltp=101.5, vtt=5000, oi=250000.0)
    _full_feed(response, "NSE_EQ|TEST0001", ltp=100.25, vtt=12000, oi=0.0)
    events = decode_message(response.SerializeToString(), RECEIVED)
    assert events == [
        Tick("NSE_EQ|TEST0001", LTT, RECEIVED, 100.25, 10, 12000, None, 100.0),
        Tick("NSE_FO|900001", LTT, RECEIVED, 101.5, 10, 5000, 250000.0, 100.0),
    ]


def test_equity_oi_is_none_even_if_nonzero() -> None:
    response = pb.FeedResponse()
    _full_feed(response, "NSE_EQ|TEST0001", ltp=100.0, vtt=1, oi=7.0)
    (tick,) = decode_message(response.SerializeToString(), RECEIVED)
    assert isinstance(tick, Tick) and tick.oi is None


def test_ltpc_only_feed_has_no_volume() -> None:
    response = pb.FeedResponse()
    _ltpc_feed(response, "NSE_EQ|TEST0001", ltp=99.0)
    (tick,) = decode_message(response.SerializeToString(), RECEIVED)
    assert isinstance(tick, Tick)
    assert (tick.ltp, tick.volume_today, tick.ltq, tick.prev_close) == (99.0, None, None, None)


def test_incomplete_feed_dropped() -> None:
    response = pb.FeedResponse()
    _ltpc_feed(response, "NSE_EQ|TEST0001", ltp=99.0, ltt_ms=0)
    assert decode_message(response.SerializeToString(), RECEIVED) == []


def test_market_info_uses_enum_names() -> None:
    response = pb.FeedResponse()
    name = pb.MarketStatus.keys()[0]
    response.marketInfo.segmentStatus["NSE_EQ"] = pb.MarketStatus.Value(name)
    events = decode_message(response.SerializeToString(), RECEIVED)
    assert events == [MarketStatusEvent(received_ts=RECEIVED, segment_status={"NSE_EQ": name})]


def test_garbage_raises_decode_error() -> None:
    with pytest.raises(FeedDecodeError):
        decode_message(b"\xff\xff\xff\xff not protobuf", RECEIVED)


def test_index_full_feed_is_a_tick_without_volume() -> None:
    # Indices subscribed in full mode arrive as fullFeed.indexFF (no volume, no OI).
    response = pb.FeedResponse()
    index = response.feeds["NSE_INDEX|Nifty 50"].fullFeed.indexFF
    index.ltpc.ltp = 22777.85
    index.ltpc.ltt = LTT_MS
    index.ltpc.cp = 22622.7
    (tick,) = decode_message(response.SerializeToString(), RECEIVED)
    assert tick == Tick("NSE_INDEX|Nifty 50", LTT, RECEIVED, 22777.85, None, None, None, 22622.7)

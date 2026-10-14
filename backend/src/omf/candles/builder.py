"""Ticks → finished 1-minute candles (contracts §4 and §6.2).

Lateness is decided from each tick's *effective* receive time = max(received_ts, watermark), where
the watermark is the latest time seen via ticks or advance(). on_tick() returns the tick carrying
that effective time; runners record the returned tick, so replaying a recording makes exactly the
same accept/late decisions as the live run, whatever moments the live timer happened to fire.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle, Tick
from omf.timeutil import ONE_MINUTE, ensure_ist, floor_minute


@dataclass(slots=True)
class _Bucket:
    open: float
    high: float
    low: float
    close: float
    first_ts: datetime
    last_ts: datetime
    max_vtt: int | None
    ltq_sum: int
    oi: float | None
    oi_ts: datetime | None

    @classmethod
    def first(cls, tick: Tick, exchange_ts: datetime) -> _Bucket:
        return cls(
            open=tick.ltp,
            high=tick.ltp,
            low=tick.ltp,
            close=tick.ltp,
            first_ts=exchange_ts,
            last_ts=exchange_ts,
            max_vtt=tick.volume_today,
            ltq_sum=tick.ltq or 0,
            oi=tick.oi,
            oi_ts=exchange_ts if tick.oi is not None else None,
        )

    def add(self, tick: Tick, exchange_ts: datetime) -> None:
        if exchange_ts < self.first_ts:
            self.open, self.first_ts = tick.ltp, exchange_ts
        if exchange_ts >= self.last_ts:
            self.close, self.last_ts = tick.ltp, exchange_ts
        self.high = max(self.high, tick.ltp)
        self.low = min(self.low, tick.ltp)
        if tick.volume_today is not None:
            self.max_vtt = tick.volume_today if self.max_vtt is None else max(self.max_vtt, tick.volume_today)
        self.ltq_sum += tick.ltq or 0
        if tick.oi is not None and (self.oi_ts is None or exchange_ts >= self.oi_ts):
            self.oi, self.oi_ts = tick.oi, exchange_ts


class CandleBuilder:
    def __init__(self, session: SessionWindow, grace_seconds: float) -> None:
        if grace_seconds < 0:
            raise ValueError("grace_seconds must be >= 0")
        self._session = session
        self._grace = timedelta(seconds=grace_seconds)
        self._open: dict[str, dict[datetime, _Bucket]] = {}
        self._baseline: dict[str, int] = {}
        self._watermark: datetime | None = None
        self._seeded_until: datetime | None = None
        self._late = 0
        self._ignored = 0

    @property
    def late_ticks(self) -> int:
        return self._late

    @property
    def ignored_ticks(self) -> int:
        return self._ignored

    @property
    def watermark(self) -> datetime | None:
        return self._watermark

    @property
    def seeded_until(self) -> datetime | None:
        return self._seeded_until

    def seed(self, candles: Iterable[Candle], until: datetime | None = None) -> None:
        if self._watermark is not None or self._open:
            raise RuntimeError("seed() must be called before any tick or advance()")
        latest_end: datetime | None = None
        for candle in candles:
            if candle.interval != "1m":
                raise ValueError(f"seed() takes 1m candles, got {candle.interval}")
            self._baseline[candle.instrument_key] = (
                self._baseline.get(candle.instrument_key, 0) + candle.volume
            )
            end = ensure_ist(candle.ts) + ONE_MINUTE
            latest_end = end if latest_end is None or end > latest_end else latest_end
        boundary = until if until is not None else latest_end
        self._seeded_until = ensure_ist(boundary) if boundary is not None else None

    def on_tick(self, tick: Tick) -> Tick:
        received = ensure_ist(tick.received_ts)
        if self._watermark is not None and received < self._watermark:
            effective = self._watermark
        else:
            effective = received
            self._watermark = received
        if effective != tick.received_ts:
            tick = replace(tick, received_ts=effective)
        exchange_ts = ensure_ist(tick.exchange_ts)
        if not self._session.contains(exchange_ts):
            self._ignored += 1
            return tick
        bucket = floor_minute(exchange_ts)
        seeded = self._seeded_until is not None and bucket < self._seeded_until
        if seeded or effective >= bucket + ONE_MINUTE + self._grace:
            self._late += 1
            return tick
        buckets = self._open.setdefault(tick.instrument_key, {})
        existing = buckets.get(bucket)
        if existing is None:
            buckets[bucket] = _Bucket.first(tick, exchange_ts)
        else:
            existing.add(tick, exchange_ts)
        return tick

    def advance(self, now: datetime) -> list[Candle]:
        now = ensure_ist(now)
        if self._watermark is None or now > self._watermark:
            self._watermark = now
        cutoff = self._watermark
        out: list[Candle] = []
        for key, buckets in self._open.items():
            for start in sorted(b for b in buckets if b + ONE_MINUTE + self._grace <= cutoff):
                out.append(self._emit(key, start, buckets.pop(start)))
        out.sort(key=lambda c: (c.ts, c.instrument_key))
        return out

    def _emit(self, key: str, start: datetime, bucket: _Bucket) -> Candle:
        baseline = self._baseline.get(key)
        if bucket.max_vtt is not None:
            if baseline is not None:
                volume = bucket.max_vtt - baseline
            elif start == self._session.open:
                volume = bucket.max_vtt
            else:
                volume = bucket.ltq_sum
            self._baseline[key] = max(bucket.max_vtt, baseline or 0)
        else:
            volume = bucket.ltq_sum
            if baseline is not None:
                self._baseline[key] = baseline + bucket.ltq_sum
        return Candle(
            instrument_key=key,
            interval="1m",
            ts=start,
            open=bucket.open,
            high=bucket.high,
            low=bucket.low,
            close=bucket.close,
            volume=max(0, volume),
            oi=bucket.oi,
        )

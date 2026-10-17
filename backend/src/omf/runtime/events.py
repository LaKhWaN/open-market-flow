"""In-process pub/sub between runners and SSE clients."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Generic, TypeVar

from omf.engine.types import MarketSnapshot
from omf.runtime.quotes import QuotesOut

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class SnapshotEvent:
    snapshot: MarketSnapshot


@dataclass(frozen=True, slots=True)
class StatusEvent:
    reason: str  # e.g. "connection", "replay", "day_started", "day_closed"


@dataclass(frozen=True, slots=True)
class QuotesEvent:
    """Latest index and stock prices; published at most every market.quotes_interval_seconds."""

    quotes: QuotesOut


RunnerEvent = SnapshotEvent | StatusEvent | QuotesEvent


class _Closed:
    pass


_CLOSED = _Closed()


class Subscription(Generic[T]):
    def __init__(self, hub: Broadcaster[T], maxsize: int) -> None:
        self._hub = hub
        self.queue: asyncio.Queue[T | _Closed] = asyncio.Queue(maxsize)
        self._done = False

    def __aiter__(self) -> Subscription[T]:
        return self

    async def __anext__(self) -> T:
        if self._done:
            raise StopAsyncIteration
        item = await self.queue.get()
        if isinstance(item, _Closed):
            self._done = True
            self._hub._discard(self)
            raise StopAsyncIteration
        return item

    def offer(self, item: T | _Closed) -> None:
        if self.queue.full():
            self.queue.get_nowait()
        self.queue.put_nowait(item)

    def close(self) -> None:
        self._done = True
        self._hub._discard(self)


class Broadcaster(Generic[T]):
    def __init__(self, maxsize: int = 32) -> None:
        self._maxsize = maxsize
        self._subs: list[Subscription[T]] = []

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def subscribe(self) -> Subscription[T]:
        sub = Subscription(self, self._maxsize)
        self._subs.append(sub)
        return sub

    def publish(self, item: T) -> None:
        for sub in list(self._subs):
            sub.offer(item)

    def close(self) -> None:
        for sub in list(self._subs):
            sub.offer(_CLOSED)

    def _discard(self, sub: Subscription[T]) -> None:
        if sub in self._subs:
            self._subs.remove(sub)

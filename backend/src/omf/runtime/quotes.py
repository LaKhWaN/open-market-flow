"""Latest prices for the live strip: configured indices and the universe's equities, straight from ticks.

Prices only. The board's ranks, zones and levels still come from finished 1-minute candles; this just lets
the UI show where price is now, between minutes. Index ticks are never passed to the engine or recorded.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from omf.config.schema import IndexItem
from omf.engine.types import price_digits
from omf.models import Tick


class IndexQuote(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    ltp: float | None
    prev_close: float | None
    change: float | None
    pct: float | None


class QuotesOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: datetime | None
    indices: list[IndexQuote]
    # Last traded price per universe symbol (equity), for live prices on cards.
    prices: dict[str, float]


@dataclass
class _Last:
    ltp: float | None = None
    prev_close: float | None = None


class QuoteBoard:
    def __init__(self, indices: Sequence[IndexItem]) -> None:
        self._indices = list(indices)
        self._index_last = {i.key: _Last() for i in self._indices}
        self._symbol_by_key: dict[str, str] = {}
        self._prices: dict[str, float] = {}
        self._as_of: datetime | None = None
        self._dirty = False

    @property
    def index_keys(self) -> list[str]:
        return [i.key for i in self._indices]

    def is_index(self, key: str) -> bool:
        return key in self._index_last

    def set_symbols(self, symbol_by_equity_key: Mapping[str, str]) -> None:
        """The day's universe (equity instrument key -> symbol); prices of other days are dropped."""
        self._symbol_by_key = dict(symbol_by_equity_key)
        self._prices = {s: p for s, p in self._prices.items() if s in self._symbol_by_key.values()}

    def seed(self, key: str, *, ltp: float | None, prev_close: float | None) -> None:
        """Fill an index from a REST quote (startup / market closed); later ticks override."""
        last = self._index_last.get(key)
        if last is None:
            return
        if ltp is not None:
            last.ltp = ltp
        if prev_close is not None:
            last.prev_close = prev_close
        self._dirty = True

    def on_tick(self, tick: Tick) -> None:
        last = self._index_last.get(tick.instrument_key)
        if last is not None:
            last.ltp = tick.ltp
            if tick.prev_close is not None:
                last.prev_close = tick.prev_close
        else:
            symbol = self._symbol_by_key.get(tick.instrument_key)
            if symbol is None:
                return
            self._prices[symbol] = tick.ltp
        if self._as_of is None or tick.exchange_ts > self._as_of:
            self._as_of = tick.exchange_ts
        self._dirty = True

    def take_dirty(self) -> bool:
        dirty, self._dirty = self._dirty, False
        return dirty

    def snapshot(self) -> QuotesOut:
        quotes = []
        for item in self._indices:
            last = self._index_last[item.key]
            change = last.ltp - last.prev_close if last.ltp is not None and last.prev_close else None
            quotes.append(
                IndexQuote(
                    key=item.key,
                    label=item.label,
                    ltp=last.ltp,
                    prev_close=last.prev_close,
                    change=round(change, price_digits()) if change is not None else None,
                    pct=round(change / last.prev_close * 100, 2)
                    if change is not None and last.prev_close
                    else None,
                )
            )
        return QuotesOut(as_of=self._as_of, indices=quotes, prices=dict(self._prices))

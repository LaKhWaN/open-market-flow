"""QuoteBoard: latest index and stock prices from ticks, for the live price strip (no ranking, no recording)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from omf.config.schema import IndexItem
from omf.models import Tick
from omf.runtime.quotes import QuoteBoard
from tests.fixtures.synthetic import ts

NIFTY = IndexItem(key="NSE_INDEX|Nifty 50", label="NIFTY 50")
VIX = IndexItem(key="NSE_INDEX|India VIX", label="INDIA VIX")
T = ts("09:20")


def tick(key: str, ltp: float, prev: float | None = None, at=T) -> Tick:  # type: ignore[no-untyped-def]
    return Tick(key, at, at, ltp, None, None, None, prev)


def test_indices_keep_order_labels_and_change_from_previous_close() -> None:
    board = QuoteBoard([NIFTY, VIX])
    board.set_symbols({"NSE_EQ|INE1": "ALPHA"})
    assert board.is_index(NIFTY.key) and not board.is_index("NSE_EQ|INE1")
    empty = board.snapshot()
    assert [q.label for q in empty.indices] == ["NIFTY 50", "INDIA VIX"]
    assert empty.indices[0].ltp is None and empty.as_of is None

    board.on_tick(tick(NIFTY.key, 22777.85, 22622.7))
    board.on_tick(tick("NSE_EQ|INE1", 101.5, 100.0, at=T + timedelta(seconds=3)))
    board.on_tick(tick("NSE_FO|FUT1", 102.0))  # futures are not shown
    snap = board.snapshot()
    nifty = snap.indices[0]
    assert (nifty.ltp, nifty.prev_close) == (22777.85, 22622.7)
    assert nifty.change == pytest.approx(155.15) and nifty.pct == pytest.approx(0.69, abs=0.005)
    assert snap.prices == {"ALPHA": 101.5}
    assert snap.as_of == T + timedelta(seconds=3)


def test_prev_close_survives_ticks_without_it_and_seed_fills_gaps() -> None:
    board = QuoteBoard([NIFTY])
    board.seed(NIFTY.key, ltp=22600.0, prev_close=22622.7)
    board.on_tick(tick(NIFTY.key, 22700.0))  # ltpc-only tick: no cp
    q = board.snapshot().indices[0]
    assert (q.ltp, q.prev_close) == (22700.0, 22622.7)


def test_dirty_flag_reports_changes_once() -> None:
    board = QuoteBoard([NIFTY])
    assert board.take_dirty() is False
    board.on_tick(tick(NIFTY.key, 1.0, 1.0))
    assert board.take_dirty() is True
    assert board.take_dirty() is False

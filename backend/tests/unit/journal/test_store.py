"""Trading journal: validation, P&L, store round-trip, summary and per-day P&L."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from omf.journal.store import JournalStore, TradeIn, summarise, trade_pnl
from omf.timeutil import IST

NOW = datetime(2026, 10, 15, 16, 0, tzinfo=IST)


def trade(**kw: object) -> TradeIn:
    base: dict[str, object] = {
        "trade_date": date(2026, 10, 14),
        "symbol": "jswenergy",
        "side": "long",
        "qty": 100,
        "entry": 480.0,
        "exit": 490.0,
        "tag": "zone retest",
        "note": "",
    }
    base.update(kw)
    return TradeIn.model_validate(base)


def test_validation_normalises_and_rejects_bad_input() -> None:
    t = trade(tag="  ", note=" first ")
    assert t.symbol == "JSWENERGY" and t.tag is None and t.note == "first"
    for bad in ({"qty": 0}, {"entry": -1}, {"side": "buy"}, {"symbol": "BAD SYMBOL!"}, {"exit": 0}):
        with pytest.raises(ValidationError):
            trade(**bad)


def test_pnl_by_side_and_open_trades() -> None:
    assert trade_pnl(trade()) == pytest.approx(1000.0)
    assert trade_pnl(trade(side="short")) == pytest.approx(-1000.0)
    assert trade_pnl(trade(exit=None)) is None


def test_store_round_trip_filters_and_tags(tmp_path: Path) -> None:
    store = JournalStore(tmp_path / "journal.duckdb")
    a = store.add(trade(), now=NOW)
    b = store.add(
        trade(
            trade_date=date(2026, 10, 13), symbol="CANBK", side="short", entry=125, exit=124, tag="breakdown"
        ),
        now=NOW,
    )
    store.add(trade(trade_date=date(2026, 10, 1), exit=None, tag=None), now=NOW)

    assert a.id != b.id and a.pnl == pytest.approx(1000.0) and b.pnl == pytest.approx(100.0)
    assert [t.symbol for t in store.trades()] == ["JSWENERGY", "CANBK", "JSWENERGY"]  # newest day first
    assert [t.id for t in store.trades(start=date(2026, 10, 13), end=date(2026, 10, 13))] == [b.id]
    assert [t.id for t in store.trades(tag="zone retest")] == [a.id]
    assert store.tags() == ["breakdown", "zone retest"]

    updated = store.update(a.id, trade(exit=470.0), now=NOW)
    assert updated is not None and updated.pnl == pytest.approx(-1000.0)
    assert store.update(9999, trade(), now=NOW) is None
    assert store.delete(b.id) is True and store.delete(b.id) is False
    store.close()

    reopened = JournalStore(tmp_path / "journal.duckdb")
    assert len(reopened.trades()) == 2
    reopened.close()


def test_summary_and_daily_pnl_count_closed_trades_only(tmp_path: Path) -> None:
    store = JournalStore(tmp_path / "j.duckdb")
    store.add(trade(), now=NOW)  # +1000 on 14th
    store.add(trade(exit=475.0), now=NOW)  # -500 on 14th
    store.add(trade(trade_date=date(2026, 10, 13), exit=None), now=NOW)  # open
    out = summarise(store.trades())
    assert (out.summary.trades, out.summary.closed, out.summary.wins, out.summary.losses) == (3, 2, 1, 1)
    assert out.summary.win_rate == pytest.approx(0.5)
    assert out.summary.net_pnl == pytest.approx(500.0)
    assert [(d.day, d.pnl, d.trades) for d in out.by_day] == [(date(2026, 10, 14), 500.0, 2)]
    store.close()

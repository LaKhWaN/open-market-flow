import gzip
import json
from datetime import date, time

import pytest

from omf.adapters.base import AdapterError
from omf.adapters.upstox.instruments import decode_instrument_file, parse_instruments
from omf.timeutil import at

# Invented rows shaped like the Upstox NSE file. Keys are fake (never real ISINs).
EXPIRY_MS = int(at(date(2026, 1, 27), time(15, 30)).timestamp() * 1000)
EQUITY_ROW = {
    "segment": "NSE_EQ",
    "name": "TEST ONE LTD",
    "exchange": "NSE",
    "isin": "TEST0001",
    "instrument_type": "EQ",
    "instrument_key": "NSE_EQ|TEST0001",
    "lot_size": 1,
    "freeze_quantity": 100000.0,
    "exchange_token": "1",
    "tick_size": 5.0,
    "trading_symbol": "testone",
    "short_name": "Test One",
    "security_type": "NORMAL",
}
FUTURE_ROW = {
    "weekly": False,
    "segment": "NSE_FO",
    "name": "TESTONE",
    "exchange": "NSE",
    "expiry": EXPIRY_MS,
    "instrument_type": "FUT",
    "underlying_symbol": "TESTONE",
    "instrument_key": "NSE_FO|900001",
    "lot_size": 500,
    "freeze_quantity": 10000.0,
    "exchange_token": "900001",
    "minimum_lot": 500,
    "underlying_key": "NSE_EQ|TEST0001",
    "tick_size": 10.0,
    "underlying_type": "EQUITY",
    "trading_symbol": "TESTONE FUT 27 JAN 26",
    "strike_price": 0.0,
}
INDEX_FUTURE_ROW = {**FUTURE_ROW, "instrument_key": "NSE_FO|900002", "underlying_type": "INDEX"}
OPTION_ROW = {**FUTURE_ROW, "instrument_key": "NSE_FO|900003", "instrument_type": "CE"}


def test_parses_equity_and_stock_future_only() -> None:
    parsed = parse_instruments([EQUITY_ROW, FUTURE_ROW, INDEX_FUTURE_ROW, OPTION_ROW])
    assert parsed.skipped == 0
    equity, future = sorted(parsed.instruments, key=lambda i: i.segment)
    assert (equity.instrument_key, equity.symbol, equity.name, equity.segment, equity.instrument_type) == (
        "NSE_EQ|TEST0001",
        "TESTONE",
        "TEST ONE LTD",
        "NSE_EQ",
        "EQ",
    )
    assert equity.expiry is None and equity.underlying_key is None
    assert future.symbol == "TESTONE"
    assert future.expiry == date(2026, 1, 27)
    assert future.underlying_key == "NSE_EQ|TEST0001"
    assert future.lot_size == 500
    assert future.trading_symbol == "TESTONE FUT 27 JAN 26"


def test_bad_rows_are_skipped_not_fatal() -> None:
    broken = {**FUTURE_ROW, "instrument_key": "NSE_FO|900009", "expiry": "soon"}
    missing = {k: v for k, v in EQUITY_ROW.items() if k != "lot_size"}
    parsed = parse_instruments([EQUITY_ROW, broken, missing])
    assert parsed.skipped == 2
    assert [i.instrument_key for i in parsed.instruments] == ["NSE_EQ|TEST0001"]


def test_decode_gzip_and_plain_json() -> None:
    payload = json.dumps([EQUITY_ROW, "junk"]).encode()
    assert decode_instrument_file(gzip.compress(payload)) == [EQUITY_ROW]
    assert decode_instrument_file(payload) == [EQUITY_ROW]


def test_decode_rejects_non_array() -> None:
    with pytest.raises(AdapterError, match="JSON array"):
        decode_instrument_file(gzip.compress(b'{"a": 1}'))

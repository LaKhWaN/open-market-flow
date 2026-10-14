"""Parse the Upstox NSE instrument file (gzipped JSON array, refreshed ~06:00 IST) into Instruments."""

from __future__ import annotations

import gzip
import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from omf.adapters.base import AdapterError
from omf.models import Instrument
from omf.timeutil import from_epoch_ms

log = logging.getLogger(__name__)

NSE_INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
TICK_SIZE_DIVISOR = 100.0  # verified 2026-10-14: file tick_size is in paise (1.0, 5.0, 10.0 ...)
_GZIP_MAGIC = b"\x1f\x8b"


@dataclass(frozen=True, slots=True)
class ParsedInstruments:
    instruments: list[Instrument]
    skipped: int


def decode_instrument_file(raw: bytes) -> list[dict[str, Any]]:
    try:
        text = gzip.decompress(raw) if raw[:2] == _GZIP_MAGIC else raw
        data = json.loads(text)
    except (OSError, ValueError) as exc:
        raise AdapterError(f"instrument file is not valid gzip/JSON: {type(exc).__name__}") from None
    if not isinstance(data, list):
        raise AdapterError("instrument file: expected a JSON array")
    return [row for row in data if isinstance(row, dict)]


def parse_instruments(rows: Iterable[Mapping[str, Any]]) -> ParsedInstruments:
    out: list[Instrument] = []
    skipped = 0
    for row in rows:
        segment, itype = row.get("segment"), row.get("instrument_type")
        try:
            if segment == "NSE_EQ" and itype == "EQ":
                out.append(_equity(row))
            elif segment == "NSE_FO" and itype == "FUT" and row.get("underlying_type") == "EQUITY":
                out.append(_future(row))
        except (KeyError, TypeError, ValueError):
            skipped += 1
    if skipped:
        log.warning("instrument file: skipped %d malformed rows", skipped)
    out.sort(key=lambda i: i.instrument_key)
    return ParsedInstruments(out, skipped)


def _tick(value: Any) -> float:
    tick = float(value) / TICK_SIZE_DIVISOR
    if tick <= 0:
        raise ValueError("tick_size must be positive")
    return tick


def _expiry(value: Any) -> date:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("expiry must be epoch milliseconds")
    return from_epoch_ms(int(value)).date()


def _equity(row: Mapping[str, Any]) -> Instrument:
    trading_symbol = str(row["trading_symbol"]).strip()
    return Instrument(
        instrument_key=str(row["instrument_key"]),
        symbol=trading_symbol.upper(),
        trading_symbol=trading_symbol,
        name=str(row.get("name") or trading_symbol),
        segment="NSE_EQ",
        instrument_type="EQ",
        lot_size=int(row["lot_size"]),
        tick_size=_tick(row["tick_size"]),
        expiry=None,
        underlying_key=None,
    )


def _future(row: Mapping[str, Any]) -> Instrument:
    return Instrument(
        instrument_key=str(row["instrument_key"]),
        symbol=str(row["underlying_symbol"]).strip().upper(),
        trading_symbol=str(row["trading_symbol"]),
        name=str(row.get("name") or row["underlying_symbol"]),
        segment="NSE_FO",
        instrument_type="FUT",
        lot_size=int(row["lot_size"]),
        tick_size=_tick(row["tick_size"]),
        expiry=_expiry(row["expiry"]),
        underlying_key=str(row["underlying_key"]),
    )

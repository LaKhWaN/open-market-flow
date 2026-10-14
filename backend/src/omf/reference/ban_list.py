"""NSE F&O ban list: fetched once per trading day, cached under var/, never fatal.

Failure policy: network/format problem -> use today's cached copy if one exists, else an empty list
with a warning that boards are not filtered. A previous day's cache is never used.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

import httpx

from omf.config.schema import BanListConfig

USER_AGENT = "Mozilla/5.0 (compatible; OpenMarketFlow/0.1; self-hosted)"
_DATE_RE = re.compile(r"(\d{2})-([A-Za-z]{3})-(\d{4})")
_SYMBOL_RE = re.compile(r"[A-Z0-9&\-]+")
_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")

BanSource = Literal["network", "cache", "disabled", "unavailable"]


class BanListParseError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class ParsedBanList:
    trade_date: date | None
    symbols: frozenset[str]


@dataclass(frozen=True, slots=True)
class BanList:
    trade_date: date
    symbols: frozenset[str]
    source: BanSource
    warning: str | None


def _parse_date(match: re.Match[str]) -> date | None:
    day, month, year = match.group(1), match.group(2).upper(), match.group(3)
    if month not in _MONTHS:
        return None
    return date(int(year), _MONTHS.index(month) + 1, int(day))


def parse_ban_list(text: str) -> ParsedBanList:
    stripped = text.lstrip("﻿").strip()
    if stripped.startswith("<"):
        raise BanListParseError(
            "received HTML instead of the ban-list CSV (the site may be blocking automated requests)"
        )
    trade_date: date | None = None
    symbols: set[str] = set()
    for line in stripped.splitlines():
        if trade_date is None and (match := _DATE_RE.search(line)):
            trade_date = _parse_date(match)
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        candidate = parts[1].upper()
        if _SYMBOL_RE.fullmatch(candidate):
            symbols.add(candidate)
    if trade_date is None and not symbols:
        raise BanListParseError("unrecognised ban-list format (no trade date and no symbols)")
    return ParsedBanList(trade_date, frozenset(symbols))


async def fetch_ban_list(
    config: BanListConfig,
    cache_dir: Path,
    trade_date: date,
    *,
    client: httpx.AsyncClient | None = None,
    timeout_seconds: float = 10.0,
) -> BanList:
    if not config.enabled:
        return BanList(trade_date, frozenset(), "disabled", None)
    cache_file = cache_dir / f"fo_secban_{trade_date:%Y%m%d}.csv"
    try:
        text = await _download(config.url, client, timeout_seconds)
        parsed = parse_ban_list(text)
    except (httpx.HTTPError, BanListParseError) as exc:
        return _from_cache(cache_file, trade_date, str(exc) or type(exc).__name__)
    warnings = [w for w in (_date_warning(parsed, trade_date),) if w]
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(text, encoding="utf-8")
    except OSError as exc:
        warnings.append(f"could not cache the ban list: {exc}")
    return BanList(trade_date, parsed.symbols, "network", " ".join(warnings) or None)


async def _download(url: str, client: httpx.AsyncClient | None, timeout_seconds: float) -> str:
    headers = {"User-Agent": USER_AGENT, "Accept": "text/csv,text/plain,*/*"}
    http = client or httpx.AsyncClient(follow_redirects=True)
    try:
        response = await http.get(url, headers=headers, timeout=timeout_seconds)
        response.raise_for_status()
        return response.text
    finally:
        if client is None:
            await http.aclose()


def _date_warning(parsed: ParsedBanList, trade_date: date) -> str | None:
    if parsed.trade_date is None or parsed.trade_date == trade_date:
        return None
    return f"Ban list file is for {parsed.trade_date:%Y-%m-%d}, expected {trade_date:%Y-%m-%d}."


def _from_cache(cache_file: Path, trade_date: date, reason: str) -> BanList:
    if cache_file.is_file():
        try:
            parsed = parse_ban_list(cache_file.read_text(encoding="utf-8"))
        except (OSError, BanListParseError):
            pass
        else:
            return BanList(
                trade_date,
                parsed.symbols,
                "cache",
                f"Could not refresh the F&O ban list ({reason}); using the copy saved earlier today.",
            )
    return BanList(
        trade_date,
        frozenset(),
        "unavailable",
        f"F&O ban list unavailable ({reason}); boards are not filtered for banned stocks today.",
    )

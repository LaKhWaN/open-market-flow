"""Symbol -> sector mapping from data/sectors.csv plus data/sector_overrides.csv (overrides win)."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from pathlib import Path

from omf.reference.errors import ReferenceDataError

UNCLASSIFIED = "Unclassified"
SECTOR_COLUMNS = ("symbol", "sector")
NIFTY_SYMBOL_COLUMN = "Symbol"
NIFTY_INDUSTRY_COLUMN = "Industry"


def normalize_symbol(raw: str) -> str:
    return raw.strip().upper()


def read_sector_csv(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise ReferenceDataError(f"{path}: file not found")
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != SECTOR_COLUMNS:
            raise ReferenceDataError(f"{path}: header must be 'symbol,sector', got {reader.fieldnames}")
        mapping: dict[str, str] = {}
        for row in reader:
            line = reader.line_num
            symbol = normalize_symbol(row["symbol"] or "")
            sector = (row["sector"] or "").strip()
            if not symbol or not sector:
                raise ReferenceDataError(f"{path}: line {line}: symbol and sector must both be set")
            if symbol in mapping:
                raise ReferenceDataError(f"{path}: line {line}: duplicate symbol {symbol}")
            mapping[symbol] = sector
    return mapping


def load_sectors(sectors_path: Path, overrides_path: Path | None = None) -> dict[str, str]:
    mapping = read_sector_csv(sectors_path)
    if overrides_path is not None and overrides_path.is_file():
        mapping.update(read_sector_csv(overrides_path))
    return mapping


def sector_for(symbol: str, mapping: Mapping[str, str]) -> str:
    return mapping.get(normalize_symbol(symbol), UNCLASSIFIED)


def build_sector_rows(nifty_csv: Path, overrides_path: Path | None = None) -> list[tuple[str, str]]:
    """Convert the NSE Nifty 500 constituent CSV (Symbol, Industry columns) into sorted rows."""
    with nifty_csv.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        columns = [c.strip() for c in (reader.fieldnames or [])]
        missing = [c for c in (NIFTY_SYMBOL_COLUMN, NIFTY_INDUSTRY_COLUMN) if c not in columns]
        if missing:
            raise ReferenceDataError(
                f"{nifty_csv}: missing column(s) {missing}; found {columns}. "
                "Check the NSE file format and update NIFTY_SYMBOL_COLUMN / NIFTY_INDUSTRY_COLUMN."
            )
        mapping: dict[str, str] = {}
        for row in reader:
            clean = {key.strip(): (value or "").strip() for key, value in row.items() if key is not None}
            symbol = normalize_symbol(clean[NIFTY_SYMBOL_COLUMN])
            industry = clean[NIFTY_INDUSTRY_COLUMN]
            if symbol and industry:
                mapping[symbol] = industry
    if overrides_path is not None and overrides_path.is_file():
        mapping.update(read_sector_csv(overrides_path))
    return sorted(mapping.items())


def write_sector_csv(path: Path, rows: Iterable[tuple[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(SECTOR_COLUMNS)
        writer.writerows(rows)

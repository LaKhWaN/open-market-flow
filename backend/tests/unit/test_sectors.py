from pathlib import Path

import pytest

from omf.config.loader import repo_root
from omf.reference.errors import ReferenceDataError
from omf.reference.sectors import (
    UNCLASSIFIED,
    build_sector_rows,
    load_sectors,
    read_sector_csv,
    sector_for,
    write_sector_csv,
)


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_load_sectors_normalizes_symbols(tmp_path: Path) -> None:
    path = _write(tmp_path / "sectors.csv", "symbol,sector\n alpha ,Capital Goods\nBETA,Healthcare\n")
    assert load_sectors(path) == {"ALPHA": "Capital Goods", "BETA": "Healthcare"}


def test_duplicate_symbol_rejected_with_line(tmp_path: Path) -> None:
    path = _write(tmp_path / "sectors.csv", "symbol,sector\nALPHA,A\nalpha,B\n")
    with pytest.raises(ReferenceDataError, match=r"line 3: duplicate symbol ALPHA"):
        read_sector_csv(path)


def test_blank_sector_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path / "sectors.csv", "symbol,sector\nALPHA,\n")
    with pytest.raises(ReferenceDataError, match="line 2"):
        read_sector_csv(path)


def test_wrong_header_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path / "sectors.csv", "Symbol,Industry\nALPHA,A\n")
    with pytest.raises(ReferenceDataError, match="header"):
        read_sector_csv(path)


def test_overrides_win_and_missing_overrides_ok(tmp_path: Path) -> None:
    base = _write(tmp_path / "sectors.csv", "symbol,sector\nALPHA,Old\nBETA,Healthcare\n")
    overrides = _write(tmp_path / "overrides.csv", "symbol,sector\nALPHA,New\n")
    assert load_sectors(base, overrides)["ALPHA"] == "New"
    assert load_sectors(base, tmp_path / "missing.csv")["ALPHA"] == "Old"


def test_sector_for_unclassified() -> None:
    mapping = {"ALPHA": "Capital Goods"}
    assert sector_for("alpha", mapping) == "Capital Goods"
    assert sector_for("GAMMA", mapping) == UNCLASSIFIED


# Invented rows; column names follow the NSE Nifty 500 list (verify before running the script).
NIFTY = (
    "﻿Company Name,Industry,Symbol,Series,ISIN Code\n"
    "Alpha Industries Ltd.,Capital Goods,ALPHA,EQ,INE000A00001\n"
    "Beta Pharma Ltd.,Healthcare,BETA,EQ,INE000B00002\n"
    "Gamma Steel Ltd.,Metals & Mining,GAMMA,EQ,INE000C00003\n"
)


def test_build_sector_rows_merges_overrides(tmp_path: Path) -> None:
    nifty = _write(tmp_path / "nifty.csv", NIFTY)
    overrides = _write(tmp_path / "overrides.csv", "symbol,sector\nGAMMA,Metals\nDELTA,Power\n")
    assert build_sector_rows(nifty, overrides) == [
        ("ALPHA", "Capital Goods"),
        ("BETA", "Healthcare"),
        ("DELTA", "Power"),
        ("GAMMA", "Metals"),
    ]


def test_build_sector_rows_reports_missing_columns(tmp_path: Path) -> None:
    nifty = _write(tmp_path / "nifty.csv", "Name,Sector,Ticker\nA,B,C\n")
    with pytest.raises(ReferenceDataError, match=r"missing column.*found"):
        build_sector_rows(nifty)


def test_write_sector_csv_round_trip(tmp_path: Path) -> None:
    out = tmp_path / "sectors.csv"
    write_sector_csv(out, [("ALPHA", "Capital Goods"), ("BETA", "Healthcare")])
    assert out.read_text(encoding="utf-8") == "symbol,sector\nALPHA,Capital Goods\nBETA,Healthcare\n"
    assert read_sector_csv(out) == {"ALPHA": "Capital Goods", "BETA": "Healthcare"}


def test_committed_sector_files_parse() -> None:
    data = repo_root() / "data"
    mapping = load_sectors(data / "sectors.csv", data / "sector_overrides.csv")
    assert all(symbol == symbol.strip().upper() for symbol in mapping)

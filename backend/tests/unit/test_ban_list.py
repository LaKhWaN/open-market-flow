from datetime import date
from pathlib import Path

import httpx
import respx

from omf.config.schema import BanListConfig
from omf.reference.ban_list import fetch_ban_list, parse_ban_list

URL = BanListConfig().url
DAY = date(2026, 10, 13)
# Invented symbols; layout assumed from the NSE archive file (verify, see Task 8 Step 6).
SAMPLE = "Securities in Ban For Trade Date 13-OCT-2026:\n1,ALPHA\n2,BETA&CO\n3,GAMMA-X\n"


def test_parse_sample() -> None:
    parsed = parse_ban_list(SAMPLE)
    assert parsed.trade_date == DAY
    assert parsed.symbols == frozenset({"ALPHA", "BETA&CO", "GAMMA-X"})


def test_parse_skips_header_row_and_handles_nil() -> None:
    assert parse_ban_list("Trade Date 13-OCT-2026\nSr No,Symbol\n1,ALPHA\n").symbols == {"ALPHA"}
    nil = parse_ban_list("Securities in Ban For Trade Date 13-OCT-2026: NIL\n")
    assert nil.symbols == frozenset() and nil.trade_date == DAY


@respx.mock
async def test_fetch_success_writes_cache(tmp_path: Path) -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, text=SAMPLE))
    result = await fetch_ban_list(BanListConfig(), tmp_path, DAY)
    assert result.source == "network"
    assert result.symbols == frozenset({"ALPHA", "BETA&CO", "GAMMA-X"})
    assert result.warning is None
    assert (tmp_path / "fo_secban_20261013.csv").read_text(encoding="utf-8") == SAMPLE


@respx.mock
async def test_network_error_uses_todays_cache(tmp_path: Path) -> None:
    (tmp_path / "fo_secban_20261013.csv").write_text(SAMPLE, encoding="utf-8")
    respx.get(URL).mock(side_effect=httpx.ConnectError("boom"))
    result = await fetch_ban_list(BanListConfig(), tmp_path, DAY)
    assert result.source == "cache"
    assert "ALPHA" in result.symbols
    assert result.warning is not None and "saved earlier today" in result.warning


@respx.mock
async def test_network_error_without_cache_is_unavailable(tmp_path: Path) -> None:
    respx.get(URL).mock(return_value=httpx.Response(403, text="Forbidden"))
    result = await fetch_ban_list(BanListConfig(), tmp_path, DAY)
    assert result.source == "unavailable"
    assert result.symbols == frozenset()
    assert result.warning is not None and "not filtered" in result.warning


@respx.mock
async def test_yesterdays_cache_is_ignored(tmp_path: Path) -> None:
    (tmp_path / "fo_secban_20261012.csv").write_text(SAMPLE, encoding="utf-8")
    respx.get(URL).mock(side_effect=httpx.ConnectError("boom"))
    result = await fetch_ban_list(BanListConfig(), tmp_path, DAY)
    assert result.source == "unavailable" and result.symbols == frozenset()


@respx.mock
async def test_html_block_page_is_unavailable(tmp_path: Path) -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, text="<html><body>Access Denied</body></html>"))
    result = await fetch_ban_list(BanListConfig(), tmp_path, DAY)
    assert result.source == "unavailable"
    assert result.warning is not None and "HTML" in result.warning
    assert not (tmp_path / "fo_secban_20261013.csv").exists()


@respx.mock
async def test_date_mismatch_warns(tmp_path: Path) -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, text=SAMPLE))
    result = await fetch_ban_list(BanListConfig(), tmp_path, date(2026, 10, 14))
    assert result.source == "network"
    assert result.warning is not None and "2026-10-13" in result.warning


async def test_disabled(tmp_path: Path) -> None:
    result = await fetch_ban_list(BanListConfig(enabled=False), tmp_path, DAY)
    assert result.source == "disabled" and result.symbols == frozenset()

from datetime import date

from omf.reference.sectors import UNCLASSIFIED
from omf.reference.universe import build_universe, select_current_future
from tests.fixtures.synthetic import make_instrument

D = date(2026, 1, 27)  # an invented expiry day for these tests


def _fut(symbol: str, expiry: date, n: int) -> object:
    return make_instrument(
        symbol, segment="NSE_FO", key=f"NSE_FO|{symbol}-{n}", expiry=expiry, underlying_key=f"NSE_EQ|{symbol}"
    )


def test_select_current_future_rollover_rules() -> None:
    near, far = _fut("AAA", D, 1), _fut("AAA", date(2026, 2, 24), 2)
    assert select_current_future([far, near], date(2026, 1, 20), "on_expiry_day") is near
    assert select_current_future([far, near], D, "on_expiry_day") is far
    assert select_current_future([far, near], D, "day_after_expiry") is near
    assert select_current_future([near], date(2026, 1, 28), "day_after_expiry") is None


def test_build_universe_joins_sector_ban_and_future() -> None:
    instruments = [
        make_instrument("BBB"),
        make_instrument("AAA"),
        make_instrument("CASHONLY"),
        _fut("AAA", D, 1),
        _fut("AAA", date(2026, 2, 24), 2),
        _fut("BBB", date(2026, 2, 24), 3),
    ]
    build = build_universe(
        instruments,
        date(2026, 1, 20),
        sectors={"AAA": "Banks"},
        banned=frozenset({"BBB"}),
        rollover="on_expiry_day",
    )
    assert [m.symbol for m in build.members] == ["AAA", "BBB"]  # CASHONLY has no future
    aaa, bbb = build.members
    assert aaa.sector == "Banks" and not aaa.banned
    assert aaa.future is not None and aaa.future.instrument_key == "NSE_FO|AAA-1"
    assert bbb.sector == UNCLASSIFIED and bbb.banned
    assert any("sectors.csv" in w and "BBB" in w for w in build.warnings)


def test_future_without_equity_or_live_contract_is_skipped_with_warning() -> None:
    orphan = make_instrument(
        "GHOST", segment="NSE_FO", key="NSE_FO|GHOST-1", expiry=D, underlying_key="NSE_EQ|GHOST"
    )
    expired = _fut("OLD", date(2026, 1, 1), 9)
    build = build_universe(
        [orphan, make_instrument("OLD"), expired], D, sectors={}, banned=frozenset(), rollover="on_expiry_day"
    )
    assert build.members == []
    assert any("NSE_EQ|GHOST" in w for w in build.warnings)
    assert any("OLD" in w and "no unexpired future" in w for w in build.warnings)

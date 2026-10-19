from omf.models import Instrument
from omf.reference.universe import build_fx_universe


def fx(symbol: str) -> Instrument:
    return Instrument(
        instrument_key=f"FX|{symbol}",
        symbol=symbol,
        trading_symbol=symbol,
        name=symbol,
        segment="FX",
        instrument_type="SPOT",
        lot_size=1,
        tick_size=0.00001,
        expiry=None,
        underlying_key=None,
    )


def test_fx_universe_follows_configured_order_with_base_currency_sector() -> None:
    built = build_fx_universe([fx("GBPUSD"), fx("EURUSD"), fx("XAUUSD")], ["EURUSD", "GBPUSD", "XAUUSD"])
    assert [(m.symbol, m.sector, m.future, m.banned) for m in built.members] == [
        ("EURUSD", "EUR", None, False),
        ("GBPUSD", "GBP", None, False),
        ("XAUUSD", "METALS", None, False),
    ]
    assert built.warnings == []


def test_fx_universe_warns_about_missing_symbols() -> None:
    built = build_fx_universe([fx("EURUSD"), fx("GBPUSD.r")], ["EURUSD", "GBPUSD", "XAUUSD"])
    assert [m.symbol for m in built.members] == ["EURUSD"]
    assert built.warnings == ["symbols not offered by this broker: GBPUSD, XAUUSD"]

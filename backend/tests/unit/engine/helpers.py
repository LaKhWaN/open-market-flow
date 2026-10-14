"""Hand-built engine test inputs. Synthetic only — never real market data."""

from __future__ import annotations

from datetime import date, timedelta

from omf.engine.types import LiquidityLevel, OrderBlock, Side, SwingPoint
from omf.models import DayContext, Instrument, UniverseMember
from tests.fixtures.engine import SESSION_DATE, ist

Bar = tuple[float, float, float, float]  # (open, high, low, close)
FIVE_MIN = timedelta(minutes=5)


def eq_key(symbol: str) -> str:
    return f"NSE_EQ|{symbol}"


def fut_key(symbol: str) -> str:
    return f"NSE_FO|{symbol}-FUT"


def member(
    symbol: str, sector: str = "IT", *, banned: bool = False, with_future: bool = True
) -> UniverseMember:
    equity = Instrument(
        instrument_key=eq_key(symbol),
        symbol=symbol,
        trading_symbol=symbol,
        name=f"{symbol} Ltd",
        segment="NSE_EQ",
        instrument_type="EQ",
        lot_size=1,
        tick_size=0.05,
        expiry=None,
        underlying_key=None,
    )
    future = (
        Instrument(
            instrument_key=fut_key(symbol),
            symbol=symbol,
            trading_symbol=f"{symbol} FUT",
            name=f"{symbol} Ltd",
            segment="NSE_FO",
            instrument_type="FUT",
            lot_size=500,
            tick_size=0.05,
            expiry=SESSION_DATE + timedelta(days=21),
            underlying_key=eq_key(symbol),
        )
        if with_future
        else None
    )
    return UniverseMember(
        symbol=symbol, name=f"{symbol} Ltd", sector=sector, equity=equity, future=future, banned=banned
    )


def ctx(
    symbol: str,
    *,
    adr: float | None = 2.0,
    prev_close: float | None = 100.0,
    prev_high: float | None = None,
    prev_low: float | None = None,
    prev_fut_close: float | None = None,
    prev_fut_oi: float | None = None,
    session_date: date = SESSION_DATE,
) -> DayContext:
    return DayContext(
        symbol=symbol,
        session_date=session_date,
        adr=adr,
        adr_sessions_used=35,
        prev_close=prev_close,
        prev_high=prev_high,
        prev_low=prev_low,
        prev_fut_close=prev_fut_close,
        prev_fut_oi=prev_fut_oi,
        warnings=(),
    )


def trend_bars(start: float, step: float, n: int, wick: float = 0.05) -> list[Bar]:
    """n bars moving `step` per bar; open = previous close; symmetric wick."""
    bars: list[Bar] = []
    for i in range(n):
        o = round(start + i * step, 2)
        c = round(o + step, 2)
        bars.append((o, round(max(o, c) + wick, 2), round(min(o, c) - wick, 2), c))
    return bars


def mirror_bars(bars: list[Bar], axis: float = 200.0) -> list[Bar]:
    """Reflect price around `axis`: bullish structure becomes the bearish mirror."""
    return [
        (round(axis - o, 2), round(axis - l, 2), round(axis - h, 2), round(axis - c, 2))
        for o, h, l, c in bars
    ]


def ob(
    direction: Side = "bullish",
    low: float = 98.0,
    high: float = 100.0,
    formed: str = "10:05",
    broken: float = 105.0,
    state: str = "untested",
    symbol: str = "TEST",
) -> OrderBlock:
    formed_at = ist(formed)
    candle_ts = formed_at - 2 * FIVE_MIN
    return OrderBlock(
        id=f"{symbol}-{direction}-{candle_ts:%H%M}",
        direction=direction,
        candle_ts=candle_ts,
        bos_ts=formed_at - FIVE_MIN,
        formed_at=formed_at,
        broken_swing_price=broken,
        zone_low=low,
        zone_high=high,
        displacement="fvg",
        state=state,  # type: ignore[arg-type]
        tested_at=None,
        invalidated_at=None,
    )


def level(
    price: float,
    side: str = "above",
    *,
    kind: str | None = None,
    swept: str | None = None,
    created: str = "09:40",
    symbol: str = "TEST",
) -> LiquidityLevel:
    k = kind or ("swing_high" if side == "above" else "swing_low")
    return LiquidityLevel(
        id=f"{symbol}-{k}-{price}",
        kind=k,  # type: ignore[arg-type]
        side=side,  # type: ignore[arg-type]
        price=price,
        created_at=ist(created),
        swept_at=ist(swept) if swept else None,
        member_ts=[],
    )


def swing(kind: str, price: float, ts: str = "09:25", confirmed: str = "09:40") -> SwingPoint:
    return SwingPoint(kind=kind, ts=ist(ts), price=price, confirmed_at=ist(confirmed))  # type: ignore[arg-type]

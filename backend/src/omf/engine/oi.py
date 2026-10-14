"""Futures OI build-up labels (spec §5.11, contracts §9 rule 13)."""

from __future__ import annotations

from collections.abc import Sequence

from omf.engine.types import OiInfo, OiLabel
from omf.models import Candle

_TABLE: dict[tuple[bool, bool], OiLabel] = {
    (True, True): "long_buildup",
    (False, True): "short_buildup",
    (True, False): "short_covering",
    (False, False): "long_unwinding",
}


def classify_oi(
    future_symbol: str,
    futures_1m: Sequence[Candle],
    prev_fut_close: float | None,
    prev_fut_oi: float | None,
    min_abs_change_pct: float,
) -> OiInfo | None:
    if not futures_1m or not prev_fut_close or not prev_fut_oi:
        return None
    ois = [c.oi for c in futures_1m if c.oi is not None]
    if not ois:
        return None
    oi_chg = (ois[-1] - prev_fut_oi) / prev_fut_oi * 100
    px_chg = (futures_1m[-1].close - prev_fut_close) / prev_fut_close * 100
    if abs(oi_chg) < min_abs_change_pct or px_chg == 0 or oi_chg == 0:
        label: OiLabel = "no_clear_signal"
    else:
        label = _TABLE[(px_chg > 0, oi_chg > 0)]
    return OiInfo(label=label, oi_change_pct=oi_chg, fut_price_change_pct=px_chg, future_symbol=future_symbol)

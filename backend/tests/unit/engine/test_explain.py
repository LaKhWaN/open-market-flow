from pathlib import Path

from omf.engine.explain import BANNED_WORDS, explain_stock, fmt_mult
from omf.engine.types import OiInfo, ReferenceLevels, StrengthResult, VwapInfo
from tests.unit.engine.helpers import ob

BULL = StrengthResult(
    direction="bullish",
    strength=1.8,
    move=16.8,
    up_excursion=20.0,
    down_excursion=4.0,
    open=800.0,
    high=820.0,
    low=796.0,
    last=816.8,
)
BEAR = StrengthResult(
    direction="bearish",
    strength=1.2,
    move=12.0,
    up_excursion=2.0,
    down_excursion=14.0,
    open=800.0,
    high=802.0,
    low=786.0,
    last=788.0,
)
CHOPPY = StrengthResult(
    direction="choppy",
    strength=0.0,
    move=0.0,
    up_excursion=4.0,
    down_excursion=3.0,
    open=800.0,
    high=804.0,
    low=797.0,
    last=801.0,
)
LEVELS = ReferenceLevels(
    invalidation=805.2, next1=820.0, next2=825.5, next_source="liquidity", room_to_risk=0.4
)
NO_LEVELS = ReferenceLevels(invalidation=None, next1=None, next2=None, next_source="none", room_to_risk=None)
VWAP = VwapInfo(vwap=811.0, relation="above", distance_pct=0.72, distance_adr=0.62)
NO_VWAP = VwapInfo(vwap=None, relation="unknown", distance_pct=None, distance_adr=None)
OI = OiInfo(label="long_buildup", oi_change_pct=5.0, fut_price_change_pct=1.0, future_symbol="TEST FUT")


def test_fmt_mult() -> None:
    assert (fmt_mult(5.0), fmt_mult(1.8), fmt_mult(61.0), fmt_mult(0.04)) == ("5", "1.8", "61", "0")


def test_bullish_full_explanation() -> None:
    zone = ob("bullish", 805.2, 807.4, formed="10:15", broken=811.9)
    lines = explain_stock(
        strength=BULL, adr=9.33, k=2.0, direction="bullish", active_zone=zone, levels=LEVELS, vwap=VWAP, oi=OI
    )
    assert lines == [
        "Up 2.1% from open, 1.8× its average daily range, move is one-sided (up-excursion 5× down-excursion).",
        "Bullish order block 805.20–807.40 formed 10:15 after a 5-min close above 811.90.",
        "Invalidated on a 5-min close below 805.20.",
        "Next reference levels: 820.00, 825.50 (room-to-risk 0.4).",
        "Price is 0.72% above VWAP (0.6 ADR).",
        "Futures: long build-up (OI +5.0%, futures price +1.0%).",
    ]


def test_tested_zone_sentence() -> None:
    zone = ob("bullish", 805.2, 807.4, formed="10:15", broken=811.9, state="tested")
    lines = explain_stock(
        strength=BULL,
        adr=9.33,
        k=2.0,
        direction="bullish",
        active_zone=zone,
        levels=NO_LEVELS,
        vwap=NO_VWAP,
        oi=None,
    )
    assert "Price has traded into the zone since it formed." in lines


def test_bearish_mirror() -> None:
    zone = ob("bearish", 792.0, 794.5, formed="11:00", broken=790.0)
    lines = explain_stock(
        strength=BEAR,
        adr=10.0,
        k=2.0,
        direction="bearish",
        active_zone=zone,
        levels=NO_LEVELS,
        vwap=NO_VWAP,
        oi=None,
    )
    assert lines == [
        "Down 1.5% from open, 1.2× its average daily range, move is one-sided (down-excursion 7× up-excursion).",
        "Bearish order block 792.00–794.50 formed 11:00 after a 5-min close below 790.00.",
        "Invalidated on a 5-min close above 794.50.",
    ]


def test_no_active_zone_and_no_clear_oi() -> None:
    oi = OiInfo(
        label="no_clear_signal", oi_change_pct=0.5, fut_price_change_pct=0.2, future_symbol="TEST FUT"
    )
    lines = explain_stock(
        strength=BULL,
        adr=None,
        k=2.0,
        direction="bullish",
        active_zone=None,
        levels=NO_LEVELS,
        vwap=NO_VWAP,
        oi=oi,
    )
    assert lines == [
        "Up 2.1% from open, average daily range unavailable, move is one-sided (up-excursion 5× down-excursion).",
        "No active bullish order block.",
        "Futures: no clear OI signal.",
    ]


def test_choppy() -> None:
    lines = explain_stock(
        strength=CHOPPY,
        adr=10.0,
        k=2.0,
        direction=None,
        active_zone=None,
        levels=NO_LEVELS,
        vwap=NO_VWAP,
        oi=None,
    )
    assert lines == ["No one-sided move yet: up-excursion 4.00, down-excursion 3.00, price above the open."]


def test_zero_opposite_excursion() -> None:
    s = StrengthResult(
        direction="bullish",
        strength=1.0,
        move=10.0,
        up_excursion=10.0,
        down_excursion=0.0,
        open=100.0,
        high=110.0,
        low=100.0,
        last=110.0,
    )
    line = explain_stock(
        strength=s, adr=10.0, k=2.0, direction=None, active_zone=None, levels=NO_LEVELS, vwap=NO_VWAP, oi=None
    )[0]
    assert line.endswith("move is one-sided (no down-excursion).")


def test_explanations_never_use_banned_words() -> None:
    zone_b = ob("bullish", 805.2, 807.4, formed="10:15", broken=811.9, state="tested")
    zone_s = ob("bearish", 792.0, 794.5, formed="11:00", broken=790.0)
    outputs = [
        explain_stock(
            strength=BULL,
            adr=9.33,
            k=2.0,
            direction="bullish",
            active_zone=zone_b,
            levels=LEVELS,
            vwap=VWAP,
            oi=OI,
        ),
        explain_stock(
            strength=BEAR,
            adr=10.0,
            k=2.0,
            direction="bearish",
            active_zone=zone_s,
            levels=LEVELS,
            vwap=VWAP,
            oi=OI,
        ),
        explain_stock(
            strength=CHOPPY,
            adr=10.0,
            k=2.0,
            direction=None,
            active_zone=None,
            levels=NO_LEVELS,
            vwap=NO_VWAP,
            oi=None,
        ),
    ]
    for lines in outputs:
        for line in lines:
            assert not BANNED_WORDS.search(line), line


def test_methodology_template_has_no_banned_words() -> None:
    template = Path(__file__).parents[3] / "src" / "omf" / "methodology" / "template.md.j2"
    text = template.read_text(encoding="utf-8")
    assert not BANNED_WORDS.search(text), BANNED_WORDS.findall(text)

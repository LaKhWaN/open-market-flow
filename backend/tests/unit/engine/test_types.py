import math

import pytest
from pydantic import ValidationError

from omf.engine.types import (
    Breadth,
    MarketSnapshot,
    Quality,
    StrengthResult,
    VwapInfo,
)
from tests.fixtures.engine import ist


def _strength() -> StrengthResult:
    return StrengthResult(
        direction="bullish",
        strength=1.23456,
        move=2.345678,
        up_excursion=3.0,
        down_excursion=0.5,
        open=100.004,
        high=103.0,
        low=99.5,
        last=102.345678,
    )


def test_prices_round_to_two_and_ratios_to_three_decimals() -> None:
    s = _strength()
    assert s.strength == 1.235
    assert s.move == 2.35
    assert s.open == 100.0
    assert s.last == 102.35


def test_negative_zero_is_normalised() -> None:
    v = VwapInfo(vwap=100.0, relation="at", distance_pct=-0.001, distance_adr=-0.0001)
    assert v.distance_pct == 0.0
    assert math.copysign(1.0, v.distance_pct) == 1.0
    assert v.distance_adr is not None and math.copysign(1.0, v.distance_adr) == 1.0


def test_quality_total_rounds_to_one_decimal() -> None:
    assert Quality(total=52.4999, components=[]).total == 52.5


def test_models_are_frozen() -> None:
    s = _strength()
    with pytest.raises(ValidationError):
        s.strength = 2.0  # type: ignore[misc]


def test_json_is_byte_stable() -> None:
    def snap() -> MarketSnapshot:
        return MarketSnapshot(
            as_of=ist("10:00"),
            mode="replay",
            breadth=Breadth(up=1, down=0, unchanged=0, bullish=1, bearish=0, choppy=0, majority="up"),
            sectors=[],
            bullish=[],
            bearish=[],
            map=[],
            banned=[],
            excluded={},
        )

    assert snap().model_dump_json() == snap().model_dump_json()

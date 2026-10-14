from types import SimpleNamespace

import pytest

from omf.engine.quality import (
    QualityParams,
    compute_quality,
    market_alignment,
    oi_confirmation,
    room_to_risk_value,
    sector_alignment,
    strength_percentile,
    zone_proximity,
)
from tests.unit.engine.helpers import ob

WEIGHTS = {
    "strength": 0.30,
    "market_alignment": 0.15,
    "sector_alignment": 0.15,
    "zone_proximity": 0.15,
    "room_to_risk": 0.15,
    "oi_confirmation": 0.10,
}
PARAMS = QualityParams(
    WEIGHTS, sector_full_scale=0.5, zone_proximity_max_adr=0.5, room_to_risk_floor=0.5, room_to_risk_cap=2.0
)
ZONE = ob("bullish", 98.0, 100.0)


def test_strength_percentile() -> None:
    assert strength_percentile(1.0, [0.0, 0.5, 1.0, 1.5]) == 0.75
    assert strength_percentile(1.0, []) == 0.0


@pytest.mark.parametrize(
    ("direction", "majority", "value"),
    [
        ("bullish", "up", 1.0),
        ("bullish", "mixed", 0.5),
        ("bullish", "down", 0.0),
        ("bearish", "down", 1.0),
        ("bearish", "up", 0.0),
    ],
)
def test_market_alignment(direction: str, majority: str, value: float) -> None:
    assert market_alignment(direction, majority) == value  # type: ignore[arg-type]


def test_sector_alignment() -> None:
    assert sector_alignment("bullish", 0.25, 0.5) == 0.5
    assert sector_alignment("bullish", 0.8, 0.5) == 1.0
    assert sector_alignment("bullish", -0.3, 0.5) == 0.0
    assert sector_alignment("bearish", -0.25, 0.5) == 0.5
    assert sector_alignment("bullish", None, 0.5) == 0.0
    assert sector_alignment("bullish", 0.0, 0.5) == 0.0


def test_zone_proximity() -> None:
    assert zone_proximity(101.0, None, 5.0, 0.5) == 0.0
    assert zone_proximity(99.0, ZONE, 5.0, 0.5) == 1.0
    assert zone_proximity(101.25, ZONE, 5.0, 0.5) == 0.5  # 1.25 from edge, band 2.5
    assert zone_proximity(104.0, ZONE, 5.0, 0.5) == 0.0
    assert zone_proximity(96.75, ZONE, 5.0, 0.5) == 0.5  # below the zone
    assert zone_proximity(101.0, ZONE, None, 0.5) == 0.0


def test_room_to_risk_value() -> None:
    assert room_to_risk_value(None, 0.5, 2.0) == 0.0
    assert room_to_risk_value(2.0, 0.5, 2.0) == 1.0
    assert room_to_risk_value(3.0, 0.5, 2.0) == 1.0
    assert room_to_risk_value(0.5, 0.5, 2.0) == 0.0
    assert room_to_risk_value(1.25, 0.5, 2.0) == 0.5


def test_oi_confirmation() -> None:
    assert oi_confirmation("bullish", "long_buildup") == 1.0
    assert oi_confirmation("bullish", "short_covering") == 1.0
    assert oi_confirmation("bullish", "short_buildup") == 0.0
    assert oi_confirmation("bullish", None) == 0.0
    assert oi_confirmation("bearish", "long_unwinding") == 1.0
    assert oi_confirmation("bearish", "short_buildup") == 1.0
    assert oi_confirmation("bearish", "no_clear_signal") == 0.0


def test_total_and_breakdown() -> None:
    q = compute_quality(
        direction="bullish",
        strength=1.0,
        universe_strengths=[0.0, 0.5, 1.0, 1.5],
        majority="mixed",
        sector_score=0.25,
        last=101.25,
        active_zone=ZONE,
        adr=5.0,
        room_to_risk=1.25,
        oi_label="short_buildup",
        params=PARAMS,
    )
    assert q.total == 52.5
    assert [(c.name, c.value, c.weight) for c in q.components] == [
        ("strength", 0.75, 0.3),
        ("market_alignment", 0.5, 0.15),
        ("sector_alignment", 0.5, 0.15),
        ("zone_proximity", 0.5, 0.15),
        ("room_to_risk", 0.5, 0.15),
        ("oi_confirmation", 0.0, 0.1),
    ]
    assert q.components[0].contribution == 22.5
    assert all(c.note for c in q.components)


def test_perfect_score_is_100() -> None:
    q = compute_quality(
        direction="bullish",
        strength=2.0,
        universe_strengths=[2.0],
        majority="up",
        sector_score=1.0,
        last=99.0,
        active_zone=ZONE,
        adr=5.0,
        room_to_risk=2.0,
        oi_label="long_buildup",
        params=PARAMS,
    )
    assert q.total == 100.0


def test_params_from_config_object() -> None:
    weights = SimpleNamespace(model_dump=lambda: WEIGHTS)
    cfg = SimpleNamespace(
        weights=weights,
        sector_full_scale=0.5,
        zone_proximity_max_adr=0.5,
        room_to_risk_floor=0.5,
        room_to_risk_cap=2.0,
    )
    assert QualityParams.from_config(cfg) == PARAMS

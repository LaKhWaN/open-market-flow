from omf.engine.breadth import BreadthItem, compute_breadth


def _items(up: int, down: int, unchanged: int = 0) -> list[BreadthItem]:
    return (
        [BreadthItem(101.0, 100.0, "bullish")] * up
        + [BreadthItem(99.0, 100.0, "bearish")] * down
        + [BreadthItem(100.0, 100.0, "choppy")] * unchanged
    )


def test_counts_and_up_majority() -> None:
    b = compute_breadth(_items(6, 4, 1), mixed_band=0.10)
    assert (b.up, b.down, b.unchanged) == (6, 4, 1)
    assert (b.bullish, b.bearish, b.choppy) == (6, 4, 1)
    assert b.majority == "up"  # (6-4)/10 = 0.20 >= 0.10


def test_narrow_lead_is_mixed() -> None:
    assert compute_breadth(_items(52, 48), mixed_band=0.10).majority == "mixed"  # 0.04 < 0.10


def test_down_majority() -> None:
    assert compute_breadth(_items(3, 7), mixed_band=0.10).majority == "down"


def test_no_movers_is_mixed() -> None:
    assert compute_breadth(_items(0, 0, 5), mixed_band=0.10).majority == "mixed"


def test_unchanged_uses_two_decimal_rounding() -> None:
    b = compute_breadth([BreadthItem(100.004, 100.0, "choppy")], mixed_band=0.10)
    assert (b.up, b.down, b.unchanged) == (0, 0, 1)


def test_missing_values_are_skipped() -> None:
    b = compute_breadth(
        [BreadthItem(None, 100.0, None), BreadthItem(101.0, None, "bullish")], mixed_band=0.10
    )
    assert (b.up, b.down, b.unchanged, b.bullish) == (0, 0, 0, 1)

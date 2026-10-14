from omf.engine.board import RankCandidate, Ranked, previous_ranks, rank_side
from omf.engine.types import BoardRow, Breadth, MarketSnapshot
from tests.fixtures.engine import ist

CANDS = [
    RankCandidate("A", "bullish", 2.0, 3.0, False),
    RankCandidate("B", "bullish", 2.0, 4.0, False),
    RankCandidate("C", "bullish", 2.0, -4.0, False),
    RankCandidate("D", "bullish", 1.0, 1.0, False),
    RankCandidate("E", "bullish", 3.0, 5.0, True),
    RankCandidate("X", "bearish", 1.5, -2.0, False),
    RankCandidate("Y", "choppy", 0.0, 0.0, False),
]


def test_order_tiebreak_and_banned_exclusion() -> None:
    out = rank_side(CANDS, "bullish", {}, size=20, highlight_top_n=10, exclude_banned=True)
    assert [r.symbol for r in out] == ["B", "C", "A", "D"]  # strength, then |%|, then symbol
    assert [r.rank for r in out] == [1, 2, 3, 4]


def test_banned_included_when_configured() -> None:
    out = rank_side(CANDS, "bullish", {}, size=20, highlight_top_n=10, exclude_banned=False)
    assert out[0].symbol == "E"


def test_size_limit() -> None:
    assert [r.symbol for r in rank_side(CANDS, "bullish", {}, 2, 10, True)] == ["B", "C"]


def test_rank_change_and_new_in_top() -> None:
    out = rank_side(CANDS, "bullish", {"A": 1, "B": 3}, size=20, highlight_top_n=2, exclude_banned=True)
    assert out == [
        Ranked("B", 1, 2, True),  # moved up 3 → 1, entered top 2
        Ranked("C", 2, None, True),  # new on board, in top 2
        Ranked("A", 3, -2, False),  # dropped 1 → 3
        Ranked("D", 4, None, False),
    ]


def test_bearish_side_only_bearish() -> None:
    assert [r.symbol for r in rank_side(CANDS, "bearish", {}, 20, 10, True)] == ["X"]


def test_previous_ranks_from_snapshot() -> None:
    row = BoardRow(
        rank=4,
        rank_change=None,
        new_in_top=False,
        symbol="A",
        name="A Ltd",
        sector="IT",
        ltp=1.0,
        pct_change=1.0,
        strength=1.0,
        setup_label=None,
        quality=None,
        spark=[],
    )
    snap = MarketSnapshot(
        as_of=ist("10:00"),
        mode="replay",
        breadth=Breadth(up=0, down=0, unchanged=0, bullish=0, bearish=0, choppy=0, majority="mixed"),
        sectors=[],
        bullish=[row],
        bearish=[],
        map=[],
        banned=[],
        excluded={},
    )
    assert previous_ranks(snap, "bullish") == {"A": 4}
    assert previous_ranks(snap, "bearish") == {}
    assert previous_ranks(None, "bullish") == {}

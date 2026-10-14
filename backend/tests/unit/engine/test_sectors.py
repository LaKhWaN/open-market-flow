from omf.engine.sectors import SectorItem, compute_sector_flow

ITEMS = [
    SectorItem("IT", 1.0, 2.0),
    SectorItem("IT", 0.5, 1.0),
    SectorItem("BANK", -1.0, -2.0),
    SectorItem("BANK", 0.0, 0.0),
    SectorItem("AUTO", 0.2, 0.5),
    SectorItem("AUTO", None, None),  # no ADR: counted, not scored
    SectorItem("PHARMA", -0.1, -0.2),
]


def test_scores_ranks_and_counts() -> None:
    rows = compute_sector_flow(ITEMS, leading_count=1, lagging_count=1)
    assert [(r.sector, r.score, r.rank, r.count) for r in rows] == [
        ("IT", 0.75, 1, 2),
        ("AUTO", 0.2, 2, 2),
        ("PHARMA", -0.1, 3, 1),
        ("BANK", -0.5, 4, 2),
    ]
    assert rows[0].avg_pct_change == 1.5


def test_leading_and_lagging_tags() -> None:
    tags = {r.sector: r.tag for r in compute_sector_flow(ITEMS, leading_count=1, lagging_count=1)}
    assert tags == {"IT": "leading", "AUTO": "neutral", "PHARMA": "neutral", "BANK": "lagging"}


def test_leading_requires_positive_and_lagging_negative_score() -> None:
    tags = {r.sector: r.tag for r in compute_sector_flow(ITEMS, leading_count=3, lagging_count=3)}
    assert tags == {"IT": "leading", "AUTO": "leading", "PHARMA": "lagging", "BANK": "lagging"}


def test_sector_with_no_scored_members_scores_zero() -> None:
    rows = compute_sector_flow([SectorItem("METAL", None, None)], 3, 3)
    assert (rows[0].score, rows[0].avg_pct_change, rows[0].tag) == (0.0, 0.0, "neutral")

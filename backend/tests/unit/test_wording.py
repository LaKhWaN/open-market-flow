from omf.wording import find_banned_terms


def test_finds_banned_terms_case_insensitive() -> None:
    assert find_banned_terms("Buy now, SELL later") == ["buy", "sell"]
    assert find_banned_terms("a sure-shot target") == ["sure-shot", "target"]
    assert find_banned_terms("Not a recommendation") == ["recommend"]
    assert find_banned_terms("institutional flows") == ["institution"]


def test_inflections_are_caught() -> None:
    assert find_banned_terms("buyers and sellers hit targets") == ["buy", "sell", "target"]


def test_neutral_text_passes() -> None:
    text = "Bullish zone 836.20-838.40. Invalidation level 836.20. Next reference level 845.00."
    assert find_banned_terms(text) == []

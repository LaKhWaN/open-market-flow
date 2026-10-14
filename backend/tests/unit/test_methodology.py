from pathlib import Path

from typer.testing import CliRunner

from omf.cli import app
from omf.config.loader import default_config_dir, repo_root
from omf.config.schema import (
    AdrConfig,
    AppConfig,
    BoardConfig,
    OiConfig,
    OrderBlocksConfig,
    ScoringConfig,
    StrengthConfig,
)
from omf.methodology.generate import render_methodology
from omf.wording import find_banned_terms

HEADINGS = [
    "## 1. Session and point-in-time rules",
    "## 2. Universe",
    "## 3. Average daily range (ADR)",
    "## 4. Strength score",
    "## 5. Boards",
    "## 6. Breadth",
    "## 7. Sector flow",
    "## 8. Swing points",
    "## 9. Order blocks",
    "## 10. Liquidity levels",
    "## 11. Reference levels",
    "## 12. VWAP",
    "## 13. Open-interest build-up labels",
    "## 14. Setup-quality score",
    "## 15. Freshness",
    "## 16. Wording",
]


def test_render_contains_every_section() -> None:
    text = render_methodology(ScoringConfig(), AppConfig())
    for heading in HEADINGS:
        assert heading in text, heading


def test_render_uses_config_values() -> None:
    text = render_methodology(
        ScoringConfig(strength=StrengthConfig(k=3.5), board=BoardConfig(size=15)), AppConfig()
    )
    assert "K = 3.5" in text
    assert "top 15 bullish stocks" in text
    assert "09:15 to 15:30 IST" in text


def test_render_is_deterministic() -> None:
    assert render_methodology(ScoringConfig(), AppConfig()) == render_methodology(
        ScoringConfig(), AppConfig()
    )


def test_no_banned_terms_in_any_variant() -> None:
    variants = [
        ScoringConfig(),
        ScoringConfig(
            adr=AdrConfig(method="close_open"),
            order_blocks=OrderBlocksConfig(zone="body"),
            oi=OiConfig(rollover="day_after_expiry"),
            board=BoardConfig(exclude_banned=False),
        ),
    ]
    for scoring in variants:
        assert find_banned_terms(render_methodology(scoring, AppConfig())) == []


def test_cli_check_passes_for_committed_doc() -> None:
    result = CliRunner().invoke(
        app,
        [
            "methodology",
            "--config-dir",
            str(default_config_dir()),
            "--check",
            "--output",
            str(repo_root() / "docs" / "methodology.md"),
        ],
    )
    assert result.exit_code == 0, result.output


def test_cli_check_fails_when_stale(tmp_path: Path) -> None:
    stale = tmp_path / "methodology.md"
    stale.write_text("old\n", encoding="utf-8")
    result = CliRunner().invoke(
        app, ["methodology", "--config-dir", str(default_config_dir()), "--check", "--output", str(stale)]
    )
    assert result.exit_code == 1
    assert "out of date" in result.output


def test_cli_writes_output(tmp_path: Path) -> None:
    out = tmp_path / "methodology.md"
    result = CliRunner().invoke(
        app, ["methodology", "--config-dir", str(default_config_dir()), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    assert out.read_text(encoding="utf-8") == render_methodology(ScoringConfig(), AppConfig())


def test_render_documents_zone_statistics() -> None:
    text = render_methodology(ScoringConfig(), AppConfig())
    assert "## 17. Zone statistics (your recordings)" in text
    assert "fewer than 30 held-or-invalidated zones" in text
    assert find_banned_terms(text) == []

"""Consistency checks for user-facing docs (Plan 06)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REDIRECT_URI = "http://127.0.0.1:8000/api/broker/callback"
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def shipped_docs() -> list[Path]:
    docs = [p for p in ROOT.glob("*.md") if p.name != "open-market-flow.md"]
    docs += [p for p in (ROOT / "docs" / "setup").glob("*.md")]
    docs += [p for p in [ROOT / "docs" / "architecture.md"] if p.exists()]
    docs += list((ROOT / ".github").rglob("*.md"))
    return sorted(docs)


README_SECTIONS = [
    "## What it is",
    "## What it is not",
    "## Quick start",
    "## Daily use",
    "## Replay",
    "## Configuration",
    "## Accessing from your phone (optional, LAN)",
    "## Data, privacy and redistribution",
    "## FAQ",
    "## Development",
    "## Disclaimer",
    "## License",
]


@pytest.mark.parametrize("heading", README_SECTIONS)
def test_readme_has_section(heading: str) -> None:
    assert heading in read("README.md").splitlines()


def test_readme_documents_the_one_command_paths() -> None:
    text = read("README.md")
    assert "docker compose -f docker-compose.yml -f compose.fake.yaml up --build" in text
    assert "docker compose up -d --build" in text
    assert "docker compose run --rm backend omf prepare" in text
    assert "docs/setup/upstox.md" in text
    assert "DISCLAIMER.md" in text


@pytest.mark.parametrize("doc", shipped_docs(), ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(doc: Path) -> None:
    for target in LINK.findall(doc.read_text(encoding="utf-8")):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        path = target.split("#", 1)[0]
        assert (doc.parent / path).exists(), f"{doc.relative_to(ROOT)} links to missing {target}"


@pytest.mark.parametrize("doc", shipped_docs(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_placeholder_markers(doc: Path) -> None:
    text = doc.read_text(encoding="utf-8")
    for marker in ("TODO", "TBD", "FIXME", "lorem ipsum", "XXX"):
        assert marker not in text, f"{doc.relative_to(ROOT)} contains {marker}"


UPSTOX_OFFICIAL_LINKS = [
    "https://upstox.com/developer/api-documentation/authentication/",
    "https://upstox.com/developer/api-documentation/analytics-token/",
    "https://upstox.com/developer/api-documentation/v3/get-market-data-feed/",
    "https://upstox.com/developer/api-documentation/rate-limiting/",
    "https://upstox.com/developer/api-documentation/instruments/",
]


def test_upstox_guide_redirect_uri_and_expiry() -> None:
    text = read("docs/setup/upstox.md")
    assert REDIRECT_URI in text
    assert "03:30" in text
    assert "UPSTOX_ANALYTICS_TOKEN" in text
    assert "## Troubleshooting" in text


@pytest.mark.parametrize("url", UPSTOX_OFFICIAL_LINKS)
def test_upstox_guide_links_official_docs(url: str) -> None:
    assert url in read("docs/setup/upstox.md")


def test_redirect_uri_port_matches_compose_default() -> None:
    assert '"${OMF_BIND:-127.0.0.1}:${OMF_PORT:-8000}:8080"' in read("docker-compose.yml")


def test_disclaimer_core_statements() -> None:
    text = read("DISCLAIMER.md")
    for phrase in ("not investment advice", "SEBI", "chart interpretation", "personal use", "AS IS"):
        assert phrase in text, phrase


def test_contributing_rules() -> None:
    text = read("CONTRIBUTING.md")
    for phrase in (
        "synthetic",
        "scripts/guard_repo.sh",
        "omf methodology",
        "MarketDataAdapter",
        "Never invent API fields",
        "no-lookahead",
    ):
        assert phrase in text, phrase
    for banned in ('"buy"', '"sell"', '"target"', '"sure-shot"', '"recommendation"'):
        assert banned in text, f"wording rules must list {banned}"


def test_notice_keeps_lightweight_charts_attribution() -> None:
    text = read("NOTICE")
    assert "TradingView Lightweight Charts" in text
    assert "https://www.tradingview.com/" in text


def test_security_policy_reporting_channel() -> None:
    text = read("SECURITY.md")
    assert "Report a vulnerability" in text
    assert "127.0.0.1" in text


def test_pr_template_has_data_and_secret_checkboxes() -> None:
    text = read(".github/pull_request_template.md")
    assert "- [ ] No market data committed" in text
    assert "- [ ] No API keys, tokens or `.env` committed" in text
    assert "docs/methodology.md" in text


@pytest.mark.parametrize("name", ["bug_report.yml", "feature_request.yml", "methodology.yml"])
def test_issue_templates_warn_about_secrets_and_data(name: str) -> None:
    import yaml  # provided by the backend env (pyyaml)

    form = yaml.safe_load(read(f".github/ISSUE_TEMPLATE/{name}"))
    assert form["name"] and form["description"] and form["body"]
    text = read(f".github/ISSUE_TEMPLATE/{name}")
    assert "token" in text.lower()
    assert "market data" in text.lower()


def test_architecture_doc_covers_modules_and_rules() -> None:
    text = read("docs/architecture.md")
    for module in ("adapters/", "candles/", "history/", "recorder/", "engine/", "runtime/", "api/", "market_calendar/", "reference/"):
        assert module in text, module
    for phrase in ("live and replay", "bucket start", "127.0.0.1", "nginx"):
        assert phrase in text.lower() or phrase in text, phrase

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

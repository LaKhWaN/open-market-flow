"""Tests for scripts/changelog_section.py (Plan 06)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "changelog_section.py"

SAMPLE = """# Changelog

## [Unreleased]

### Added
- Something new.

## [0.2.0] - 2026-12-01

### Fixed
- A bug.

## [0.1.0] - 2026-11-02

### Added
- First release.
"""


def run(tmp_path: Path, version: str, text: str = SAMPLE) -> subprocess.CompletedProcess[str]:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(text, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), version, "--file", str(changelog)], capture_output=True, text=True
    )


def test_middle_section(tmp_path: Path) -> None:
    result = run(tmp_path, "0.2.0")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "### Fixed\n- A bug.\n"


def test_last_section(tmp_path: Path) -> None:
    result = run(tmp_path, "0.1.0")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "### Added\n- First release.\n"


def test_accepts_leading_v(tmp_path: Path) -> None:
    assert run(tmp_path, "v0.1.0").stdout == "### Added\n- First release.\n"


def test_missing_version_fails(tmp_path: Path) -> None:
    result = run(tmp_path, "9.9.9")
    assert result.returncode == 1
    assert "9.9.9" in result.stderr


def test_empty_section_fails(tmp_path: Path) -> None:
    result = run(tmp_path, "1.0.0", "# Changelog\n\n## [1.0.0] - 2027-01-01\n\n## [0.9.0] - 2026-01-01\n- x\n")
    assert result.returncode == 1
    assert "empty" in result.stderr


@pytest.mark.parametrize("version", ["Unreleased"])
def test_unreleased_is_extractable(tmp_path: Path, version: str) -> None:
    assert "Something new." in run(tmp_path, version).stdout

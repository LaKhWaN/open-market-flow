"""Self-tests for repository guard scripts (Plan 06)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / "scripts" / "guard_repo.sh"


def make_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    return repo


def run_guard(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(GUARD)], cwd=repo, capture_output=True, text=True)


def test_clean_repo_passes(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {
            "README.md": "hello\n",
            ".env.example": "UPSTOX_API_KEY=\n",
            "backend/tests/fixtures/synthetic.py": 'KEY = "NSE_EQ|SYN000000001"\n',
        },
    )
    result = run_guard(repo)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "path",
    [
        "var/recordings/2026-10-12/ticks/part-091500.parquet",
        "backend/tests/fixtures/day.parquet",
        "var/omf.duckdb",
        "data/cache.duckdb",
        "var-fake/omf.duckdb.wal",
        ".env",
        "backend/.env",
        "var/tokens.json",
        "tokens.json",
    ],
)
def test_tracked_runtime_or_secret_files_fail(tmp_path: Path, path: str) -> None:
    repo = make_repo(tmp_path, {path: "x"})
    result = run_guard(repo)
    assert result.returncode == 1
    assert path in result.stdout


def test_real_looking_instrument_key_in_fixtures_fails(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {"backend/tests/fixtures/rows.json": '{"instrument_key": "NSE_EQ|INE002A01018"}\n'},
    )
    result = run_guard(repo)
    assert result.returncode == 1
    assert "backend/tests/fixtures/rows.json" in result.stdout


def test_isin_like_key_outside_fixtures_is_not_flagged(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, {"docs/setup/upstox.md": "Example key: NSE_EQ|INE002A01018\n"})
    result = run_guard(repo)
    assert result.returncode == 0, result.stdout

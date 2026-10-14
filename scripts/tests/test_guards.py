"""Self-tests for repository guard scripts (Plan 06)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import json
import shutil
import sys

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


PORTS = ROOT / "scripts" / "check_compose_ports.py"


def run_ports(config: dict[str, object]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PORTS)], input=json.dumps(config), capture_output=True, text=True
    )


def test_loopback_ports_pass() -> None:
    config = {
        "services": {
            "frontend": {"ports": [{"host_ip": "127.0.0.1", "target": 8080, "published": "8000", "protocol": "tcp"}]},
            "backend": {"expose": ["8000"]},
        }
    }
    result = run_ports(config)
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("host_ip", ["0.0.0.0", "", None, "192.168.1.10", "::"])
def test_non_loopback_ports_fail(host_ip: str | None) -> None:
    port: dict[str, object] = {"target": 8080, "published": "8000", "protocol": "tcp"}
    if host_ip is not None:
        port["host_ip"] = host_ip
    result = run_ports({"services": {"frontend": {"ports": [port]}}})
    assert result.returncode == 1
    assert "frontend" in result.stdout


def test_short_syntax_port_fails() -> None:
    result = run_ports({"services": {"frontend": {"ports": ["8000:8080"]}}})
    assert result.returncode == 1


def clean_env() -> dict[str, str]:
    import os

    return {k: v for k, v in os.environ.items() if not k.startswith("OMF_")}


def compose_config_json(*files: str) -> dict[str, object]:
    args = ["docker", "compose"]
    for f in files:
        args += ["-f", str(ROOT / f)]
    out = subprocess.run(
        args + ["config", "--format", "json"], cwd=ROOT, capture_output=True, text=True, check=True,
        env=clean_env(),
    )
    return json.loads(out.stdout)


docker_compose = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not installed")


@docker_compose
@pytest.mark.parametrize("files", [("docker-compose.yml",), ("docker-compose.yml", "compose.fake.yaml")])
def test_real_compose_files_bind_loopback_only(files: tuple[str, ...]) -> None:
    result = run_ports(compose_config_json(*files))
    assert result.returncode == 0, result.stdout


@docker_compose
def test_compose_config_without_env_file(tmp_path: Path) -> None:
    """First-time users may have no .env yet (Review Focus 3)."""
    for name in ("docker-compose.yml", "compose.fake.yaml"):
        shutil.copy(ROOT / name, tmp_path / name)
    result = subprocess.run(
        ["docker", "compose", "-f", "docker-compose.yml", "-f", "compose.fake.yaml", "config", "--quiet"],
        cwd=tmp_path, capture_output=True, text=True, env=clean_env(),
    )
    assert result.returncode == 0, result.stderr


@docker_compose
def test_fake_overlay_uses_fake_broker_and_separate_var() -> None:
    config = compose_config_json("docker-compose.yml", "compose.fake.yaml")
    backend = config["services"]["backend"]  # type: ignore[index]
    assert backend["environment"]["OMF_BROKER"] == "fake"
    targets = {v["target"]: v["source"] for v in backend["volumes"]}
    assert targets["/app/var"].endswith("var-fake")

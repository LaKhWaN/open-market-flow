import shutil
from pathlib import Path

import pytest
from pydantic import SecretStr
from typer.testing import CliRunner

from omf.cli import app
from omf.config.loader import ConfigError, EnvSettings, default_config_dir, load_config, load_env
from omf.config.schema import AppConfig, CalendarConfig, QualityWeights, ScoringConfig

REPO_CONFIG = default_config_dir()


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    target = tmp_path / "config"
    shutil.copytree(REPO_CONFIG, target)
    return target


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not found in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _load(directory: Path, env: EnvSettings | None = None) -> None:
    load_config(directory, env=env or EnvSettings())


def test_repo_config_matches_schema_defaults() -> None:
    cfg = load_config(REPO_CONFIG, env=EnvSettings())
    assert cfg.scoring == ScoringConfig()
    assert cfg.app == AppConfig()
    # Holiday years are synced data (scripts/sync_calendar.py); everything else must be the default.
    assert cfg.calendar.model_copy(update={"years": {}}) == CalendarConfig()
    assert cfg.config_dir == REPO_CONFIG


def test_quality_weights_as_dict_order() -> None:
    assert list(QualityWeights().as_dict()) == [
        "strength",
        "market_alignment",
        "sector_alignment",
        "zone_proximity",
        "room_to_risk",
        "oi_confirmation",
    ]


def test_unknown_key_names_file_and_field(config_dir: Path) -> None:
    _edit(config_dir / "scoring.yaml", "strength:\n  k: 2.0", "strength:\n  kk: 2.0")
    with pytest.raises(ConfigError) as exc:
        _load(config_dir)
    message = str(exc.value)
    assert "scoring.yaml" in message
    assert "strength.kk" in message


def test_weights_must_sum_to_one(config_dir: Path) -> None:
    _edit(config_dir / "scoring.yaml", "    strength: 0.30", "    strength: 0.50")
    with pytest.raises(ConfigError) as exc:
        _load(config_dir)
    assert "quality.weights" in str(exc.value)
    assert "sum to 1.0" in str(exc.value)


def test_negative_value_rejected(config_dir: Path) -> None:
    _edit(config_dir / "scoring.yaml", "  k: 2.0", "  k: -1")
    with pytest.raises(ConfigError) as exc:
        _load(config_dir)
    assert "strength.k" in str(exc.value)


def test_unquoted_time_rejected_with_hint(config_dir: Path) -> None:
    _edit(config_dir / "app.yaml", 'open: "09:15"', "open: 10:30")
    with pytest.raises(ConfigError) as exc:
        _load(config_dir)
    message = str(exc.value)
    assert "app.yaml" in message and "session.open" in message
    assert "quoted" in message


def test_lan_access_requires_password(config_dir: Path) -> None:
    _edit(config_dir / "app.yaml", "lan_access: false", "lan_access: true")
    with pytest.raises(ConfigError, match="OMF_LAN_PASSWORD"):
        _load(config_dir)
    cfg = load_config(config_dir, env=EnvSettings(omf_lan_password=SecretStr("pw")))
    assert cfg.app.server.lan_access is True


def test_session_times_must_match_calendar(config_dir: Path) -> None:
    _edit(config_dir / "app.yaml", 'close: "15:30"', 'close: "15:00"')
    with pytest.raises(ConfigError, match="default_session"):
        _load(config_dir)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="file not found"):
        _load(tmp_path)


def test_invalid_yaml(config_dir: Path) -> None:
    (config_dir / "scoring.yaml").write_text("adr: [\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid YAML"):
        _load(config_dir)


def test_omf_config_dir_env(monkeypatch: pytest.MonkeyPatch, config_dir: Path) -> None:
    monkeypatch.setenv("OMF_CONFIG_DIR", str(config_dir))
    cfg = load_config(env=EnvSettings())
    assert cfg.config_dir == config_dir


def test_omf_broker_env_overrides_app_yaml() -> None:
    cfg = load_config(REPO_CONFIG, env=EnvSettings(omf_broker="fake"))
    assert cfg.app.broker.name == "fake"


def test_blank_env_values_are_ignored(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OMF_BROKER=\nOMF_CONFIG_DIR=\nUPSTOX_ANALYTICS_TOKEN=\n", encoding="utf-8")
    env = load_env(env_file)
    assert env.omf_broker is None
    assert env.omf_config_dir is None
    assert env.upstox_analytics_token is None


def test_env_file_values_are_read(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("UPSTOX_ANALYTICS_TOKEN=abc123\n", encoding="utf-8")
    env = load_env(env_file)
    assert env.upstox_analytics_token is not None
    assert env.upstox_analytics_token.get_secret_value() == "abc123"


def test_hash_is_stable_and_sensitive(config_dir: Path) -> None:
    first = load_config(config_dir, env=EnvSettings())
    second = load_config(config_dir, env=EnvSettings())
    assert first.scoring_hash == second.scoring_hash
    assert len(first.scoring_hash) == 16
    _edit(config_dir / "scoring.yaml", "  k: 2.0", "  k: 2.5")
    third = load_config(config_dir, env=EnvSettings())
    assert third.scoring_hash != first.scoring_hash
    assert third.app_hash == first.app_hash


def test_resolve_path_and_reference_dir(config_dir: Path) -> None:
    cfg = load_config(config_dir, env=EnvSettings())
    assert cfg.resolve_path(Path("../var")) == (config_dir / "../var").resolve()
    assert cfg.resolve_path(Path("/abs/path")) == Path("/abs/path")
    assert cfg.reference_dir == config_dir.parent / "data"


def test_cli_config_validate_ok() -> None:
    result = CliRunner().invoke(app, ["config", "validate", "--config-dir", str(REPO_CONFIG)])
    assert result.exit_code == 0, result.output
    assert "OK" in result.output


def test_cli_config_validate_fails(config_dir: Path) -> None:
    _edit(config_dir / "scoring.yaml", "  k: 2.0", "  k: -1")
    result = CliRunner().invoke(app, ["config", "validate", "--config-dir", str(config_dir)])
    assert result.exit_code == 1
    assert "strength.k" in result.output


def test_stats_defaults() -> None:
    from omf.config.loader import load_config
    from omf.config.schema import StatsConfig

    assert AppConfig().stats == StatsConfig(min_sample=30, cache_file="stats.duckdb")
    assert load_config().app.stats == StatsConfig()


def test_env_warns_when_a_token_is_pasted_as_the_api_key() -> None:
    from omf.config.loader import env_warnings

    jwt = "eyJhbGciOiJIUzI1NiJ9." + "x" * 200 + ".signature"
    warnings = env_warnings(EnvSettings(upstox_api_key=jwt))
    assert len(warnings) == 1
    assert "UPSTOX_ANALYTICS_TOKEN" in warnings[0]
    assert jwt not in warnings[0] and "eyJ" not in warnings[0]  # never echo the secret
    assert env_warnings(EnvSettings(upstox_api_key="a1b2c3d4-0000-4000-8000-123456789abc")) == []
    assert env_warnings(EnvSettings()) == []

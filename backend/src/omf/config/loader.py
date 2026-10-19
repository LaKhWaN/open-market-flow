"""Load and cross-check the three config files plus environment settings."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeVar

import yaml
from pydantic import BaseModel, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from omf.config.schema import AppConfig, CalendarConfig, ScoringConfig
from omf.market import apply_market

SCORING_FILE = "scoring.yaml"
APP_FILE = "app.yaml"
CALENDAR_FILE = "calendar.yaml"

M = TypeVar("M", bound=BaseModel)


class ConfigError(Exception):
    """Raised for any invalid or missing configuration. Message names file and field."""


class EnvSettings(BaseSettings):
    """Secrets and overrides from the environment / repo-root .env. Never logged."""

    model_config = SettingsConfigDict(env_file=None, extra="ignore", env_ignore_empty=True)

    upstox_api_key: str | None = None
    upstox_api_secret: SecretStr | None = None
    upstox_redirect_uri: str | None = None
    upstox_analytics_token: SecretStr | None = None
    omf_lan_password: SecretStr | None = None
    omf_config_dir: Path | None = None
    ctrader_client_id: str | None = None
    ctrader_client_secret: SecretStr | None = None
    ctrader_redirect_uri: str | None = None
    omf_broker: Literal["upstox", "fake", "ctrader", "yahoo"] | None = None
    omf_trust_proxy: bool = False


def _looks_like_jwt(value: str) -> bool:
    return value.startswith("eyJ") and value.count(".") == 2 and len(value) > 100


def env_warnings(env: EnvSettings) -> list[str]:
    """Likely .env mistakes worth telling the user about. Messages never include secret values."""
    warnings: list[str] = []
    if env.upstox_api_key and _looks_like_jwt(env.upstox_api_key):
        warnings.append(
            "UPSTOX_API_KEY holds a token, not an API key (API keys are short IDs). "
            "If it is your Upstox analytics token, move it to UPSTOX_ANALYTICS_TOKEN in .env."
        )
    return warnings


def repo_root() -> Path:
    """Repository root. Valid for the editable install used in development; Docker sets OMF_CONFIG_DIR."""
    return Path(__file__).resolve().parents[4]


def default_config_dir() -> Path:
    return repo_root() / "config"


def load_env(env_file: Path | None = None) -> EnvSettings:
    path = env_file if env_file is not None else repo_root() / ".env"
    return EnvSettings(_env_file=path if path.is_file() else None)


@dataclass(frozen=True)
class LoadedConfig:
    config_dir: Path
    scoring: ScoringConfig
    app: AppConfig
    calendar: CalendarConfig
    scoring_hash: str
    app_hash: str
    calendar_hash: str

    def resolve_path(self, path: Path) -> Path:
        """Relative paths in app.yaml resolve against the config directory."""
        return path if path.is_absolute() else (self.config_dir / path).resolve()

    @property
    def reference_dir(self) -> Path:
        """Directory holding sectors.csv, sector_overrides.csv and corporate_actions.csv."""
        return self.config_dir.parent / "data"


def config_hash(model: BaseModel) -> str:
    canonical = json.dumps(model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def load_config(config_dir: Path | None = None, env: EnvSettings | None = None) -> LoadedConfig:
    env = env if env is not None else load_env()
    directory = config_dir or env.omf_config_dir or default_config_dir()
    scoring = _load_model(directory / SCORING_FILE, ScoringConfig)
    app = _load_model(directory / APP_FILE, AppConfig)
    calendar = _load_model(directory / CALENDAR_FILE, CalendarConfig)
    if env.omf_broker is not None:
        app = app.model_copy(update={"broker": app.broker.model_copy(update={"name": env.omf_broker})})
    if env.omf_trust_proxy:
        app = app.model_copy(update={"server": app.server.model_copy(update={"behind_proxy": True})})
    _cross_check(app, calendar, env)
    apply_market(app)
    return LoadedConfig(
        config_dir=directory,
        scoring=scoring,
        app=app,
        calendar=calendar,
        scoring_hash=config_hash(scoring),
        app_hash=config_hash(app),
        calendar_hash=config_hash(calendar),
    )


def _load_model[M: BaseModel](path: Path, model: type[M]) -> M:
    if not path.is_file():
        raise ConfigError(f"{path}: file not found")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(_format_errors(path, exc)) from exc


def _format_errors(path: Path, exc: ValidationError) -> str:
    lines = [f"{path}: invalid configuration"]
    for err in exc.errors():
        location = ".".join(str(part) for part in err["loc"]) or "<root>"
        lines.append(f"  {location}: {err['msg']}")
    return "\n".join(lines)


def _cross_check(app: AppConfig, calendar: CalendarConfig, env: EnvSettings) -> None:
    if app.server.lan_access:
        password = env.omf_lan_password.get_secret_value() if env.omf_lan_password else ""
        if not password:
            raise ConfigError(
                f"{APP_FILE}: server.lan_access is true but OMF_LAN_PASSWORD is not set in .env"
            )
    session, default = app.session, calendar.default_session
    if session.timezone != calendar.timezone:
        raise ConfigError(
            f"{APP_FILE}: session.timezone ({session.timezone}) must equal "
            f"{CALENDAR_FILE} timezone ({calendar.timezone})"
        )
    if (session.open, session.close) != (default.open, default.close):
        raise ConfigError(
            f"{APP_FILE}: session.open/close ({session.open:%H:%M}-{session.close:%H:%M}) must equal "
            f"{CALENDAR_FILE} default_session ({default.open:%H:%M}-{default.close:%H:%M})"
        )

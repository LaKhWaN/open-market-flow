import shutil
from datetime import date, time
from pathlib import Path

from pydantic import SecretStr

from omf.adapters.ctrader.adapter import CTraderAdapter
from omf.adapters.factory import build_adapter
from omf.adapters.fake import FakeAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.adapters.yahoo.adapter import YahooAdapter
from omf.config.loader import EnvSettings, load_config, repo_root
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at


def _config_dir(tmp_path: Path) -> Path:
    shutil.copytree(repo_root() / "config", tmp_path / "config")
    return tmp_path / "config"


def test_fake_and_upstox(tmp_path: Path) -> None:
    clock = ManualClock(at(date(2026, 1, 5), time(8, 0)))
    fake_env = EnvSettings(_env_file=None, omf_broker="fake")  # type: ignore[call-arg]
    cfg = load_config(_config_dir(tmp_path), env=fake_env)
    assert isinstance(build_adapter(cfg, fake_env, clock), FakeAdapter)
    upstox_env = EnvSettings(_env_file=None, omf_broker="upstox")  # type: ignore[call-arg]
    cfg = load_config(tmp_path / "config", env=upstox_env)
    adapter = build_adapter(cfg, upstox_env, clock)
    assert isinstance(adapter, UpstoxAdapter)
    assert adapter.tokens.store.path == (tmp_path / "var" / "tokens.json").resolve()


def test_ctrader_is_built_from_the_forex_profile(tmp_path: Path) -> None:
    shutil.copytree(repo_root() / "config" / "forex", tmp_path / "config" / "forex")
    env = EnvSettings(_env_file=None, ctrader_client_id="id", ctrader_client_secret=SecretStr("s"))  # type: ignore[call-arg]
    cfg = load_config(tmp_path / "config" / "forex", env=env)
    adapter = build_adapter(cfg, env, ManualClock(at(date(2026, 1, 5), time(8, 0))))
    assert isinstance(adapter, CTraderAdapter)
    assert adapter._store.path == (tmp_path / "var" / "forex" / "ctrader_tokens.json").resolve()
    assert adapter._environment == "demo" and adapter._symbols == list(cfg.app.market.symbols)


def test_yahoo_is_built_from_the_forex_profile_without_ctrader_settings(tmp_path: Path) -> None:
    shutil.copytree(repo_root() / "config" / "forex", tmp_path / "config" / "forex")
    env = EnvSettings(_env_file=None, omf_broker="yahoo")  # type: ignore[call-arg]
    cfg = load_config(tmp_path / "config" / "forex", env=env)  # no CTRADER_* set: still loads
    assert cfg.app.broker.name == "yahoo"
    adapter = build_adapter(cfg, env, ManualClock(at(date(2026, 1, 5), time(8, 0))))
    assert isinstance(adapter, YahooAdapter)
    assert adapter._symbols == list(cfg.app.market.symbols)

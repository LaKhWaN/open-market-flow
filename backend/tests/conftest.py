from collections.abc import Iterator

import pytest

from omf.engine.types import set_price_digits
from omf.timeutil import IST, set_market_tz

_ENV_VARS = (
    "UPSTOX_API_KEY",
    "UPSTOX_API_SECRET",
    "UPSTOX_REDIRECT_URI",
    "UPSTOX_ANALYTICS_TOKEN",
    "OMF_LAN_PASSWORD",
    "OMF_CONFIG_DIR",
    "OMF_BROKER",
    "CTRADER_CLIENT_ID",
    "CTRADER_CLIENT_SECRET",
    "CTRADER_REDIRECT_URI",
)


@pytest.fixture(autouse=True)
def _clean_omf_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never see the developer's real broker credentials or overrides."""
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _reset_market_tz() -> Iterator[None]:
    yield
    set_market_tz(IST)
    set_price_digits(2)

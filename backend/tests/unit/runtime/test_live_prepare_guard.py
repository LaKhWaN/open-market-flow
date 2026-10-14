"""Review finding 1: a prepare that cannot authenticate, or whose history fetches mostly failed, must not be
cached for the day (it would leave every stock excluded as `no_adr` until a manual `omf prepare`)."""

from datetime import date
from pathlib import Path

import pytest

from omf.adapters.base import AdapterError, AuthStatus
from omf.prepare import prepared_path
from omf.recorder.layout import RecordingPaths  # noqa: F401  (import check only)
from tests.fixtures.synthetic import SESSION_DATE
from tests.unit.runtime.test_live import live_at


class NotLoggedIn:
    """Mixin overriding auth on the clocked fake adapter."""

    async def ensure_auth(self) -> AuthStatus:
        return AuthStatus(False, "none", None, "no valid token")


def _patch(live, **attrs):  # type: ignore[no-untyped-def]
    for name, value in attrs.items():
        setattr(live.adapter, name, value)


async def test_prepare_refuses_when_broker_not_logged_in(tmp_path: Path) -> None:
    live, _clock = live_at(tmp_path, "08:50")
    _patch(live, ensure_auth=NotLoggedIn().ensure_auth)
    with pytest.raises(AdapterError, match="login"):
        await live._prepare(SESSION_DATE)
    assert not prepared_path(live.cfg, SESSION_DATE).exists()


async def test_prepare_not_cached_when_most_history_fetches_fail(tmp_path: Path) -> None:
    live, _clock = live_at(tmp_path, "08:50")

    async def failing(*_a: object, **_k: object) -> list[object]:
        raise AdapterError("history unavailable")

    _patch(live, get_daily_history=failing)
    with pytest.raises(AdapterError, match="history"):
        await live._prepare(SESSION_DATE)
    assert not prepared_path(live.cfg, SESSION_DATE).exists()


async def test_prepare_still_caches_a_healthy_day(tmp_path: Path) -> None:
    live, _clock = live_at(tmp_path, "08:50")
    prepared = await live._prepare(SESSION_DATE)
    assert prepared.universe and prepared_path(live.cfg, date(2026, 1, 5)).exists()

import stat
from datetime import date, time, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from omf.adapters.upstox.token_store import StoredToken, TokenStore, TokenStoreError
from omf.timeutil import at

NOW = at(date(2026, 1, 5), time(8, 0))


def _token(
    kind: str = "analytics_token", value: str = "secret-value-123", expires: object = None
) -> StoredToken:
    return StoredToken(kind, SecretStr(value), NOW, expires)  # type: ignore[arg-type]


def test_missing_file_loads_empty(tmp_path: Path) -> None:
    assert TokenStore(tmp_path / "tokens.json").load() == {}


def test_save_load_round_trip_and_permissions(tmp_path: Path) -> None:
    store = TokenStore(tmp_path / "var" / "tokens.json")
    store.save(_token())
    store.save(_token("access_token", "daily-token", NOW + timedelta(hours=19, minutes=30)))
    loaded = store.load()
    assert loaded["analytics_token"].token.get_secret_value() == "secret-value-123"
    assert loaded["access_token"].expires_at == NOW + timedelta(hours=19, minutes=30)
    mode = stat.S_IMODE((tmp_path / "var" / "tokens.json").stat().st_mode)
    assert mode == 0o600
    assert not list((tmp_path / "var").glob("*.tmp"))


def test_clear_removes_only_that_kind(tmp_path: Path) -> None:
    store = TokenStore(tmp_path / "tokens.json")
    store.save(_token())
    store.save(_token("access_token", "daily-token"))
    store.clear("access_token")
    assert set(store.load()) == {"analytics_token"}


def test_repr_never_shows_token() -> None:
    assert "secret-value-123" not in repr(_token())


def test_corrupt_file_raises_without_leaking_contents(tmp_path: Path) -> None:
    path = tmp_path / "tokens.json"
    path.write_text('{"analytics_token": {"token": "leaky-secret"', encoding="utf-8")
    with pytest.raises(TokenStoreError) as excinfo:
        TokenStore(path).load()
    assert "leaky-secret" not in str(excinfo.value)


def test_is_valid() -> None:
    assert _token(expires=None).is_valid(NOW)
    assert _token(expires=NOW + timedelta(seconds=1)).is_valid(NOW)
    assert not _token(expires=NOW).is_valid(NOW)

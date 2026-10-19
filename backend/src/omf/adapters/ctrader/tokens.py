"""cTrader OAuth token storage: <data_dir>/ctrader_tokens.json, file mode 0600.

Tokens are SecretStr so repr/str/logging never show them. Error messages never include file contents.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from pydantic import SecretStr

from omf.config.loader import LoadedConfig
from omf.timeutil import ensure_ist


def ctrader_token_store(cfg: LoadedConfig) -> CTraderTokenStore:
    return CTraderTokenStore(cfg.resolve_path(cfg.app.paths.data_dir) / "ctrader_tokens.json")


class CTraderTokenStoreError(Exception):
    """ctrader_tokens.json is unreadable. The message never contains token values."""


@dataclass(frozen=True, slots=True)
class CTraderToken:
    access_token: SecretStr
    refresh_token: SecretStr
    expires_at: datetime
    account_id: int | None = None


class CTraderTokenStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> CTraderToken | None:
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CTraderTokenStoreError(f"cannot read {self.path}: {type(exc).__name__}") from None
        try:
            account = data.get("account_id")
            return CTraderToken(
                access_token=SecretStr(str(data["access_token"])),
                refresh_token=SecretStr(str(data["refresh_token"])),
                expires_at=ensure_ist(datetime.fromisoformat(str(data["expires_at"]))),
                account_id=int(account) if account is not None else None,
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            raise CTraderTokenStoreError(f"{self.path}: token file is malformed") from None

    def save(self, token: CTraderToken) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "access_token": token.access_token.get_secret_value(),
            "refresh_token": token.refresh_token.get_secret_value(),
            "expires_at": ensure_ist(token.expires_at).isoformat(),
            "account_id": token.account_id,
        }
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".ctrader-tokens-", suffix=".tmp")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
            os.replace(tmp_name, self.path)
            os.chmod(self.path, 0o600)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    def set_account(self, account_id: int) -> None:
        token = self.load()
        if token is None:
            raise CTraderTokenStoreError("no cTrader token saved; connect first")
        self.save(replace(token, account_id=account_id))

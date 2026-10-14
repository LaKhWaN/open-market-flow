"""Local broker token storage: <data_dir>/tokens.json, file mode 0600.

Tokens are wrapped in SecretStr so repr/str/logging never show them. Error messages never include
file contents.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr

from omf.timeutil import ensure_ist

TokenKind = Literal["analytics_token", "access_token"]
TOKEN_KINDS: tuple[TokenKind, ...] = ("analytics_token", "access_token")


class TokenStoreError(Exception):
    """tokens.json is unreadable. The message never contains token values."""


@dataclass(frozen=True, slots=True)
class StoredToken:
    kind: TokenKind
    token: SecretStr
    saved_at: datetime
    expires_at: datetime | None

    def is_valid(self, now: datetime) -> bool:
        return self.expires_at is None or now < self.expires_at


class TokenStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[TokenKind, StoredToken]:
        raw = self._read_raw()
        out: dict[TokenKind, StoredToken] = {}
        for kind in TOKEN_KINDS:
            item = raw.get(kind)
            if item is None:
                continue
            try:
                expires = item.get("expires_at")
                out[kind] = StoredToken(
                    kind=kind,
                    token=SecretStr(str(item["token"])),
                    saved_at=ensure_ist(datetime.fromisoformat(str(item["saved_at"]))),
                    expires_at=ensure_ist(datetime.fromisoformat(str(expires))) if expires else None,
                )
            except (KeyError, TypeError, ValueError, AttributeError):
                raise TokenStoreError(f"{self.path}: entry {kind!r} is malformed") from None
        return out

    def save(self, token: StoredToken) -> None:
        raw = self._read_raw()
        raw[token.kind] = {
            "token": token.token.get_secret_value(),
            "saved_at": ensure_ist(token.saved_at).isoformat(),
            "expires_at": ensure_ist(token.expires_at).isoformat() if token.expires_at else None,
        }
        self._write_raw(raw)

    def clear(self, kind: TokenKind) -> None:
        raw = self._read_raw()
        if raw.pop(kind, None) is not None:
            self._write_raw(raw)

    def _read_raw(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise TokenStoreError(f"cannot read {self.path}: {type(exc).__name__}") from None
        if not isinstance(data, dict):
            raise TokenStoreError(f"{self.path}: expected a JSON object")
        return data

    def _write_raw(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".tokens-", suffix=".tmp")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
            os.replace(tmp_name, self.path)
            os.chmod(self.path, 0o600)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

"""Local-only by default; optional password-protected LAN access; secrets never logged (spec §9.3)."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import secrets
import threading
from collections.abc import Iterable
from typing import Any

from pydantic import SecretStr
from starlette.types import ASGIApp, Receive, Scope, Send

from omf.config.schema import ServerConfig

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
REALM = 'Basic realm="Open Market Flow"'
MIN_SECRET_LENGTH = 8


class BindRefused(Exception):
    pass


def check_bind(host: str, server: ServerConfig) -> None:
    published = os.environ.get("OMF_PUBLISHED_BIND")  # set by docker-compose from OMF_BIND
    if server.behind_proxy and not server.lan_access and published and published not in LOOPBACK_HOSTS:
        raise BindRefused(
            f"Refusing to start: the container port is published on {published} (OMF_BIND) but "
            "server.lan_access is off, so nothing would ask for a password. Set server.lan_access: true "
            "and OMF_LAN_PASSWORD, or remove the OMF_BIND override."
        )
    if host in LOOPBACK_HOSTS or server.lan_access or server.behind_proxy:
        return
    raise BindRefused(
        f"Refusing to listen on {host}: Open Market Flow serves personal broker data and binds to 127.0.0.1 "
        "by default. For phone access on a trusted network set server.lan_access: true and OMF_LAN_PASSWORD. "
        "Inside Docker behind the bundled proxy set OMF_TRUST_PROXY=1."
    )


async def _send_json(
    send: Send, status: int, detail: str, headers: list[tuple[bytes, bytes]] | None = None
) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                *(headers or []),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class AccessControlMiddleware:
    def __init__(self, app: ASGIApp, *, server: ServerConfig, password: SecretStr | None) -> None:
        if server.lan_access and password is None:
            raise ValueError("server.lan_access requires OMF_LAN_PASSWORD")
        self.app = app
        self.server = server
        self.password = password

    def _authorized(self, scope: Scope) -> bool:
        assert self.password is not None
        header = dict(scope.get("headers") or []).get(b"authorization", b"").decode("latin-1")
        scheme, _, value = header.partition(" ")
        if scheme.lower() != "basic" or not value:
            return False
        try:
            decoded = base64.b64decode(value, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            return False
        _, _, given = decoded.partition(":")
        return secrets.compare_digest(given.encode(), self.password.get_secret_value().encode())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        state: dict[str, Any] = scope.setdefault("state", {})
        if self.server.lan_access:
            if scope["path"] != "/api/health":
                if not self._authorized(scope):
                    await _send_json(send, 401, "password required", [(b"www-authenticate", REALM.encode())])
                    return
                state["lan_authenticated"] = True
        elif not self.server.behind_proxy:
            client = scope.get("client")
            host = client[0] if client else None
            if host is not None and host not in LOOPBACK_HOSTS:
                await _send_json(
                    send, 403, "Open Market Flow only accepts local connections (see README: LAN access)"
                )
                return
        await self.app(scope, receive, send)


class SecretRedactor:
    def __init__(self) -> None:
        self._secrets: set[str] = set()
        self._lock = threading.Lock()

    def add(self, secret: str | SecretStr | None) -> None:
        if secret is None:
            return
        value = secret.get_secret_value() if isinstance(secret, SecretStr) else secret
        if len(value) >= MIN_SECRET_LENGTH:
            with self._lock:
                self._secrets.add(value)

    def redact(self, text: str) -> str:
        with self._lock:
            current = sorted(self._secrets, key=len, reverse=True)
        for value in current:
            if value in text:
                text = text.replace(value, "***")
        return text


_INSTALLED: SecretRedactor | None = None


def install_log_redaction(initial: Iterable[str | SecretStr | None]) -> SecretRedactor:
    """Process-wide: every LogRecord created from now on has its message and traceback redacted."""
    global _INSTALLED
    logging.getLogger("httpx").setLevel(
        logging.WARNING
    )  # its INFO line carries the cTrader token URL (secrets)
    if _INSTALLED is None:
        redactor = SecretRedactor()
        previous = logging.getLogRecordFactory()
        formatter = logging.Formatter()

        def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
            record = previous(*args, **kwargs)
            try:
                message = record.getMessage()
                redacted = redactor.redact(message)
                if redacted != message:  # only collapse the record when it actually held a secret, so
                    record.msg = redacted  # structured args (uvicorn's access formatter unpacks them) survive
                    record.args = None
                if record.exc_info:
                    record.exc_text = redactor.redact(formatter.formatException(record.exc_info))
            except Exception:  # never break logging
                pass
            return record

        logging.setLogRecordFactory(factory)
        _INSTALLED = redactor
    for secret in initial:
        _INSTALLED.add(secret)
    return _INSTALLED

"""Scoring parameter editor API (Plan 07 Part B).

Writes are allowed only from this computer or after LAN sign-in, need the X-OMF-Request header (a custom
header forces a CORS preflight, so other web pages cannot submit the form), and use optimistic concurrency.
"""

import asyncio
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from omf.config.editor import (
    FieldChange,
    FieldSpec,
    diff_scoring,
    editable_fields,
    validate_scoring,
    write_scoring_atomic,
)
from omf.config.live import ScoringConfigStore
from omf.config.schema import ScoringConfig

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1"})
Scalar = bool | int | float | str


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


class FieldSpecOut(_Out):
    path: str
    kind: Literal["number", "integer", "boolean", "choice"]
    choices: list[str]
    default: Scalar
    gt: float | None
    ge: float | None
    lt: float | None
    le: float | None


class FieldErrorOut(_Out):
    path: str
    message: str


class FieldChangeOut(_Out):
    path: str
    old: Scalar | None
    new: Scalar | None


class ScoringEditorOut(_Out):
    config: dict[str, Any]
    defaults: dict[str, Any]
    scoring_hash: str
    fields: list[FieldSpecOut]
    editable: bool
    reason: str | None


class ScoringConfigIn(BaseModel):
    config: dict[str, Any]


class ScoringValidateOut(_Out):
    valid: bool
    errors: list[FieldErrorOut]
    changes: list[FieldChangeOut]


class ScoringUpdateIn(BaseModel):
    config: dict[str, Any]
    base_hash: str


class ScoringUpdateOut(_Out):
    scoring_hash: str
    changes: list[FieldChangeOut]
    backup: str | None
    effective: str


def writes_allowed(request: Request, *, lan_access: bool, behind_proxy: bool) -> bool:
    if not lan_access:
        return True
    if getattr(request.state, "lan_authenticated", False):
        return True
    host = request.client.host if request.client else ""
    return not behind_proxy and host in LOOPBACK_HOSTS


def _writable(path: Path) -> bool:
    return os.access(path.parent, os.W_OK) and (not path.exists() or os.access(path, os.W_OK))


def _field_out(spec: FieldSpec) -> FieldSpecOut:
    return FieldSpecOut(
        path=spec.path,
        kind=spec.kind,
        choices=list(spec.choices),
        default=spec.default,
        gt=spec.gt,
        ge=spec.ge,
        lt=spec.lt,
        le=spec.le,
    )


def _changes_out(changes: list[FieldChange]) -> list[FieldChangeOut]:
    return [FieldChangeOut(path=c.path, old=c.old, new=c.new) for c in changes]


NOT_ALLOWED = "Editing is available only from this computer or after LAN sign-in."
READ_ONLY = "The config directory is read-only. In Docker, mount ./config without ':ro' to edit here."
CONFLICT = "The scoring config changed since this form was loaded. Reload and re-apply your edits."


def make_config_router(
    *,
    store: ScoringConfigStore,
    scoring_path: Path,
    backup_dir: Path,
    lan_access: bool,
    behind_proxy: bool,
    now: Callable[[], datetime],
) -> APIRouter:
    router = APIRouter(prefix="/api/config", tags=["config"])
    write_lock = asyncio.Lock()

    @router.get("/scoring", response_model=ScoringEditorOut)
    async def get_scoring(request: Request) -> ScoringEditorOut:
        current, current_hash = store.current()
        reason: str | None = None
        if not writes_allowed(request, lan_access=lan_access, behind_proxy=behind_proxy):
            reason = NOT_ALLOWED
        elif not _writable(scoring_path):
            reason = READ_ONLY
        return ScoringEditorOut(
            config=current.model_dump(mode="json"),
            defaults=ScoringConfig().model_dump(mode="json"),
            scoring_hash=current_hash,
            fields=[_field_out(f) for f in editable_fields()],
            editable=reason is None,
            reason=reason,
        )

    @router.post("/scoring/validate", response_model=ScoringValidateOut)
    async def validate(body: ScoringConfigIn) -> ScoringValidateOut:
        candidate, errors = validate_scoring(body.config)
        changes = diff_scoring(store.current()[0], candidate) if candidate is not None else []
        return ScoringValidateOut(
            valid=candidate is not None,
            errors=[FieldErrorOut(path=e.path, message=e.message) for e in errors],
            changes=_changes_out(changes),
        )

    @router.put("/scoring", response_model=ScoringUpdateOut)
    async def update(
        request: Request,
        body: ScoringUpdateIn,
        x_omf_request: Annotated[str | None, Header()] = None,
    ) -> ScoringUpdateOut:
        if x_omf_request != "1":
            raise HTTPException(status_code=403, detail="missing X-OMF-Request: 1 header")
        if not writes_allowed(request, lan_access=lan_access, behind_proxy=behind_proxy):
            raise HTTPException(status_code=403, detail=NOT_ALLOWED)
        if not _writable(scoring_path):
            raise HTTPException(status_code=503, detail=READ_ONLY)
        candidate, errors = validate_scoring(body.config)
        if candidate is None:
            raise HTTPException(
                status_code=422, detail={"errors": [{"path": e.path, "message": e.message} for e in errors]}
            )
        async with write_lock:
            current, current_hash = store.current()
            if body.base_hash != current_hash:
                raise HTTPException(status_code=409, detail=CONFLICT)
            try:
                backup = write_scoring_atomic(scoring_path, candidate, backup_dir=backup_dir, now=now())
            except OSError as exc:
                raise HTTPException(
                    status_code=503, detail=f"Could not write {scoring_path.name}: {exc.strerror or exc}"
                ) from exc
            new_hash = store.replace(candidate)
        return ScoringUpdateOut(
            scoring_hash=new_hash,
            changes=_changes_out(diff_scoring(current, candidate)),
            backup=str(backup) if backup is not None else None,
            effective="from the next minute",
        )

    return router

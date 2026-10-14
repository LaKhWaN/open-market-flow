"""Validated, atomic editing of config/scoring.yaml (Plan 07 Part B).

The pydantic schema in omf.config.schema stays the single source of truth: field specs are derived from
it, validation is ScoringConfig.model_validate, and the file written is a plain dump of the validated model.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast, get_args, get_origin

import annotated_types
import yaml
from pydantic import BaseModel, ValidationError

from omf.config.schema import ScoringConfig

FieldKind = Literal["number", "integer", "boolean", "choice"]
Scalar = bool | int | float | str
BACKUPS_KEPT = 20
_HEADER = (
    "# Open Market Flow scoring parameters.\n"
    "# Edited via Settings; earlier versions are kept in the config backup directory (var/config-backups).\n"
    "# Every value is documented on the in-app Methodology page.\n"
)


@dataclass(frozen=True, slots=True)
class FieldSpec:
    path: str
    kind: FieldKind
    choices: tuple[str, ...]
    default: Scalar
    gt: float | None = None
    ge: float | None = None
    lt: float | None = None
    le: float | None = None


@dataclass(frozen=True, slots=True)
class FieldError:
    path: str
    message: str


@dataclass(frozen=True, slots=True)
class FieldChange:
    path: str
    old: Scalar | None
    new: Scalar | None


def editable_fields() -> list[FieldSpec]:
    """Every scalar scoring parameter, in schema declaration order."""
    return list(_walk(ScoringConfig(), ""))


def _walk(model: BaseModel, prefix: str) -> Iterator[FieldSpec]:
    for name, info in type(model).model_fields.items():
        path = f"{prefix}{name}"
        if path == "version":
            continue
        value = getattr(model, name)
        if isinstance(value, BaseModel):
            yield from _walk(value, f"{path}.")
            continue
        gt, ge, lt, le = _bounds(info.metadata)
        yield FieldSpec(
            path=path,
            kind=_kind(info.annotation),
            choices=_choices(info.annotation),
            default=value,
            gt=gt,
            ge=ge,
            lt=lt,
            le=le,
        )


def _kind(annotation: Any) -> FieldKind:
    if get_origin(annotation) is Literal:
        return "choice"
    if annotation is bool:
        return "boolean"
    if annotation is int:
        return "integer"
    if annotation is float:
        return "number"
    raise TypeError(f"unsupported scoring field type: {annotation!r}")


def _choices(annotation: Any) -> tuple[str, ...]:
    return tuple(str(a) for a in get_args(annotation)) if get_origin(annotation) is Literal else ()


def _bounds(metadata: list[Any]) -> tuple[float | None, float | None, float | None, float | None]:
    gt: float | None = None
    ge: float | None = None
    lt: float | None = None
    le: float | None = None
    for item in metadata:
        if isinstance(item, annotated_types.Gt):
            gt = float(cast(float, item.gt))
        elif isinstance(item, annotated_types.Ge):
            ge = float(cast(float, item.ge))
        elif isinstance(item, annotated_types.Lt):
            lt = float(cast(float, item.lt))
        elif isinstance(item, annotated_types.Le):
            le = float(cast(float, item.le))
    return gt, ge, lt, le


def validate_scoring(raw: Mapping[str, Any]) -> tuple[ScoringConfig | None, list[FieldError]]:
    try:
        return ScoringConfig.model_validate(dict(raw)), []
    except ValidationError as exc:
        return None, [
            FieldError(path=".".join(str(part) for part in err["loc"]) or "<root>", message=err["msg"])
            for err in exc.errors()
        ]


def flatten(data: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        path = f"{prefix}{key}"
        if isinstance(value, Mapping):
            out.update(flatten(value, f"{path}."))
        else:
            out[path] = value
    return out


def diff_scoring(old: ScoringConfig, new: ScoringConfig) -> list[FieldChange]:
    before = flatten(old.model_dump(mode="json"))
    after = flatten(new.model_dump(mode="json"))
    return [
        FieldChange(path=path, old=before.get(path), new=after.get(path))
        for path in dict.fromkeys([*before, *after])
        if before.get(path) != after.get(path)
    ]


def render_scoring_yaml(scoring: ScoringConfig) -> str:
    body = yaml.safe_dump(
        scoring.model_dump(mode="json"), sort_keys=False, default_flow_style=False, allow_unicode=True
    )
    return _HEADER + body


def write_scoring_atomic(
    path: Path, scoring: ScoringConfig, *, backup_dir: Path, now: datetime
) -> Path | None:
    """Back up the current file, then replace it atomically. On any error the original file is untouched."""
    text = render_scoring_yaml(scoring)
    backup: Path | None = None
    if path.is_file():
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"scoring-{now:%Y%m%d-%H%M%S-%f}.yaml"
        shutil.copy2(path, backup)
        _prune_backups(backup_dir, BACKUPS_KEPT)
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return backup


def _prune_backups(backup_dir: Path, keep: int) -> None:
    for old in sorted(backup_dir.glob("scoring-*.yaml"))[:-keep]:
        old.unlink(missing_ok=True)

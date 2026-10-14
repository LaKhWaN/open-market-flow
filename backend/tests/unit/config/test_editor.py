import os
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from omf.config.editor import (
    BACKUPS_KEPT,
    FieldChange,
    diff_scoring,
    editable_fields,
    render_scoring_yaml,
    validate_scoring,
    write_scoring_atomic,
)
from omf.config.schema import AdrConfig, ScoringConfig, StrengthConfig
from omf.timeutil import IST

NOW = datetime(2026, 1, 5, 18, 30, 0, tzinfo=IST)


def test_editable_fields_cover_every_scalar() -> None:
    fields = {f.path: f for f in editable_fields()}
    assert len(fields) == 28 and "version" not in fields
    assert list(fields)[0] == "adr.window_calendar_days"
    k = fields["strength.k"]
    assert (k.kind, k.default, k.gt) == ("number", 2.0, 0.0)
    assert (fields["adr.method"].kind, fields["adr.method"].choices) == ("choice", ("high_low", "close_open"))
    assert fields["board.exclude_banned"].kind == "boolean"
    assert (fields["swings.n"].kind, fields["swings.n"].ge) == ("integer", 1.0)
    band = fields["breadth.mixed_band"]
    assert (band.gt, band.lt) == (0.0, 1.0)
    assert fields["quality.weights.oi_confirmation"].default == 0.10


def test_validate_reports_dotted_paths() -> None:
    raw = ScoringConfig().model_dump(mode="json")
    raw["quality"]["weights"]["strength"] = 0.5
    raw["strength"]["kk"] = 3
    cfg, errors = validate_scoring(raw)
    assert cfg is None
    paths = {e.path: e.message for e in errors}
    assert "sum to 1.0" in paths["quality.weights"]
    assert paths["strength.kk"] == "Extra inputs are not permitted"


def test_validate_accepts_good_config() -> None:
    raw = ScoringConfig().model_dump(mode="json")
    raw["strength"]["k"] = 3
    cfg, errors = validate_scoring(raw)
    assert errors == [] and cfg is not None and cfg.strength.k == 3.0


def test_diff_in_declaration_order() -> None:
    new = ScoringConfig(adr=AdrConfig(method="close_open"), strength=StrengthConfig(k=3.0))
    assert diff_scoring(ScoringConfig(), new) == [
        FieldChange(path="adr.method", old="high_low", new="close_open"),
        FieldChange(path="strength.k", old=2.0, new=3.0),
    ]
    assert diff_scoring(new, new) == []


def test_render_round_trips() -> None:
    cfg = ScoringConfig(strength=StrengthConfig(k=2.5))
    text = render_scoring_yaml(cfg)
    assert text.startswith("# Open Market Flow scoring parameters.")
    assert ScoringConfig.model_validate(yaml.safe_load(text)) == cfg


def test_write_creates_backup_of_previous_file(tmp_path: Path) -> None:
    path = tmp_path / "scoring.yaml"
    path.write_text(render_scoring_yaml(ScoringConfig()), encoding="utf-8")
    original = path.read_text(encoding="utf-8")
    backup = write_scoring_atomic(
        path, ScoringConfig(strength=StrengthConfig(k=3.0)), backup_dir=tmp_path / "bk", now=NOW
    )
    assert backup == tmp_path / "bk" / "scoring-20260105-183000-000000.yaml"
    assert backup.read_text(encoding="utf-8") == original
    assert ScoringConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))).strength.k == 3.0
    assert not list(tmp_path.glob(".scoring.yaml.tmp*"))


def test_write_without_existing_file_has_no_backup(tmp_path: Path) -> None:
    assert (
        write_scoring_atomic(tmp_path / "scoring.yaml", ScoringConfig(), backup_dir=tmp_path / "bk", now=NOW)
        is None
    )


def test_failed_replace_keeps_original(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "scoring.yaml"
    path.write_text("original: true\n", encoding="utf-8")

    def disk_full(src: object, dst: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", disk_full)
    with pytest.raises(OSError):
        write_scoring_atomic(path, ScoringConfig(), backup_dir=tmp_path / "bk", now=NOW)
    assert path.read_text(encoding="utf-8") == "original: true\n"
    assert not list(tmp_path.glob(".scoring.yaml.tmp*"))


def test_backups_are_pruned(tmp_path: Path) -> None:
    path = tmp_path / "scoring.yaml"
    path.write_text(render_scoring_yaml(ScoringConfig()), encoding="utf-8")
    for second in range(BACKUPS_KEPT + 5):
        write_scoring_atomic(
            path, ScoringConfig(), backup_dir=tmp_path / "bk", now=NOW.replace(second=second)
        )
    backups = sorted((tmp_path / "bk").glob("scoring-*.yaml"))
    assert len(backups) == BACKUPS_KEPT
    assert backups[0].name == "scoring-20260105-183005-000000.yaml"

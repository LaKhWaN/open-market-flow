from datetime import date
from pathlib import Path

import pytest

from omf.config.loader import repo_root
from omf.reference.corporate_actions import CorporateAction, load_corporate_actions
from omf.reference.errors import ReferenceDataError

HEADER = "symbol,ex_date,kind,ratio,note\n"


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "corporate_actions.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_parses_and_sorts_by_ex_date(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "alpha,2026-03-02,bonus,2,1:1 bonus (test)\nALPHA,2025-06-10,split,5,1 to 5 split (test)\n",
    )
    actions = load_corporate_actions(path)
    assert list(actions) == ["ALPHA"]
    assert actions["ALPHA"] == (
        CorporateAction("ALPHA", date(2025, 6, 10), "split", 5.0, "1 to 5 split (test)"),
        CorporateAction("ALPHA", date(2026, 3, 2), "bonus", 2.0, "1:1 bonus (test)"),
    )


@pytest.mark.parametrize(
    "row",
    [
        "ALPHA,2026-13-01,split,5,bad date",
        "ALPHA,2026-03-02,merger,5,bad kind",
        "ALPHA,2026-03-02,split,0,zero ratio",
        "ALPHA,2026-03-02,split,abc,non-numeric",
        ",2026-03-02,split,2,no symbol",
    ],
)
def test_invalid_rows_name_the_line(tmp_path: Path, row: str) -> None:
    with pytest.raises(ReferenceDataError, match="line 2"):
        load_corporate_actions(_write(tmp_path, row + "\n"))


def test_header_only_is_empty(tmp_path: Path) -> None:
    assert load_corporate_actions(_write(tmp_path, "")) == {}


def test_wrong_header(tmp_path: Path) -> None:
    path = tmp_path / "ca.csv"
    path.write_text("symbol,date\n", encoding="utf-8")
    with pytest.raises(ReferenceDataError, match="header"):
        load_corporate_actions(path)


def test_committed_file_parses() -> None:
    load_corporate_actions(repo_root() / "data" / "corporate_actions.csv")

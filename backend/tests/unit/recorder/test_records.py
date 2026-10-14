import json

from omf.recorder.records import DayContextRecord, MemberRecord
from tests.fixtures.synthetic import make_day_context, make_member


def test_member_round_trip_through_json() -> None:
    member = make_member("AAA", sector="Banks", banned=True)
    record = MemberRecord.of(member)
    again = MemberRecord.model_validate(json.loads(record.model_dump_json()))
    assert again.to_model() == member


def test_member_without_future_round_trip() -> None:
    member = make_member("BBB", with_future=False)
    assert MemberRecord.model_validate_json(MemberRecord.of(member).model_dump_json()).to_model() == member


def test_day_context_round_trip() -> None:
    ctx = make_day_context("AAA", adr=12.5, prev_fut_oi=1000.0, warnings=("prev_session_missing:2026-01-02",))
    assert DayContextRecord.model_validate_json(DayContextRecord.of(ctx).model_dump_json()).to_model() == ctx

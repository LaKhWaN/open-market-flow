"""Review finding 8: ADR and rollover settings only matter in the pre-market prepare, so the prepare must
read the live (edited) scoring config, not the one loaded at startup."""

from pathlib import Path

import omf.runtime.live as live_module
from omf.config.schema import AdrConfig
from tests.fixtures.synthetic import SESSION_DATE
from tests.unit.runtime.test_live import live_at


async def test_prepare_reads_the_edited_adr_window(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    live, _clock = live_at(tmp_path, "08:50")
    current, _ = live.scoring_store.current()
    live.scoring_store.replace(current.model_copy(update={"adr": AdrConfig(window_calendar_days=30)}))

    seen: dict[str, int] = {}
    real = live_module.prepare_day

    async def spy(adapter, cfg, d, **kw):  # type: ignore[no-untyped-def]
        seen["window"] = cfg.scoring.adr.window_calendar_days
        return await real(adapter, cfg, d, **kw)

    monkeypatch.setattr(live_module, "prepare_day", spy)
    await live._prepare(SESSION_DATE)
    assert seen["window"] == 30

"""The live session keeps index and stock prices fresh between minutes; indices never reach the engine."""

from __future__ import annotations

from datetime import time, timedelta
from pathlib import Path

from omf.recorder.layout import RecordingPaths
from omf.recorder.replay import ReplaySource
from omf.runtime.events import QuotesEvent
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.test_live import live_at


async def test_live_publishes_index_quotes_and_keeps_them_out_of_the_engine(tmp_path: Path) -> None:
    live, _clock = live_at(tmp_path, "09:20", stream_until=time(9, 30))
    sub = live.events.subscribe()
    await live.run(stop_at=ts("09:30") + timedelta(seconds=2))

    quotes = live.quotes.snapshot()
    labels = [q.label for q in quotes.indices]
    assert labels[:3] == ["NIFTY 50", "BANK NIFTY", "SENSEX"]
    assert all(q.ltp is not None and q.prev_close is not None for q in quotes.indices)
    assert quotes.prices and set(quotes.prices) <= {m.symbol for m in live.members()}

    published = []
    while not sub.queue.empty():
        event = sub.queue.get_nowait()
        if isinstance(event, QuotesEvent):
            published.append(event)
    assert published, "no quotes event published"

    index_keys = set(live.quotes.index_keys)
    recorded = RecordingPaths.for_date(live.recordings_dir, SESSION_DATE).day_dir
    source = ReplaySource(recorded)
    assert not any(c.instrument_key in index_keys for c in source.recorded_candles())
    assert not any(t.instrument_key in index_keys for t in source.ticks())

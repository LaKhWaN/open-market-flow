from datetime import date

import pytest

from omf.adapters._template import TemplateAdapter
from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.market_calendar.clock import ManualClock
from tests.fixtures.synthetic import ts


async def test_template_is_a_safe_non_working_adapter() -> None:
    adapter = TemplateAdapter(ManualClock(ts("10:00")))
    assert isinstance(adapter, MarketDataAdapter)
    status = await adapter.ensure_auth()
    assert status.ok is False and "template" in status.message.lower()
    with pytest.raises(AdapterError):
        await adapter.get_instruments()
    with pytest.raises(AdapterError):
        await adapter.get_daily_history("NSE_EQ|X", date(2026, 1, 1), date(2026, 1, 5))
    with pytest.raises(AdapterError):
        await adapter.get_intraday_history("NSE_EQ|X")
    with pytest.raises(AdapterError):
        async for _ in adapter.stream(["NSE_EQ|X"]):
            pass

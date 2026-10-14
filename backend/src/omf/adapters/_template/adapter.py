"""Skeleton for a new MarketDataAdapter (contracts §6.1).

How to use:
1. Copy this package to omf/adapters/<broker>/ and rename the class.
2. Read the broker's CURRENT official API docs. Record every endpoint, field and limit you rely on, with its
   URL, in docs/setup/broker-research.md. Never invent field names.
3. Implement each method below. Rules that every method must follow are in the docstrings; the conformance
   suite (backend/tests/adapters/conformance.py) checks them.
4. Add backend/tests/adapters/test_<broker>_conformance.py using SYNTHETIC responses only (respx for HTTP,
   frames built in the test for the stream). Never commit real market data or real instrument keys.
5. Register the adapter where Plan 04 selects `broker.name`, and add the name to BrokerConfig.name's Literal.
"""

from collections.abc import AsyncIterator, Sequence
from datetime import date

from omf.adapters.base import AdapterError, AuthStatus, FeedEvent
from omf.market_calendar.clock import Clock
from omf.models import Candle, Instrument

_NOT_IMPLEMENTED = "TemplateAdapter is a template; copy it and implement {method} for your broker"


class TemplateAdapter:
    name = "template"

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    async def ensure_auth(self) -> AuthStatus:
        """Load the stored credential and check its validity without exposing it.

        Return ok=False with a human-readable message when a login is needed; expires_at must be IST-aware.
        Secrets come only from .env or var/tokens.json (chmod 600) and are never logged.
        """
        return AuthStatus(
            ok=False, method="none", expires_at=None, message="Template adapter: not connected to a broker."
        )

    async def get_instruments(self) -> list[Instrument]:
        """NSE equities that have stock futures, plus those futures.

        Equity rows: segment="NSE_EQ", instrument_type="EQ", expiry=None, underlying_key=None.
        Future rows: segment="NSE_FO", instrument_type="FUT", expiry set, underlying_key = the equity's key.
        Keys must be unique and stable for the day.
        """
        raise AdapterError(_NOT_IMPLEMENTED.format(method="get_instruments"))

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        """Daily candles (interval "1d", ts = 00:00 IST of the session date) with start <= date <= end.

        Ascending, no duplicate dates, consistent OHLC. Respect the broker's rate limits (throttle + retry).
        Raise AdapterError for unknown keys or failed calls.
        """
        raise AdapterError(_NOT_IMPLEMENTED.format(method="get_daily_history"))

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        """Today's FINISHED 1-minute candles (ts + 1 min <= clock.now()), ascending, inside the session, IST."""
        raise AdapterError(_NOT_IMPLEMENTED.format(method="get_intraday_history"))

    async def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        """Normalized events: ConnectionEvent / MarketStatusEvent / Tick for the requested keys only.

        Tick.exchange_ts is the exchange time (IST), received_ts the local receive time (IST); volume_today is
        the cumulative day volume and never decreases. Reconnect with backoff and emit ConnectionEvents.
        """
        raise AdapterError(_NOT_IMPLEMENTED.format(method="stream"))
        yield  # unreachable; makes this method an async generator like real adapters

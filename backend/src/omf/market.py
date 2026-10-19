"""Applies the market profile (time zone) once a config has loaded."""

from __future__ import annotations

from omf.config.schema import AppConfig
from omf.timeutil import FX, IST, set_market_tz


def apply_market(app: AppConfig) -> None:
    set_market_tz(FX if app.session.timezone == "FX" else IST)

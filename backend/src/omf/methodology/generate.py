"""Render docs/methodology.md from config so the docs never drift from the engine."""

from __future__ import annotations

import datetime as dt
from importlib.resources import files

from jinja2 import Environment, StrictUndefined

from omf.config.schema import AppConfig, ScoringConfig


def _hhmm(value: dt.time) -> str:
    return value.strftime("%H:%M")


def render_methodology(scoring: ScoringConfig, app: AppConfig) -> str:
    env = Environment(
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        autoescape=False,
    )
    env.filters["hhmm"] = _hhmm
    source = files("omf.methodology").joinpath("template.md.j2").read_text(encoding="utf-8")
    return env.from_string(source).render(s=scoring, app=app, w=scoring.quality.weights, q=scoring.quality)

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends

from omf.api.deps import AppServices, get_services
from omf.api.schemas import HealthOut, MarketOut, MethodologyOut
from omf.methodology.generate import render_methodology
from omf.timeutil import FX, IST

router = APIRouter(prefix="/api", tags=["meta"])
Services = Annotated[AppServices, Depends(get_services)]


@router.get("/health", response_model=HealthOut)
async def health(services: Services) -> HealthOut:
    return HealthOut(ok=True, version=services.version)


@router.get("/methodology", response_model=MethodologyOut)
async def methodology(services: Services) -> MethodologyOut:
    scoring, _ = services.live.scoring_store.current()  # reflects in-app edits
    return MethodologyOut(
        markdown=render_methodology(scoring, services.loaded.app),
        config=scoring.model_dump(mode="json"),
    )


@router.get("/market", response_model=MarketOut)
async def market(services: Services) -> MarketOut:
    app = services.loaded.app
    session, profile = app.session, app.market
    tz = FX if session.timezone == "FX" else IST
    day = datetime.now(tz).date()
    while day.weekday() >= 5:  # a regular trading weekday, so DST cannot skew the displayed open
        day += timedelta(days=1)
    open_at = datetime.combine(day, session.open, tzinfo=tz)
    close_at = datetime.combine(day, session.close, tzinfo=tz)
    return MarketOut(
        kind=profile.kind,
        broker=app.broker.name,
        price_digits=profile.price_digits,
        display_timezone=profile.display_timezone,
        session_open_display=open_at.astimezone(ZoneInfo(profile.display_timezone)).strftime("%H:%M"),
        session_minutes=int((close_at - open_at) / timedelta(minutes=1)),
        currency_symbol="₹" if profile.kind == "nse" else "",
    )

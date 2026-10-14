from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from omf.api.deps import AppServices, get_services
from omf.api.schemas import HealthOut, MethodologyOut
from omf.methodology.generate import render_methodology

router = APIRouter(prefix="/api", tags=["meta"])
Services = Annotated[AppServices, Depends(get_services)]


@router.get("/health", response_model=HealthOut)
async def health(services: Services) -> HealthOut:
    return HealthOut(ok=True, version=services.version)


@router.get("/methodology", response_model=MethodologyOut)
async def methodology(services: Services) -> MethodologyOut:
    loaded = services.loaded
    return MethodologyOut(
        markdown=render_methodology(loaded.scoring, loaded.app),
        config=loaded.scoring.model_dump(mode="json"),
    )

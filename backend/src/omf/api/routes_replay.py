from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from omf.api.deps import AppServices, get_services
from omf.api.schemas import ErrorOut, RecordingSessionOut, ReplayControlIn, ReplayStartIn
from omf.runtime.replay_session import NoActiveReplay, ReplayError, ReplayNotFound
from omf.runtime.state import ReplayState

router = APIRouter(prefix="/api/replay", tags=["replay"])
Services = Annotated[AppServices, Depends(get_services)]
ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorOut},
    404: {"model": ErrorOut},
    409: {"model": ErrorOut},
}


@router.get("/sessions", response_model=list[RecordingSessionOut])
async def sessions(services: Services) -> list[RecordingSessionOut]:
    rows = sorted(services.replay.sessions(), key=lambda s: s.date, reverse=True)
    return [RecordingSessionOut(date=s.date, minutes=s.minutes, has_ticks=s.has_ticks) for s in rows]


@router.post("/start", response_model=ReplayState, responses=ERRORS)
async def start(body: ReplayStartIn, services: Services) -> ReplayState:
    try:
        return await services.replay.start(body.date, body.speed)
    except ReplayNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except ReplayError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/control", response_model=ReplayState, responses=ERRORS)
async def control(body: ReplayControlIn, services: Services) -> ReplayState:
    try:
        return await services.replay.control(body.action, body.minute, body.speed)
    except NoActiveReplay as exc:
        raise HTTPException(409, str(exc)) from None
    except ReplayError as exc:
        raise HTTPException(400, str(exc)) from None

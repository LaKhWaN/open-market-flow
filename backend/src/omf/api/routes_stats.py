"""GET /api/stats/zones — zone statistics from the user's own recordings (Plan 07)."""

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from omf.config.schema import ScoringConfig
from omf.stats.cache import ZoneStatsCache
from omf.stats.service import compute_zone_stats
from omf.stats.types import ZoneStatsOut

DEFAULT_RANGE_DAYS = 90
MAX_RANGE_DAYS = 366


def make_stats_router(
    *,
    recordings_dir: Path,
    cache: ZoneStatsCache,
    scoring: Callable[[], tuple[ScoringConfig, str]],
    min_sample: int,
    today: Callable[[], date],
) -> APIRouter:
    router = APIRouter(prefix="/api/stats", tags=["stats"])

    @router.get("/zones", response_model=ZoneStatsOut)
    async def zone_stats(
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: Annotated[date | None, Query()] = None,
    ) -> ZoneStatsOut:
        current_day = today()
        end = to or current_day - timedelta(days=1)
        start = from_ or end - timedelta(days=DEFAULT_RANGE_DAYS - 1)
        if start > end:
            raise HTTPException(status_code=422, detail="'from' must be on or before 'to'")
        if (end - start).days + 1 > MAX_RANGE_DAYS:
            raise HTTPException(status_code=422, detail=f"the date range is limited to {MAX_RANGE_DAYS} days")
        config, config_hash = scoring()
        return await run_in_threadpool(
            compute_zone_stats,
            recordings_dir=recordings_dir,
            cache=cache,
            scoring=config,
            scoring_hash=config_hash,
            start=start,
            end=end,
            today=current_day,
            min_sample=min_sample,
        )

    return router

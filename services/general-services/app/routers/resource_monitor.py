from __future__ import annotations
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_roles
from app.services.resource_monitor import snapshot

router = APIRouter(prefix="/resource-monitor", tags=["resource-monitor"])

_ALLOWED_ROLES = ["Super Admin", "Operator"]


class ResourceSample(BaseModel):
    target_kind: Literal["service", "infra", "subagent"]
    target_name: str
    cpu_pct: float
    mem_pct: float
    mem_bytes: int
    down: bool = False


class LiveSnapshot(BaseModel):
    timestamp: datetime
    services: list[ResourceSample]
    infra: list[ResourceSample]
    subagents: list[ResourceSample]


class HistoryPoint(BaseModel):
    ts: datetime
    target_kind: str
    target_name: str
    cpu_pct: float
    mem_pct: float
    mem_bytes: int | None


@router.get("/live", response_model=LiveSnapshot)
async def live(_: Annotated[dict, Depends(require_roles(_ALLOWED_ROLES))]):
    snap = await snapshot()
    return LiveSnapshot(timestamp=datetime.utcnow(), **snap)


@router.get("/history", response_model=list[HistoryPoint])
async def history(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_roles(_ALLOWED_ROLES))],
    since_minutes: int = Query(15, ge=1, le=1440),
    target: str | None = None,
):
    sql = (
        "SELECT ts, target_kind::text AS target_kind, target_name, "
        "cpu_pct, mem_pct, mem_bytes "
        "FROM config.resource_metrics "
        "WHERE ts > NOW() - make_interval(mins => :m)"
    )
    params: dict = {"m": since_minutes}
    if target:
        sql += " AND target_name = :t"
        params["t"] = target
    sql += " ORDER BY ts ASC"
    rows = (await db.execute(text(sql), params)).mappings().all()
    return [HistoryPoint(**dict(r)) for r in rows]

from __future__ import annotations
import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.schemas.settings import DashboardOut
from app.services import dashboard_service as svc

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
async def get_dashboard(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    stats, sprint, health = await asyncio.gather(
        svc.get_task_stats(db),
        svc.get_active_sprint(db),
        svc.get_system_health(),
    )
    return DashboardOut(stats=stats, jira_sprint=sprint, system_health=health)

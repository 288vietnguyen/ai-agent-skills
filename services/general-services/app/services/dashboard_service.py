from __future__ import annotations
from datetime import datetime, timezone, timedelta

import httpx
from sqlalchemy import func, select, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.settings import TaskReadOnly, JiraSprint
from app.schemas.settings import TaskStats, JiraSprintSummary, SystemHealth
from app.config import settings as cfg


async def get_task_stats(db: AsyncSession) -> TaskStats:
    today_start = datetime.now(tz=timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    rows = await db.execute(
        select(TaskReadOnly.status, func.count().label("n"))
        .where(TaskReadOnly.created_at >= today_start)
        .group_by(TaskReadOnly.status)
    )
    counts: dict[str, int] = {r.status: r.n for r in rows}

    return TaskStats(
        total_today=sum(counts.values()),
        running=counts.get("running", 0),
        queued=counts.get("queued", 0),
        paused=counts.get("paused", 0),
        failed=counts.get("failed", 0),
        completed=counts.get("completed", 0),
    )


async def get_active_sprint(db: AsyncSession) -> JiraSprintSummary | None:
    result = await db.execute(
        select(JiraSprint)
        .where(JiraSprint.status == "active")
        .order_by(JiraSprint.start_date.desc())
        .limit(1)
    )
    sprint = result.scalar_one_or_none()
    if not sprint:
        return None

    total = sprint.total_story_points or 1
    pct = int((sprint.completed_story_points / total) * 100)

    return JiraSprintSummary(
        name=sprint.name,
        status=sprint.status,
        progress_pct=min(pct, 100),
        total_points=sprint.total_story_points,
        completed_points=sprint.completed_story_points,
        start_date=sprint.start_date,
        end_date=sprint.end_date,
    )


async def get_system_health() -> SystemHealth:
    """Ping each backend service health endpoint. Defaults to 'unknown' on failure."""
    services = {
        "auth_service": f"{cfg.auth_service_url}/health",
    }
    results: dict[str, str] = {}

    async with httpx.AsyncClient(timeout=2) as client:
        for name, url in services.items():
            try:
                r = await client.get(url)
                data = r.json()
                results[name] = data.get("status", "ok" if r.status_code == 200 else "error")
            except Exception:
                results[name] = "unreachable"

    return SystemHealth(
        auth_service=results.get("auth_service", "unknown"),
        supervisor_service="unknown",  # populated when SupervisorService is built
        queue_worker="unknown",
        mcp_bridge="unknown",
    )

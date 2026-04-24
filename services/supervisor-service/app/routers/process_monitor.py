from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.models.supervisor import Agent, Task
from app.routers.tasks import _to_task_out
from app.routers.agents import _agent_with_load
from app.schemas.supervisor import ProcessMonitorOut, TaskOut, AgentOut

router = APIRouter(prefix="/process-monitor", tags=["process-monitor"])


@router.get("", response_model=ProcessMonitorOut)
async def process_monitor(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    # Aggregate task stats
    stats_result = await db.execute(
        select(Task.status, func.count().label("count"))
        .group_by(Task.status)
    )
    rows = stats_result.all()
    stats = {row.status: row.count for row in rows}
    summary = {
        "total": sum(stats.values()),
        "running": stats.get("running", 0),
        "queued": stats.get("queued", 0),
        "paused": stats.get("paused", 0),
        "completed": stats.get("completed", 0),
        "failed": stats.get("failed", 0),
        "cancelled": stats.get("cancelled", 0),
    }

    # Agents
    agent_result = await db.execute(select(Agent).order_by(Agent.name))
    agents = agent_result.scalars().all()
    agents_out = [await _agent_with_load(db, a) for a in agents]

    # Active tasks
    task_result = await db.execute(
        select(Task)
        .options(selectinload(Task.agent), selectinload(Task.steps))
        .where(Task.status.in_(["running", "queued", "paused"]))
        .order_by(Task.created_at.desc())
        .limit(100)
    )
    tasks = task_result.scalars().all()

    return ProcessMonitorOut(
        stats=summary,
        agents=agents_out,
        tasks=[_to_task_out(t) for t in tasks],
    )

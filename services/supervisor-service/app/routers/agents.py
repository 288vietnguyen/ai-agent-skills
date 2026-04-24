import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.models.supervisor import Agent, Task
from app.schemas.supervisor import AgentOut, AgentHeartbeatIn

router = APIRouter(prefix="/agents", tags=["agents"])


async def _agent_with_load(db: AsyncSession, agent: Agent) -> AgentOut:
    count_result = await db.execute(
        select(func.count()).select_from(Task).where(
            Task.assigned_agent_id == agent.id,
            Task.status.in_(["running", "queued"]),
        )
    )
    active = count_result.scalar_one()
    out = AgentOut.model_validate(agent)
    out.active_task_count = active
    return out


@router.get("", response_model=list[AgentOut])
async def list_agents(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(select(Agent).order_by(Agent.name))
    agents = result.scalars().all()
    return [await _agent_with_load(db, a) for a in agents]


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(
    agent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return await _agent_with_load(db, agent)


@router.post("/{agent_id}/heartbeat", response_model=AgentOut)
async def agent_heartbeat(
    agent_id: uuid.UUID,
    body: AgentHeartbeatIn,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")

    agent.status = body.status
    agent.last_heartbeat_at = datetime.utcnow()
    await db.commit()
    await db.refresh(agent)
    return await _agent_with_load(db, agent)

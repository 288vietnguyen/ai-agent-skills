from __future__ import annotations
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.models.settings import JiraSprint, JiraTask
from app.schemas.settings import JiraSprintOut, JiraTaskOut

router = APIRouter(prefix="/jira", tags=["jira"])


@router.get("/sprints", response_model=list[JiraSprintOut])
async def list_sprints(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    rows = await db.execute(
        select(JiraSprint).order_by(JiraSprint.start_date.desc()).limit(10)
    )
    return [
        JiraSprintOut(
            id=str(s.id),
            name=s.name,
            status=s.status,
            start_date=s.start_date,
            end_date=s.end_date,
            total_story_points=s.total_story_points,
            completed_story_points=s.completed_story_points,
        )
        for s in rows.scalars().all()
    ]


@router.get("/sprints/{sprint_id}/tasks", response_model=list[JiraTaskOut])
async def list_sprint_tasks(
    sprint_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    sprint = await db.get(JiraSprint, sprint_id)
    if not sprint:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint not found")

    rows = await db.execute(
        select(JiraTask)
        .where(JiraTask.sprint_id == sprint_id)
        .order_by(JiraTask.jira_key)
    )
    return [
        JiraTaskOut(
            id=str(t.id),
            jira_key=t.jira_key,
            summary=t.summary,
            priority=t.priority,
            status=t.status,
            due_date=t.due_date,
            jira_url=t.jira_url,
        )
        for t in rows.scalars().all()
    ]

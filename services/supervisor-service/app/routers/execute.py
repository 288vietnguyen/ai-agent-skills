import asyncio
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.deps import require_permission
from app.models.supervisor import Task, TaskStep
from app.schemas.supervisor import TaskOut, TaskDetailOut, TaskStepOut
from app.routers.tasks import _to_task_out
from app.services.supervisor import run_task
from app.services.skills import list_skills, resolve_skill
from app.services.skills.registry import resolve_action, get_step_names

logger = logging.getLogger("supervisor.execute")

router = APIRouter(prefix="/tasks", tags=["execute"])


@router.post("/{task_id}/execute", response_model=TaskDetailOut, status_code=status.HTTP_202_ACCEPTED)
async def execute_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_permission("task_queue", "execute")),
):
    result = await db.execute(
        select(Task)
        .options(selectinload(Task.steps))
        .where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    if task.status not in ("queued", "failed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Task status is '{task.status}' — only queued or failed tasks can be executed",
        )

    # Resolve skill — prefer action registry (tags), fall back to category
    labels = task.labels or {}
    tags = labels.get("tags", [])
    action_def = resolve_action(tags) if tags else None

    if action_def:
        skill_name = action_def["skill"]
        step_names = get_step_names(action_def)
    else:
        skill_name = labels.get("category") or task.pipeline or ""
        step_names = None
        if not skill_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"No tags or category set. Add labels.tags or labels.category — available skills: {list_skills()}",
            )

    # Reset failed task for retry
    if task.status == "failed":
        task.error_message = None
        task.started_at = None
        task.completed_at = None
        task.progress_pct = 0
        for step in task.steps:
            step.status = "pending"
            step.started_at = None
            step.completed_at = None
            step.duration_ms = None
            step.error_message = None
        await db.commit()
        await db.refresh(task)

    # Pre-create steps synchronously so frontend sees them immediately
    if not task.steps:
        skill = resolve_skill(skill_name)
        names = step_names or (skill.default_step_names if skill else None) or ["Prepare", "Execute", "Verify"]
        for i, name in enumerate(names, 1):
            db.add(TaskStep(task_id=task_id, step_order=i, name=name, status="pending"))
        await db.commit()
        await db.refresh(task)

    # Fire background execution — non-blocking
    async def _run_with_log():
        try:
            await run_task(task_id)
        except Exception:
            logger.exception("Background run_task %s crashed", task_id)

    asyncio.create_task(_run_with_log())
    logger.info("execute dispatched task_id=%s skill=%s action=%s", task_id, skill_name, action_def["action"] if action_def else None)

    steps_completed = sum(1 for s in task.steps if s.status == "completed")
    steps_total = len(task.steps)
    return TaskDetailOut(
        **_to_task_out(task).model_dump(),
        description=task.description,
        steps=[TaskStepOut.model_validate(s) for s in task.steps],
        labels=task.labels,
        steps_completed=steps_completed,
        steps_total=steps_total,
        subagent=task.subagent,
        task_metadata=task.task_metadata,
    )

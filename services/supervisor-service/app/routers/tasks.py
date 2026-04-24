import asyncio
import json
import uuid
from datetime import datetime, date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth, require_permission, ws_auth
from app.models.supervisor import Agent, Task, TaskStep, TaskLog, TaskResource
from app.redis_client import get_redis
from app.schemas.supervisor import (
    TaskOut, TaskDetailOut, TaskCreate, TaskUpdate,
    TaskLogCreate, TaskLogOut, TaskStepOut, TaskStepUpdate, TaskResourcesOut,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])

TASK_EVENTS_CHANNEL = "tasks:events:{task_id}"


def _elapsed(started_at: datetime | None) -> str | None:
    if not started_at:
        return None
    delta = datetime.utcnow() - started_at
    s = int(delta.total_seconds())
    return f"{s // 60}m {s % 60}s" if s >= 60 else f"{s}s"


def _to_task_out(task: Task) -> TaskOut:
    steps_completed = sum(1 for s in task.steps if s.status == "completed") if task.steps else 0
    steps_total = len(task.steps) if task.steps else 0
    return TaskOut(
        id=task.id,
        task_code=task.task_code,
        name=task.name,
        status=task.status,
        priority=task.priority,
        pipeline=task.pipeline,
        assigned_agent_id=task.assigned_agent_id,
        agent_name=task.agent.name if task.agent else None,
        tags=task.tags,
        timeout_minutes=task.timeout_minutes,
        progress_pct=task.progress_pct,
        steps_completed=steps_completed,
        steps_total=steps_total,
        elapsed=_elapsed(task.started_at),
        created_at=task.created_at,
        started_at=task.started_at,
        completed_at=task.completed_at,
        error_message=task.error_message,
    )


def _generate_task_code() -> str:
    today = date.today().strftime("%Y%m%d")
    suffix = str(uuid.uuid4())[:4].upper()
    return f"TASK-{today}-{suffix}"


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    status_filter: str | None = Query(None, alias="status"),
    agent_id: uuid.UUID | None = Query(None),
    search: str | None = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    q = (
        select(Task)
        .options(selectinload(Task.agent), selectinload(Task.steps))
        .order_by(Task.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    conditions = []
    if status_filter:
        conditions.append(Task.status == status_filter)
    if agent_id:
        conditions.append(Task.assigned_agent_id == agent_id)
    if search:
        conditions.append(Task.name.ilike(f"%{search}%"))
    if conditions:
        q = q.where(and_(*conditions))

    result = await db.execute(q)
    tasks = result.scalars().all()
    return [_to_task_out(t) for t in tasks]


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_permission("task_queue", "create")),
):
    task = Task(
        task_code=_generate_task_code(),
        name=body.name,
        description=body.description,
        priority=body.priority,
        pipeline=body.pipeline,
        assigned_agent_id=body.assigned_agent_id,
        created_by=uuid.UUID(payload["sub"]),
        tags=body.tags,
        labels=body.labels,
        timeout_minutes=body.timeout_minutes,
    )
    db.add(task)
    await db.flush()

    if body.steps:
        for i, step_name in enumerate(body.steps, start=1):
            db.add(TaskStep(task_id=task.id, step_order=i, name=step_name))

    await db.commit()
    await db.refresh(task)

    # reload with relationships
    result = await db.execute(
        select(Task)
        .options(selectinload(Task.agent), selectinload(Task.steps))
        .where(Task.id == task.id)
    )
    task = result.scalar_one()
    return _to_task_out(task)


@router.get("/{task_id}", response_model=TaskDetailOut)
async def get_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(Task)
        .options(
            selectinload(Task.agent),
            selectinload(Task.steps),
            selectinload(Task.resources),
        )
        .where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    latest_res = sorted(task.resources, key=lambda r: r.recorded_at, reverse=True)
    resources = None
    if latest_res:
        r = latest_res[0]
        resources = TaskResourcesOut(
            cpu_pct=float(r.cpu_pct) if r.cpu_pct is not None else None,
            mem_pct=float(r.memory_pct) if r.memory_pct is not None else None,
            disk_io_mbps=float(r.disk_io_mbps) if r.disk_io_mbps is not None else None,
            net_mbps=float(r.network_mbps) if r.network_mbps is not None else None,
        )

    steps_completed = sum(1 for s in task.steps if s.status == "completed")

    return TaskDetailOut(
        id=task.id,
        task_code=task.task_code,
        name=task.name,
        description=task.description,
        status=task.status,
        priority=task.priority,
        pipeline=task.pipeline,
        assigned_agent_id=task.assigned_agent_id,
        agent_name=task.agent.name if task.agent else None,
        tags=task.tags,
        labels=task.labels,
        timeout_minutes=task.timeout_minutes,
        progress_pct=task.progress_pct,
        steps_completed=steps_completed,
        steps_total=len(task.steps),
        elapsed=_elapsed(task.started_at),
        created_at=task.created_at,
        started_at=task.started_at,
        completed_at=task.completed_at,
        error_message=task.error_message,
        steps=[TaskStepOut.model_validate(s) for s in task.steps],
        resources=resources,
    )


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID,
    body: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(Task)
        .options(selectinload(Task.agent), selectinload(Task.steps))
        .where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    if body.status is not None:
        if body.status == "running" and task.started_at is None:
            task.started_at = datetime.utcnow()
        elif body.status in ("completed", "failed", "cancelled"):
            task.completed_at = datetime.utcnow()
        task.status = body.status

    if body.priority is not None:
        task.priority = body.priority
    if body.assigned_agent_id is not None:
        task.assigned_agent_id = body.assigned_agent_id
    if body.progress_pct is not None:
        task.progress_pct = body.progress_pct
    if body.error_message is not None:
        task.error_message = body.error_message

    await db.commit()
    await db.refresh(task)

    result = await db.execute(
        select(Task)
        .options(selectinload(Task.agent), selectinload(Task.steps))
        .where(Task.id == task_id)
    )
    refreshed = result.scalar_one()

    try:
        redis = get_redis()
        channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))
        event = {
            "type": "status_changed",
            "task_id": str(task_id),
            "status": refreshed.status,
            "progress_pct": refreshed.progress_pct,
            "steps_completed": sum(1 for s in refreshed.steps if s.status == "completed"),
        }
        await redis.publish(channel, json.dumps(event))
    except Exception:
        pass

    return _to_task_out(refreshed)


@router.post("/{task_id}/clone", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def clone_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_permission("task_queue", "create")),
):
    result = await db.execute(
        select(Task).options(selectinload(Task.steps)).where(Task.id == task_id)
    )
    original = result.scalar_one_or_none()
    if not original:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    clone = Task(
        task_code=_generate_task_code(),
        name=original.name,
        description=original.description,
        priority=original.priority,
        pipeline=original.pipeline,
        assigned_agent_id=original.assigned_agent_id,
        created_by=uuid.UUID(payload["sub"]),
        tags=original.tags,
        labels=original.labels,
        timeout_minutes=original.timeout_minutes,
    )
    db.add(clone)
    await db.flush()

    for s in original.steps:
        db.add(TaskStep(task_id=clone.id, step_order=s.step_order, name=s.name))

    await db.commit()

    result = await db.execute(
        select(Task)
        .options(selectinload(Task.agent), selectinload(Task.steps))
        .where(Task.id == clone.id)
    )
    return _to_task_out(result.scalar_one())


@router.get("/{task_id}/logs", response_model=list[TaskLogOut])
async def get_task_logs(
    task_id: uuid.UUID,
    stream: bool = Query(False),
    limit: int = Query(200, le=1000),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
    _: dict = Depends(require_auth),
):
    if stream:
        return await _stream_logs(task_id, request)

    result = await db.execute(
        select(TaskLog)
        .where(TaskLog.task_id == task_id)
        .order_by(TaskLog.logged_at)
        .limit(limit)
        .offset(offset)
    )
    return [TaskLogOut.model_validate(log) for log in result.scalars().all()]


async def _stream_logs(task_id: uuid.UUID, request: Request):
    """SSE stream of live task logs via Redis pub/sub."""
    redis = get_redis()
    channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))

    async def event_generator():
        pubsub = redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            async for message in pubsub.listen():
                if await request.is_disconnected():
                    break
                if message["type"] == "message":
                    yield f"data: {message['data']}\n\n"
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/{task_id}/logs", status_code=status.HTTP_204_NO_CONTENT)
async def append_task_log(
    task_id: uuid.UUID,
    body: TaskLogCreate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    log_entry = TaskLog(task_id=task_id, level=body.level, message=body.message, step_id=body.step_id)
    db.add(log_entry)
    await db.commit()
    await db.refresh(log_entry)

    try:
        redis = get_redis()
        channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))
        await redis.publish(channel, json.dumps({
            "type": "log",
            "level": log_entry.level,
            "message": log_entry.message,
            "logged_at": log_entry.logged_at.isoformat(),
        }))
    except Exception:
        pass


@router.patch("/{task_id}/steps/{step_order}", response_model=TaskStepOut)
async def update_task_step(
    task_id: uuid.UUID,
    step_order: int,
    body: TaskStepUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(TaskStep).where(
            TaskStep.task_id == task_id,
            TaskStep.step_order == step_order,
        )
    )
    step = result.scalar_one_or_none()
    if not step:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Step not found")

    if body.status == "running":
        step.started_at = datetime.utcnow()
    elif body.status in ("completed", "failed", "skipped"):
        step.completed_at = datetime.utcnow()
        if step.started_at:
            delta = step.completed_at - step.started_at
            step.duration_ms = int(delta.total_seconds() * 1000)

    step.status = body.status
    await db.commit()
    await db.refresh(step)
    return TaskStepOut.model_validate(step)

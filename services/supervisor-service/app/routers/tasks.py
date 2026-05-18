import asyncio
import json
import uuid
from datetime import datetime, date, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.deps import require_auth, require_permission, ws_auth

_bearer_opt = HTTPBearer(auto_error=False)
from app.models.supervisor import Task, TaskStep, TaskLog
from app.redis_client import get_redis
from app.schemas.supervisor import (
    TaskOut, TaskDetailOut, TaskCreate, TaskUpdate,
    TaskLogCreate, TaskLogOut, TaskStepOut, TaskStepUpdate,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])

TASK_EVENTS_CHANNEL = "tasks:events:{task_id}"


def _elapsed(started_at: datetime | None) -> str | None:
    if not started_at:
        return None
    delta = datetime.now(timezone.utc) - started_at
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
        subagent=task.subagent,
        labels=task.labels,
    )


def _generate_task_code() -> str:
    today = date.today().strftime("%Y%m%d")
    suffix = str(uuid.uuid4())[:4].upper()
    return f"TASK-{today}-{suffix}"


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    status_filter: str | None = Query(None, alias="status"),
    search: str | None = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    q = (
        select(Task)
        .options(selectinload(Task.steps))
        .order_by(Task.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    conditions = []
    if status_filter:
        conditions.append(Task.status == status_filter)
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

    result = await db.execute(
        select(Task).options(selectinload(Task.steps)).where(Task.id == task.id)
    )
    return _to_task_out(result.scalar_one())


@router.get("/{task_id}", response_model=TaskDetailOut)
async def get_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(Task).options(selectinload(Task.steps)).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    steps_completed = sum(1 for s in task.steps if s.status == "completed")

    return TaskDetailOut(
        id=task.id,
        task_code=task.task_code,
        name=task.name,
        description=task.description,
        status=task.status,
        priority=task.priority,
        pipeline=task.pipeline,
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
        subagent=task.subagent,
        task_metadata=task.task_metadata,
    )


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID,
    body: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(Task).options(selectinload(Task.steps)).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    if body.status is not None:
        if body.status == "running" and task.started_at is None:
            task.started_at = datetime.now(timezone.utc)
        elif body.status in ("completed", "failed", "cancelled"):
            task.completed_at = datetime.now(timezone.utc)
        task.status = body.status

    if body.priority is not None:
        task.priority = body.priority
    if body.progress_pct is not None:
        task.progress_pct = body.progress_pct
    if body.error_message is not None:
        task.error_message = body.error_message

    await db.commit()
    await db.refresh(task)

    result = await db.execute(
        select(Task).options(selectinload(Task.steps)).where(Task.id == task_id)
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
    token: str | None = Query(default=None),
    limit: int = Query(200, le=1000),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_opt),
):
    # Auth: Bearer header (normal REST) OR query param token (EventSource can't set headers)
    if credentials:
        await require_auth(credentials)
    elif token:
        await ws_auth(token)
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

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
    """SSE: subscribe Redis first, replay DB history, stream live, close on task end."""
    redis = get_redis()
    channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))

    async def event_generator():
        # Subscribe before reading history to avoid missing events published during replay
        pubsub = redis.pubsub()
        await pubsub.subscribe(channel)

        try:
            async with AsyncSessionLocal() as db:
                task_res = await db.execute(select(Task).where(Task.id == task_id))
                task = task_res.scalar_one_or_none()

                log_res = await db.execute(
                    select(TaskLog)
                    .where(TaskLog.task_id == task_id)
                    .order_by(TaskLog.logged_at)
                    .limit(1000)
                )
                for log in log_res.scalars().all():
                    yield f"data: {json.dumps({'type': 'log', 'level': log.level, 'message': log.message, 'logged_at': log.logged_at.isoformat()})}\n\n"

                # Task already finished — send done and close
                if task and task.status in ("completed", "failed", "cancelled"):
                    yield f"data: {json.dumps({'type': 'done'})}\n\n"
                    return

            # Stream live until task ends or client disconnects
            async for message in pubsub.listen():
                if await request.is_disconnected():
                    break
                if message["type"] != "message":
                    continue
                yield f"data: {message['data']}\n\n"
                try:
                    parsed = json.loads(message["data"])
                    if parsed.get("type") == "status_changed" and parsed.get("status") in ("completed", "failed", "cancelled"):
                        yield f"data: {json.dumps({'type': 'done'})}\n\n"
                        break
                except (json.JSONDecodeError, KeyError):
                    pass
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
        step.started_at = datetime.now(timezone.utc)
    elif body.status in ("completed", "failed", "skipped"):
        step.completed_at = datetime.now(timezone.utc)
        if step.started_at:
            delta = step.completed_at - step.started_at
            step.duration_ms = int(delta.total_seconds() * 1000)

    step.status = body.status
    await db.commit()
    await db.refresh(step)
    return TaskStepOut.model_validate(step)

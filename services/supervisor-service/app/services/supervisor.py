"""Task execution orchestrator.

Flow:
  run_task(task_id)
    → resolve skill from task.labels["category"] / task.pipeline
    → summarize_context via LLM + memory palace
    → _spawn_agent(task, skill, context_summary)
        → skill.execute(task, context_summary, db, publish_log)
            → step-by-step execution with live log/state streaming
    → append result to memory palace
    → mark task completed / failed
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models.supervisor import Task, TaskLog
from app.redis_client import get_redis
from app.services import llm_service, memory_service
from app.services.skills import resolve_skill

logger = logging.getLogger("supervisor.orchestrator")

TASK_EVENTS_CHANNEL = "tasks:events:{task_id}"


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _publish_log(
    task_id: uuid.UUID,
    level: str,
    message: str,
    step_id: uuid.UUID | None = None,
) -> None:
    """Write log to DB and broadcast to Redis pub/sub."""
    async with AsyncSessionLocal() as db:
        entry = TaskLog(task_id=task_id, level=level, message=message, step_id=step_id)
        db.add(entry)
        await db.commit()
        await db.refresh(entry)
        logged_at = entry.logged_at

    try:
        redis = get_redis()
        channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))
        await redis.publish(channel, json.dumps({
            "type": "log",
            "level": level,
            "message": message,
            "logged_at": logged_at.isoformat(),
        }))
    except Exception as exc:
        logger.warning("Redis publish failed: %s", exc)


async def _publish_state(
    task_id: uuid.UUID,
    status: str,
    progress_pct: int = 0,
    steps_completed: int = 0,
) -> None:
    try:
        redis = get_redis()
        channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))
        await redis.publish(channel, json.dumps({
            "type": "status_changed",
            "task_id": str(task_id),
            "status": status,
            "progress_pct": progress_pct,
            "steps_completed": steps_completed,
        }))
    except Exception as exc:
        logger.warning("Redis state publish failed: %s", exc)


# ── Public entry point ────────────────────────────────────────────────────────

async def run_task(task_id: uuid.UUID) -> None:
    """Main execution loop. Spawned as a background asyncio task from the execute endpoint."""

    async def pub(level: str, msg: str, step_id: uuid.UUID | None = None) -> None:
        await _publish_log(task_id, level, msg, step_id)

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Task)
            .options(selectinload(Task.steps))
            .where(Task.id == task_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            logger.error("run_task: task %s not found", task_id)
            return

        # Mark running
        task.status = "running"
        task.started_at = datetime.now(timezone.utc)
        await db.commit()
        await _publish_state(task_id, "running", 0)
        await pub("INFO", f"Task {task.task_code} execution started")

        try:
            # 1. Resolve skill from category label or pipeline field
            category = (task.labels or {}).get("category") or task.pipeline or ""
            skill = resolve_skill(category)
            if not skill:
                available = ["vault", "terraform", "gitlab"]
                raise ValueError(
                    f"Unknown skill category: '{category}'. "
                    f"Set task.labels.category to one of: {available}"
                )

            await pub("INFO", f"Skill resolved: {skill.name} (category='{category}')")
            await _publish_state(task_id, "running", 10)

            # 2. Load memory context + LLM summarization
            await pub("INFO", "Loading memory palace context...")
            memory_ctx = await memory_service.read_context(skill.name)

            await pub("INFO", "Summarizing task context via LLM...")
            context_summary = await llm_service.summarize_context(
                task_name=task.name,
                description=task.description or "",
                memory_ctx=memory_ctx,
                skill_name=skill.name,
            )
            await pub("INFO", f"Context: {context_summary[:400]}")
            await _publish_state(task_id, "running", 25)

            # 3. Spawn subagent
            await pub("INFO", f"Spawning subagent — skill={skill.name}")
            result_summary = await _spawn_agent(task, skill, context_summary, task_id)
            await _publish_state(task_id, "running", 90)

            # 4. Persist result to memory palace
            await memory_service.append_result(skill.name, task.task_code, result_summary)
            await pub("INFO", "Memory palace updated with task result")

            # 5. Mark completed
            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc)
            task.progress_pct = 100
            await db.commit()
            await _publish_state(task_id, "completed", 100)
            await pub("INFO", f"Task {task.task_code} completed — {result_summary}")

        except Exception as exc:
            logger.exception("run_task %s failed", task_id)
            task.status = "failed"
            task.error_message = str(exc)
            task.completed_at = datetime.now(timezone.utc)
            await db.commit()
            await _publish_state(task_id, "failed", task.progress_pct or 0)
            await pub("ERROR", f"Execution failed: {exc}")


async def _spawn_agent(
    task: Task,
    skill,
    context_summary: str,
    task_id: uuid.UUID,
) -> str:
    """Run the skill as a subagent with a bound publish_log callback."""
    async def pub(level: str, msg: str, step_id: uuid.UUID | None = None) -> None:
        await _publish_log(task_id, level, msg, step_id)

    await pub("INFO", f"[SubAgent:{skill.name}] Initializing")

    async with AsyncSessionLocal() as db:
        result = await skill.execute(task, context_summary, db, pub)

    await pub("INFO", f"[SubAgent:{skill.name}] Finished — {result}")
    return result

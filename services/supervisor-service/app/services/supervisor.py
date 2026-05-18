"""Task execution orchestrator.

Flow:
  run_task(task_id)
    → resolve skill from task.labels["category"] / task.pipeline
    → summarize_context via LLM + memory palace
    → docker_agent.spawn_container(skill_name, task, context_summary)
        → docker run dso-skill-runner (isolated container)
            → runner.py loads skill, connects to DB, executes steps
            → streams JSON log lines to stdout → supervisor publishes to Redis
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
from app.models.supervisor import Task, TaskLog, TaskStep
from app.redis_client import get_redis
from app.services import llm_service, memory_service
from app.services.docker_agent import spawn_container
from app.services.skills import resolve_skill
from app.services.skills.registry import resolve_action, get_step_names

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
        logger.info("[%s] execution started", task.task_code)
        await pub("INFO", f"Task {task.task_code} execution started")

        try:
            # 1. Resolve skill — prefer action registry (tags), fall back to category label
            labels = task.labels or {}
            tags = labels.get("tags", [])
            action_def = resolve_action(tags) if tags else None

            if action_def:
                skill_name = action_def["skill"]
                step_names = get_step_names(action_def)
                logger.info("[%s] action=%s tags=%s", task.task_code, action_def["action"], tags)
                await pub("INFO", f"Action resolved: {action_def['action']} (tags={tags})")
            else:
                category = labels.get("category") or task.pipeline or ""
                skill_name = category
                step_names = None
                logger.info("[%s] category=%s (no tags)", task.task_code, category)
                await pub("INFO", f"Skill resolved from category: '{category}'")

            skill = resolve_skill(skill_name)
            if not skill:
                available = ["vault", "terraform", "gitlab"]
                raise ValueError(
                    f"Unknown skill: '{skill_name}'. "
                    f"Set labels.tags or labels.category to one of: {available}"
                )

            # Pre-create steps so frontend sees them before the container starts
            if not task.steps:
                names = step_names or skill.default_step_names or ["Prepare", "Execute", "Verify"]
                for i, name in enumerate(names, 1):
                    db.add(TaskStep(task_id=task_id, step_order=i, name=name, status="pending"))
                await db.commit()
                await db.refresh(task)

            await _publish_state(task_id, "running", 10)

            # 2. LLM processing — action path: format raw input → structured JSON
            #                      category path: summarize context
            await pub("INFO", "Loading memory palace context...")
            memory_ctx = await memory_service.read_context(skill.name)

            if action_def:
                await pub("INFO", f"Formatting skill input via LLM (action={action_def['action']})...")
                skill_input = await llm_service.format_skill_input(
                    raw_input=task.description or "",
                    action_def=action_def,
                )
                context_summary = f"Action: {action_def['action']}"
                logger.info("[%s] skill_input=%s", task.task_code, skill_input)
                await pub("INFO", f"Skill input formatted: {skill_input}")
            else:
                skill_input = None
                await pub("INFO", "Summarizing task context via LLM...")
                context_summary = await llm_service.summarize_context(
                    task_name=task.name,
                    description=task.description or "",
                    memory_ctx=memory_ctx,
                    skill_name=skill.name,
                    task_labels=labels,
                )
                await pub("INFO", f"Context: {context_summary[:400]}")

            await _publish_state(task_id, "running", 25)

            # 3. Spawn subagent as Podman container
            container_name = f"dso-skill-{uuid.uuid4().hex[:12]}"
            task.subagent = container_name
            task.task_metadata = {**(task.task_metadata or {}), "subagent": container_name}
            await db.commit()

            logger.info("[%s] spawning podman container=%s skill=%s", task.task_code, container_name, skill.name)
            await pub("INFO", f"Spawning Podman subagent — container={container_name} skill={skill.name}")

            async def pub_step(step_id: uuid.UUID, step_order: int, name: str, status: str) -> None:
                try:
                    redis = get_redis()
                    channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))
                    await redis.publish(channel, json.dumps({
                        "type": "step_update",
                        "step_id": str(step_id),
                        "step_order": step_order,
                        "name": name,
                        "status": status,
                    }))
                except Exception as exc:
                    logger.warning("Redis step publish failed: %s", exc)

            result_summary = await spawn_container(
                skill_name=skill.name,
                task=task,
                context_summary=context_summary,
                task_id=task_id,
                skill_input=skill_input,
                publish_log=pub,
                publish_step=pub_step,
                container_name=container_name,
            )
            await _publish_state(task_id, "running", 90)

            # Store result from skill execution
            try:
                result_data = json.loads(result_summary)
            except (json.JSONDecodeError, ValueError):
                result_data = {"status": "completed", "result": {"message": result_summary}}
            task.task_metadata = {**(task.task_metadata or {}), "result": result_data}

            # 4. Persist result to memory palace
            await memory_service.append_result(skill.name, task.task_code, result_summary)
            await pub("INFO", "Memory palace updated with task result")

            # 5. Mark completed
            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc)
            task.progress_pct = 100
            await db.commit()
            await _publish_state(task_id, "completed", 100)
            logger.info("[%s] completed — %s", task.task_code, result_summary)
            await pub("INFO", f"Task {task.task_code} completed — {result_summary}")

        except Exception as exc:
            logger.exception("[%s] run_task failed: %s", task_id, exc)
            task.status = "failed"
            task.error_message = str(exc)
            task.completed_at = datetime.now(timezone.utc)
            await db.commit()
            await _publish_state(task_id, "failed", task.progress_pct or 0)
            await pub("ERROR", f"Execution failed: {exc}")



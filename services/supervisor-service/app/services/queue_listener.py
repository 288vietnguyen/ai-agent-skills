"""Redis subscriber for queue auto-dispatch.

Listens on 'queue:auto_dispatch'. For each message, verifies task is still
queued (guard against double-dispatch race), then calls run_task.
"""
import asyncio
import json
import logging
import uuid

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.supervisor import Task
from app.redis_client import get_redis

logger = logging.getLogger("supervisor.queue_listener")

_CHANNEL = "queue:auto_dispatch"


async def _dispatch(task_id_str: str) -> None:
    try:
        task_id = uuid.UUID(task_id_str)
    except ValueError:
        logger.warning("Invalid task_id in dispatch message: %s", task_id_str)
        return

    # Guard: skip if task was already picked up (prevents double-dispatch race)
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task or task.status != "queued":
            logger.debug("Skip dispatch task=%s (status=%s)", task_id_str, task.status if task else "missing")
            return

    from app.services.supervisor import run_task
    logger.info("Auto-executing task=%s", task_id_str)
    asyncio.create_task(_safe_run(task_id))


async def _safe_run(task_id: uuid.UUID) -> None:
    from app.services.supervisor import run_task
    try:
        await run_task(task_id)
    except Exception:
        logger.exception("Auto-dispatch run_task %s crashed", task_id)


async def run_queue_listener() -> None:
    """Subscribe to Redis and dispatch tasks. Runs until cancelled."""
    redis = get_redis()
    pubsub = redis.pubsub()
    await pubsub.subscribe(_CHANNEL)
    logger.info("Queue listener subscribed to %s", _CHANNEL)

    try:
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            try:
                data = json.loads(message["data"])
                task_id_str = data.get("task_id", "")
                if task_id_str:
                    asyncio.create_task(_dispatch(task_id_str))
            except (json.JSONDecodeError, KeyError):
                logger.warning("Bad queue message: %s", message["data"])
    except asyncio.CancelledError:
        pass
    finally:
        await pubsub.unsubscribe(_CHANNEL)
        await pubsub.aclose()
        logger.info("Queue listener stopped")

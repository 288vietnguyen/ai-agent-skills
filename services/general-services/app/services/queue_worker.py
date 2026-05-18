"""Background queue worker.

Polls task queue every POLL_INTERVAL seconds. Compares running task count against
AdminSettings.max_concurrent_tasks. Publishes queued task IDs to Redis channel
'queue:auto_dispatch' — supervisor-service subscribes and calls run_task for each.
"""
import asyncio
import json
import logging

from sqlalchemy import func, select

from app.database import AsyncSessionLocal
from app.models.settings import AdminSettings, TaskReadOnly
from app.redis_client import get_redis

logger = logging.getLogger("general.queue_worker")

_CHANNEL = "queue:auto_dispatch"
_POLL_INTERVAL = 5
_DEFAULT_MAX_CONCURRENT = 5


async def _tick() -> None:
    async with AsyncSessionLocal() as db:
        row = await db.execute(select(AdminSettings).limit(1))
        admin = row.scalar_one_or_none()
        max_concurrent = admin.max_concurrent_tasks if admin else _DEFAULT_MAX_CONCURRENT

        running = (await db.execute(
            select(func.count()).select_from(TaskReadOnly).where(TaskReadOnly.status == "running")
        )).scalar_one()

        slots = max_concurrent - running
        if slots <= 0:
            logger.debug("No slots available (running=%d max=%d)", running, max_concurrent)
            return

        queued = (await db.execute(
            select(TaskReadOnly.id)
            .where(TaskReadOnly.status == "queued")
            .order_by(TaskReadOnly.created_at)
            .limit(slots)
        )).all()

    if not queued:
        return

    redis = get_redis()
    for (task_id,) in queued:
        await redis.publish(_CHANNEL, json.dumps({"task_id": str(task_id)}))
        logger.info("Dispatched task_id=%s (running=%d/%d)", task_id, running, max_concurrent)


async def run_queue_worker() -> None:
    """Infinite polling loop — started at app startup, cancelled on shutdown."""
    logger.info("Queue worker started (poll_interval=%ds)", _POLL_INTERVAL)
    while True:
        try:
            await _tick()
        except Exception:
            logger.exception("Queue worker tick failed")
        await asyncio.sleep(_POLL_INTERVAL)

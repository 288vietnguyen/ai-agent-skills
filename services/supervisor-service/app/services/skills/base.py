import uuid
from typing import Callable, Awaitable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.supervisor import Task

# publish_log(level, message, step_id) → None
PublishLog = Callable[[str, str, uuid.UUID | None], Awaitable[None]]


class BaseSkill:
    name: str = "base"

    async def execute(
        self,
        task: Task,
        context_summary: str,
        db: AsyncSession,
        publish_log: PublishLog,
    ) -> str:
        raise NotImplementedError

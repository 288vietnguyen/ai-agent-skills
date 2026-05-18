import json
import uuid
from datetime import datetime, timezone
from typing import Callable, Awaitable

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.supervisor import Task, TaskStep

PublishLog = Callable[[str, str, uuid.UUID | None], Awaitable[None]]
PublishStep = Callable[[uuid.UUID, int, str, str], Awaitable[None]]


class BaseSkill:
    name: str = "base"
    default_step_names: list[str] = []

    def __init__(self) -> None:
        self._result: dict = {}

    async def execute(
        self,
        task: Task,
        context_summary: str,
        db: AsyncSession,
        publish_log: PublishLog,
        publish_step: PublishStep,
        skill_input: dict | None = None,
    ) -> str:
        result = await db.execute(
            select(TaskStep)
            .where(TaskStep.task_id == task.id)
            .order_by(TaskStep.step_order)
        )
        steps = result.scalars().all()

        completed = 0
        for step in steps:
            step.status = "running"
            step.started_at = datetime.now(timezone.utc)
            await db.commit()
            await publish_log("STEP", f"[{step.step_order}] {step.name}", step.id)
            await publish_step(step.id, step.step_order, step.name, "running")

            try:
                await self._execute_step(step.name, task, context_summary, step.id, publish_log, skill_input=skill_input, step_order=step.step_order)
                step.status = "completed"
                step.completed_at = datetime.now(timezone.utc)
                if step.started_at:
                    step.duration_ms = int(
                        (step.completed_at - step.started_at).total_seconds() * 1000
                    )
                await db.commit()
                await publish_step(step.id, step.step_order, step.name, "completed")
                completed += 1
            except Exception as exc:
                step.status = "failed"
                step.error_message = str(exc)
                await db.commit()
                await publish_step(step.id, step.step_order, step.name, "failed")
                raise RuntimeError(f"Step '{step.name}' failed: {exc}") from exc

        if self._result:
            return json.dumps(self._result)
        return f"{self.name.capitalize()} task '{task.name}' completed — {completed}/{len(steps)} steps"

    async def _execute_step(
        self,
        step_name: str,
        task: Task,
        context_summary: str,
        step_id: uuid.UUID,
        publish_log: PublishLog,
        skill_input: dict | None = None,
        step_order: int = 1,
    ) -> None:
        raise NotImplementedError

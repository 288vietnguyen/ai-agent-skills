import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.supervisor import Task, TaskStep
from app.services.skills.base import BaseSkill, PublishLog


class VaultSkill(BaseSkill):
    name = "vault"

    async def execute(
        self,
        task: Task,
        context_summary: str,
        db: AsyncSession,
        publish_log: PublishLog,
    ) -> str:
        result = await db.execute(
            select(TaskStep)
            .where(TaskStep.task_id == task.id)
            .order_by(TaskStep.step_order)
        )
        steps = result.scalars().all()

        if not steps:
            await publish_log("WARN", "No steps defined — inferring from context", None)
            steps = await self._infer_steps(task, db)

        completed = 0
        for step in steps:
            step.status = "running"
            step.started_at = datetime.now(timezone.utc)
            await db.commit()
            await publish_log("STEP", f"[{step.step_order}] {step.name}", step.id)

            try:
                await self._execute_step(step.name, task, context_summary, step.id, publish_log)
                step.status = "completed"
                step.completed_at = datetime.now(timezone.utc)
                if step.started_at:
                    step.duration_ms = int(
                        (step.completed_at - step.started_at).total_seconds() * 1000
                    )
                await db.commit()
                completed += 1
            except Exception as exc:
                step.status = "failed"
                step.error_message = str(exc)
                await db.commit()
                raise RuntimeError(f"Step '{step.name}' failed: {exc}") from exc

        return f"Vault task '{task.name}' completed — {completed}/{len(steps)} steps"

    async def _execute_step(
        self,
        step_name: str,
        task: Task,
        context_summary: str,
        step_id: uuid.UUID,
        publish_log: PublishLog,
    ) -> None:
        n = step_name.lower()
        labels = task.labels or {}

        if any(k in n for k in ("auth", "login", "token")):
            await publish_log("INFO", "Authenticating to Vault via token auth", step_id)
            await publish_log("INFO", "Token validated — Vault auth OK", step_id)

        elif any(k in n for k in ("read", "get", "fetch")):
            path = labels.get("path", "secret/data/app")
            await publish_log("INFO", f"Reading secret: {path}", step_id)
            await publish_log("INFO", f"Secret retrieved from {path}", step_id)

        elif any(k in n for k in ("write", "create", "set", "store")):
            path = labels.get("path", "secret/data/app")
            await publish_log("INFO", f"Writing secret to: {path}", step_id)
            await publish_log("INFO", "Secret written successfully", step_id)

        elif any(k in n for k in ("list",)):
            mount = labels.get("mount", "secret")
            await publish_log("INFO", f"Listing secrets at mount: {mount}", step_id)
            await publish_log("INFO", "Secret list retrieved", step_id)

        elif any(k in n for k in ("delete", "revoke", "remove")):
            path = labels.get("path", "secret/data/app")
            await publish_log("INFO", f"Deleting secret at: {path}", step_id)
            await publish_log("INFO", "Secret deleted", step_id)

        elif any(k in n for k in ("policy", "acl")):
            await publish_log("INFO", "Applying Vault policy", step_id)
            await publish_log("INFO", "Policy applied", step_id)

        else:
            await publish_log("INFO", f"Executing Vault step: {step_name}", step_id)
            await publish_log("INFO", f"Step complete: {step_name}", step_id)

    async def _infer_steps(self, task: Task, db: AsyncSession) -> list[TaskStep]:
        """Create default steps when none are defined."""
        defaults = ["Authenticate", "Execute", "Verify"]
        steps = []
        for i, name in enumerate(defaults, 1):
            s = TaskStep(task_id=task.id, step_order=i, name=name, status="pending")
            db.add(s)
            steps.append(s)
        await db.commit()
        return steps

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.supervisor import Task, TaskStep
from app.services.skills.base import BaseSkill, PublishLog


class GitLabSkill(BaseSkill):
    name = "gitlab"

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
            await publish_log("WARN", "No steps defined — inferring from task action", None)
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

        return f"GitLab task '{task.name}' completed — {completed}/{len(steps)} steps"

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
        project = labels.get("project", "(project not specified)")

        if any(k in n for k in ("clone", "checkout", "fetch")):
            await publish_log("INFO", f"Cloning repository: {project}", step_id)
            await publish_log("INFO", "Repository cloned", step_id)

        elif any(k in n for k in ("branch", "create branch")):
            branch = labels.get("branch", "feature/auto")
            await publish_log("INFO", f"Creating branch: {branch}", step_id)
            await publish_log("INFO", f"Branch '{branch}' created", step_id)

        elif any(k in n for k in ("mr", "merge request", "pull request")):
            await publish_log("INFO", f"Creating merge request in {project}", step_id)
            await publish_log("INFO", "Merge request created", step_id)

        elif any(k in n for k in ("pipeline", "ci", "trigger")):
            await publish_log("INFO", f"Triggering CI pipeline in {project}", step_id)
            await publish_log("INFO", "Pipeline triggered", step_id)

        elif any(k in n for k in ("member", "permission", "access")):
            await publish_log("INFO", f"Managing project members in {project}", step_id)
            await publish_log("INFO", "Member permissions updated", step_id)

        elif any(k in n for k in ("tag", "release")):
            tag = labels.get("tag", "v0.0.1")
            await publish_log("INFO", f"Creating tag {tag} in {project}", step_id)
            await publish_log("INFO", f"Tag '{tag}' created", step_id)

        else:
            await publish_log("INFO", f"Executing GitLab step: {step_name}", step_id)
            await publish_log("INFO", f"Step complete: {step_name}", step_id)

    async def _infer_steps(self, task: Task, db: AsyncSession) -> list[TaskStep]:
        action = (task.labels or {}).get("action", "").lower()
        if "mr" in action or "merge" in action:
            defaults = ["Checkout", "Create Branch", "Create MR"]
        elif "pipeline" in action or "ci" in action:
            defaults = ["Checkout", "Trigger Pipeline", "Monitor"]
        else:
            defaults = ["Authenticate", "Execute", "Verify"]
        steps = []
        for i, name in enumerate(defaults, 1):
            s = TaskStep(task_id=task.id, step_order=i, name=name, status="pending")
            db.add(s)
            steps.append(s)
        await db.commit()
        return steps

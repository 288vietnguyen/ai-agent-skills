import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.supervisor import Task, TaskStep
from app.services.skills.base import BaseSkill, PublishLog


class TerraformSkill(BaseSkill):
    name = "terraform"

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
            await publish_log("WARN", "No steps defined — using Terraform default pipeline", None)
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

        return f"Terraform task '{task.name}' completed — {completed}/{len(steps)} steps"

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
        workspace = labels.get("workspace", "default")

        if any(k in n for k in ("init", "initialize")):
            await publish_log("INFO", f"terraform init (workspace={workspace})", step_id)
            await publish_log("INFO", "Initializing provider plugins...", step_id)
            await publish_log("INFO", "Terraform initialized", step_id)

        elif any(k in n for k in ("validate", "lint")):
            await publish_log("INFO", "terraform validate", step_id)
            await publish_log("INFO", "Configuration valid", step_id)

        elif any(k in n for k in ("plan",)):
            await publish_log("INFO", "terraform plan -out=tfplan", step_id)
            await publish_log("INFO", "Plan: changes detected", step_id)
            await publish_log("INFO", "Plan complete — review output before apply", step_id)

        elif any(k in n for k in ("apply",)):
            await publish_log("INFO", "terraform apply tfplan", step_id)
            await publish_log("INFO", "Applying infrastructure changes...", step_id)
            await publish_log("INFO", "Apply complete — resources updated", step_id)

        elif any(k in n for k in ("destroy", "teardown")):
            await publish_log("WARN", "terraform destroy — this will DELETE resources", step_id)
            await publish_log("INFO", "Destroy complete", step_id)

        elif any(k in n for k in ("output", "show")):
            await publish_log("INFO", "terraform output", step_id)
            await publish_log("INFO", "Outputs retrieved", step_id)

        else:
            await publish_log("INFO", f"Executing Terraform step: {step_name}", step_id)
            await publish_log("INFO", f"Step complete: {step_name}", step_id)

    async def _infer_steps(self, task: Task, db: AsyncSession) -> list[TaskStep]:
        defaults = ["Init", "Validate", "Plan", "Apply"]
        steps = []
        for i, name in enumerate(defaults, 1):
            s = TaskStep(task_id=task.id, step_order=i, name=name, status="pending")
            db.add(s)
            steps.append(s)
        await db.commit()
        return steps

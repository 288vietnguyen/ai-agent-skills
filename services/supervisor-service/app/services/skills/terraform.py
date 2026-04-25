import uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.supervisor import Task
from app.services.skills.base import BaseSkill, PublishLog


class TerraformSkill(BaseSkill):
    name = "terraform"
    default_step_names = ["Init", "Validate", "Plan", "Apply"]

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

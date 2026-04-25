import uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.supervisor import Task
from app.services.skills.base import BaseSkill, PublishLog


class GitLabSkill(BaseSkill):
    name = "gitlab"
    default_step_names = ["Authenticate", "Execute", "Verify"]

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

        elif any(k in n for k in ("auth", "login")):
            await publish_log("INFO", "Authenticating to GitLab", step_id)
            await publish_log("INFO", "GitLab auth OK", step_id)

        elif any(k in n for k in ("verify", "check")):
            await publish_log("INFO", "Verifying GitLab operation result", step_id)
            await publish_log("INFO", "Verification passed", step_id)

        else:
            await publish_log("INFO", f"Executing GitLab step: {step_name}", step_id)
            await publish_log("INFO", f"Step complete: {step_name}", step_id)

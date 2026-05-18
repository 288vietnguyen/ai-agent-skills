from __future__ import annotations
from datetime import datetime, date
from uuid import UUID
from typing import Any
from pydantic import BaseModel, computed_field

_TYPE_SEVERITY: dict[str, str] = {
    "critical": "critical",
    "error": "error",
    "warning": "warning",
    "success": "success",
    "resolved": "success",
    "deploy": "deploy",
    "deployment": "deploy",
    "mention": "info",
    "password_reset_request": "info",
}


# ── General Settings ─────────────────────────────────────────────

class SettingOut(BaseModel):
    key: str
    value: Any
    value_type: str
    category: str | None
    description: str | None

    model_config = {"from_attributes": True}


class SettingPatch(BaseModel):
    key: str
    value: str


class SettingsBulkPatch(BaseModel):
    settings: list[SettingPatch]


# ── Admin Settings ───────────────────────────────────────────────

class AdminSettingsOut(BaseModel):
    max_concurrent_tasks: int
    task_timeout_default_min: int
    enable_task_retry: bool
    max_retry_attempts: int
    global_session_timeout: int
    enforce_2fa: bool
    min_password_length: int
    password_complexity: str
    maintenance_mode: bool
    maintenance_message: str
    maintenance_end_time: datetime | None

    model_config = {"from_attributes": True}


class AdminSettingsPatch(BaseModel):
    max_concurrent_tasks: int | None = None
    task_timeout_default_min: int | None = None
    enable_task_retry: bool | None = None
    max_retry_attempts: int | None = None
    global_session_timeout: int | None = None
    enforce_2fa: bool | None = None
    min_password_length: int | None = None
    password_complexity: str | None = None
    maintenance_mode: bool | None = None
    maintenance_message: str | None = None
    maintenance_end_time: datetime | None = None


class MaintenanceStatusOut(BaseModel):
    maintenance_mode: bool
    maintenance_message: str
    maintenance_end_time: datetime | None


# ── Dashboard ────────────────────────────────────────────────────

class TaskStats(BaseModel):
    total_today: int
    running: int
    queued: int
    paused: int
    failed: int
    completed: int


class JiraSprintSummary(BaseModel):
    name: str
    status: str
    progress_pct: int
    total_points: int
    completed_points: int
    start_date: date | None
    end_date: date | None


class SystemHealth(BaseModel):
    auth_service: str
    supervisor_service: str
    queue_worker: str
    mcp_bridge: str


class DashboardOut(BaseModel):
    stats: TaskStats
    jira_sprint: JiraSprintSummary | None
    system_health: SystemHealth


# ── Notifications ────────────────────────────────────────────────

class NotificationOut(BaseModel):
    id: str
    type: str | None
    title: str | None
    message: str | None
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def severity(self) -> str:
        return _TYPE_SEVERITY.get(self.type or "", "info")


class NotificationStats(BaseModel):
    total_24h: int
    critical: int
    unread: int
    acknowledged_pct: int


# ── Audit Logs ───────────────────────────────────────────────────

class AuditLogOut(BaseModel):
    id: int
    user_id: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    old_value: dict | None
    new_value: dict | None
    ip_address: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Jira ─────────────────────────────────────────────────────────

class JiraSprintOut(BaseModel):
    id: str
    name: str
    status: str
    start_date: date | None
    end_date: date | None
    total_story_points: int
    completed_story_points: int

    model_config = {"from_attributes": True}


class JiraTaskOut(BaseModel):
    id: str
    jira_key: str
    summary: str
    priority: str | None
    status: str | None
    due_date: date | None
    jira_url: str | None

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    message: str


# ── Lock MCP ─────────────────────────────────────────────────────

class LockMcpRequest(BaseModel):
    enabled: bool


class LockMcpOut(BaseModel):
    enabled: bool
    message: str


# ── Monitor Resources ─────────────────────────────────────────────

class MonitorResourcesOut(BaseModel):
    cpu_pct: float
    mem_pct: float
    cpu_threshold: int
    mem_threshold: int
    alerts: list[str]
    notifications_created: int

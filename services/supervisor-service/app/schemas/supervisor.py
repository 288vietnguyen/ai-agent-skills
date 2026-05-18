import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


# ── Task Steps ────────────────────────────────────────────────────────────────

class TaskStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_order: int
    name: str
    status: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    error_message: Optional[str] = None

    @property
    def duration(self) -> Optional[str]:
        if self.duration_ms is None:
            return None
        s = self.duration_ms // 1000
        return f"{s // 60}m {s % 60}s" if s >= 60 else f"{s}s"


class TaskStepUpdate(BaseModel):
    status: str


# ── Tasks ─────────────────────────────────────────────────────────────────────

class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_code: str
    name: str
    status: str
    priority: str
    pipeline: Optional[str] = None
    tags: Optional[list[str]] = None
    timeout_minutes: int
    progress_pct: int
    steps_completed: int = 0
    steps_total: int = 0
    elapsed: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    subagent: Optional[str] = None
    labels: Optional[dict] = None


class TaskDetailOut(TaskOut):
    description: Optional[str] = None
    steps: list[TaskStepOut] = []
    task_metadata: Optional[dict] = None


class TaskCreate(BaseModel):
    name: str
    description: Optional[str] = None
    priority: str = "medium"
    pipeline: Optional[str] = None
    tags: Optional[list[str]] = None
    labels: Optional[dict] = None
    timeout_minutes: int = 30
    steps: Optional[list[str]] = None


class TaskUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    progress_pct: Optional[int] = None
    error_message: Optional[str] = None


# ── Task Logs ─────────────────────────────────────────────────────────────────

class TaskLogCreate(BaseModel):
    level: str  # INFO | WARN | ERROR | STEP | LIVE | DEBUG
    message: str
    step_id: Optional[uuid.UUID] = None


class TaskLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    step_id: Optional[uuid.UUID] = None
    logged_at: datetime
    level: str
    message: str


# ── Process Monitor ───────────────────────────────────────────────────────────

class ProcessMonitorOut(BaseModel):
    stats: dict
    tasks: list[TaskOut]

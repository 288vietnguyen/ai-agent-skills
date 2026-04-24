import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


# ── Agents ───────────────────────────────────────────────────────────────────

class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    status: str
    max_concurrent_tasks: int
    created_at: datetime
    last_heartbeat_at: Optional[datetime] = None
    active_task_count: int = 0


class AgentHeartbeatIn(BaseModel):
    status: str = "online"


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


# ── Task Resources ────────────────────────────────────────────────────────────

class TaskResourcesOut(BaseModel):
    cpu_pct: Optional[float] = None
    mem_pct: Optional[float] = None
    disk_io_mbps: Optional[float] = None
    net_mbps: Optional[float] = None


# ── Tasks ─────────────────────────────────────────────────────────────────────

class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_code: str
    name: str
    status: str
    priority: str
    pipeline: Optional[str] = None
    assigned_agent_id: Optional[uuid.UUID] = None
    agent_name: Optional[str] = None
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


class TaskDetailOut(TaskOut):
    description: Optional[str] = None
    steps: list[TaskStepOut] = []
    resources: Optional[TaskResourcesOut] = None
    labels: Optional[dict] = None


class TaskCreate(BaseModel):
    name: str
    description: Optional[str] = None
    priority: str = "medium"
    pipeline: Optional[str] = None
    assigned_agent_id: Optional[uuid.UUID] = None
    tags: Optional[list[str]] = None
    labels: Optional[dict] = None
    timeout_minutes: int = 30
    steps: Optional[list[str]] = None


class TaskUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_agent_id: Optional[uuid.UUID] = None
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
    agents: list[AgentOut]
    tasks: list[TaskOut]



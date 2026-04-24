import uuid
from datetime import datetime
from sqlalchemy import (
    String, Text, Boolean, Integer, SmallInteger, TIMESTAMP, DATE,
    ForeignKey, ARRAY, UniqueConstraint, BigInteger, Numeric
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = {"schema": "tasks"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="offline")
    max_concurrent_tasks: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)

    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="agent")


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = {"schema": "tasks"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(15), default="queued")
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    pipeline: Mapped[str | None] = mapped_column(String(100), nullable=True)
    assigned_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.agents.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth.users.id"), nullable=True
    )
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    labels: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    timeout_minutes: Mapped[int] = mapped_column(Integer, default=30)
    progress_pct: Mapped[int] = mapped_column(SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow)
    started_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    agent: Mapped["Agent | None"] = relationship("Agent", back_populates="tasks")
    steps: Mapped[list["TaskStep"]] = relationship(
        "TaskStep", back_populates="task", order_by="TaskStep.step_order"
    )
    logs: Mapped[list["TaskLog"]] = relationship(
        "TaskLog", back_populates="task", order_by="TaskLog.logged_at"
    )
    resources: Mapped[list["TaskResource"]] = relationship("TaskResource", back_populates="task")


class TaskStep(Base):
    __tablename__ = "task_steps"
    __table_args__ = (
        UniqueConstraint("task_id", "step_order"),
        {"schema": "tasks"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.tasks.id", ondelete="CASCADE"), nullable=False
    )
    step_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    started_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    task: Mapped["Task"] = relationship("Task", back_populates="steps")


class TaskLog(Base):
    __tablename__ = "task_logs"
    __table_args__ = {"schema": "tasks"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.tasks.id", ondelete="CASCADE"), nullable=False
    )
    step_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.task_steps.id", ondelete="SET NULL"), nullable=True
    )
    logged_at: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow)
    level: Mapped[str] = mapped_column(String(5), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    task: Mapped["Task"] = relationship("Task", back_populates="logs")


class TaskResource(Base):
    __tablename__ = "task_resources"
    __table_args__ = {"schema": "tasks"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.tasks.id", ondelete="CASCADE"), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow)
    cpu_pct: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    memory_pct: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    disk_io_mbps: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    network_mbps: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)

    task: Mapped["Task"] = relationship("Task", back_populates="resources")



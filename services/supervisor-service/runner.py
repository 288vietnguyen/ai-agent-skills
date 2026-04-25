#!/usr/bin/env python3
"""Skill runner — entry point for Docker subagent containers.

Stdout protocol (one JSON object per line):
  {"type": "log",         "level": "INFO", "message": "...", "step_id": null}
  {"type": "step_update", "step_id": "uuid", "step_order": 1, "name": "...", "status": "running|completed|failed"}
  {"type": "result",      "summary": "..."}

Exit 0 = success. Exit 1 = failure.
"""
import asyncio
import json
import os
import sys
import uuid


def _emit(**kwargs):
    print(json.dumps(kwargs), flush=True)


def _log(level: str, message: str, step_id=None):
    _emit(type="log", level=level, message=message,
          step_id=str(step_id) if step_id else None)


def _emit_step(step_id: uuid.UUID, step_order: int, name: str, status: str):
    _emit(type="step_update", step_id=str(step_id),
          step_order=step_order, name=name, status=status)


async def main() -> None:
    skill_name = os.environ.get("SKILL_NAME", "")
    task_id_str = os.environ.get("TASK_ID", "")
    task_json_str = os.environ.get("TASK_JSON", "{}")
    context_summary = os.environ.get("CONTEXT_SUMMARY", "")
    skill_input_str = os.environ.get("SKILL_INPUT_JSON", "")
    skill_input = json.loads(skill_input_str) if skill_input_str else None

    if not skill_name or not task_id_str:
        _log("ERROR", "Missing required env vars: SKILL_NAME, TASK_ID")
        sys.exit(1)

    task_id = uuid.UUID(task_id_str)
    task_meta = json.loads(task_json_str)

    _log("INFO", f"[Runner] skill={skill_name} task={task_meta.get('task_code', task_id_str)}")

    from app.services.skills import resolve_skill
    from app.database import AsyncSessionLocal
    from app.models.supervisor import Task
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    skill = resolve_skill(skill_name)
    if not skill:
        _log("ERROR", f"Unknown skill: '{skill_name}'")
        sys.exit(1)

    async def publish_log(level: str, message: str, step_id=None) -> None:
        _log(level, message, step_id)

    async def publish_step(step_id: uuid.UUID, step_order: int, name: str, status: str) -> None:
        _emit_step(step_id, step_order, name, status)

    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Task).options(selectinload(Task.steps)).where(Task.id == task_id)
            )
            task = result.scalar_one_or_none()
            if not task:
                _log("ERROR", f"Task {task_id} not found in DB")
                sys.exit(1)

            try:
                summary = await skill.execute(task, context_summary, db, publish_log, publish_step, skill_input=skill_input)
                _emit(type="result", summary=summary)
                _log("INFO", f"[Runner] Finished — {summary}")
            except Exception as exc:
                _log("ERROR", f"Skill failed: {exc}")
                _emit(type="result", summary=f"Failed: {exc}")
                sys.exit(1)
    except SystemExit:
        raise
    except Exception as exc:
        _log("ERROR", f"DB connection error: {exc}")
        _emit(type="result", summary=f"DB error: {exc}")
        sys.exit(1)


asyncio.run(main())

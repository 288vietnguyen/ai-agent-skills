"""Spawn skill subagent as an isolated Podman container.

Stdout protocol:
  {"type": "log",         "level": "...", "message": "...", "step_id": null|"uuid"}
  {"type": "step_update", "step_id": "uuid", "step_order": 1, "name": "...", "status": "running|completed|failed"}
  {"type": "result",      "summary": "..."}

Exit 0 = success, non-zero = failure.
"""

import asyncio
import json
import logging
import uuid
from typing import Callable, Awaitable

from app.config import settings

logger = logging.getLogger("supervisor.docker_agent")

_IMAGE = "dso-skill-runner:latest"

PublishLog = Callable[[str, str, uuid.UUID | None], Awaitable[None]]
PublishStep = Callable[[uuid.UUID, int, str, str], Awaitable[None]]


def _build_cmd(
    skill_name: str,
    task_id: uuid.UUID,
    task_json: str,
    context_summary: str,
    container_name: str,
    skill_input_json: str = "",
) -> list[str]:
    if settings.pgbouncer_host in ("localhost", "127.0.0.1"):
        network = ["--network", "host"]
    else:
        network = ["--network", "dso-network"]

    env = [
        "-e", f"SKILL_NAME={skill_name}",
        "-e", f"TASK_ID={task_id}",
        "-e", f"TASK_JSON={task_json}",
        "-e", f"CONTEXT_SUMMARY={context_summary}",
        "-e", f"PGBOUNCER_HOST={settings.pgbouncer_host}",
        "-e", f"PGBOUNCER_PORT={settings.pgbouncer_port}",
        "-e", f"DB_SUPERVISOR_USER={settings.db_supervisor_user}",
        "-e", f"DB_SUPERVISOR_PASSWORD={settings.db_supervisor_password}",
        "-e", f"POSTGRES_DB={settings.postgres_db}",
        "-e", f"VAULT_ADDR={settings.vault_addr}",
        "-e", f"VAULT_TOKEN={settings.effective_vault_token}",
        "-e", f"SKILL_INPUT_JSON={skill_input_json}",
    ]

    return [
        "podman", "run", "--rm",
        "--name", container_name,
    ] + network + env + [_IMAGE]


async def _kill_container(name: str) -> None:
    try:
        proc = await asyncio.create_subprocess_exec(
            "podman", "rm", "-f", name,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()
    except Exception:
        pass


async def spawn_container(
    skill_name: str,
    task,
    context_summary: str,
    task_id: uuid.UUID,
    publish_log: PublishLog,
    publish_step: PublishStep,
    skill_input: dict | None = None,
    container_name: str | None = None,
) -> str:
    task_json = json.dumps({
        "id": str(task.id),
        "task_code": task.task_code,
        "name": task.name,
        "description": task.description or "",
        "labels": task.labels or {},
        "pipeline": task.pipeline or "",
    })

    if container_name is None:
        container_name = f"dso-skill-{uuid.uuid4().hex[:12]}"
    skill_input_json = json.dumps(skill_input) if skill_input else ""
    cmd = _build_cmd(skill_name, task_id, task_json, context_summary, container_name, skill_input_json)

    await publish_log("INFO", f"[Podman] Spawning {container_name} skill={skill_name}", None)
    logger.info("podman run name=%s skill=%s", container_name, skill_name)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    result_summary = f"Skill '{skill_name}' completed"
    stderr_lines: list[str] = []
    last_stdout_logs: list[str] = []

    async def _drain_stderr():
        async for raw in proc.stderr:
            line = raw.decode().strip()
            if line:
                stderr_lines.append(line)
                logger.debug("[%s] stderr: %s", container_name, line)

    stderr_task = asyncio.create_task(_drain_stderr())

    try:
        async for raw in proc.stdout:
            line = raw.decode().strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                kind = data.get("type", "log")

                if kind == "result":
                    result_summary = data.get("summary", result_summary)

                elif kind == "step_update":
                    try:
                        await publish_step(
                            uuid.UUID(data["step_id"]),
                            int(data["step_order"]),
                            data["name"],
                            data["status"],
                        )
                    except (KeyError, ValueError) as e:
                        logger.debug("Bad step_update frame: %s — %s", line, e)

                elif kind == "log":
                    msg = data.get("message", line)
                    last_stdout_logs.append(f"[{data.get('level', 'INFO')}] {msg}")
                    if len(last_stdout_logs) > 10:
                        last_stdout_logs.pop(0)
                    step_id = None
                    if data.get("step_id"):
                        try:
                            step_id = uuid.UUID(data["step_id"])
                        except ValueError:
                            pass
                    await publish_log(data.get("level", "INFO"), msg, step_id)

            except json.JSONDecodeError:
                await publish_log("DEBUG", line, None)
    finally:
        await stderr_task

    returncode = await proc.wait()

    if returncode != 0:
        if stderr_lines:
            err_output = "\n".join(stderr_lines[-30:])
        elif last_stdout_logs:
            err_output = "(no stderr) last logs:\n" + "\n".join(last_stdout_logs)
        else:
            err_output = "(no output)"
        logger.error("[%s] exited %d:\n%s", container_name, returncode, err_output)
        await _kill_container(container_name)
        raise RuntimeError(f"Container {container_name} exited {returncode}:\n{err_output}")

    await publish_log("INFO", f"[Podman] {container_name} done — {result_summary}", None)
    return result_summary

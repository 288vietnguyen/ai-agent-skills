import json
import os
import uuid

import httpx

from app.models.supervisor import Task
from app.services.skills.base import BaseSkill, PublishLog
from app.services.skills.registry import find_action_by_name


class VaultSkill(BaseSkill):
    name = "vault"
    default_step_names = ["Authenticate", "Write Secret", "Verify"]

    # ── Vault client helpers ──────────────────────────────────────────

    @staticmethod
    def _client() -> httpx.AsyncClient:
        addr = os.environ.get("VAULT_ADDR", "http://localhost:8200")
        token = os.environ.get("VAULT_TOKEN", "")
        return httpx.AsyncClient(
            base_url=addr,
            headers={"X-Vault-Token": token},
            timeout=10.0,
        )

    @staticmethod
    def _parse_path(input_data: dict) -> tuple[str, str]:
        """Return (mount, subpath) from skill_input dict."""
        mount = input_data.get("mount", "secret")
        path = (input_data.get("path") or "").lstrip("/")
        if path.startswith(f"{mount}/"):
            path = path[len(mount) + 1:]
        return mount, path

    @staticmethod
    def _kv2_data_path(mount: str, subpath: str) -> str:
        return f"/v1/{mount}/data/{subpath.lstrip('/')}"

    @staticmethod
    def _kv2_metadata_path(mount: str, subpath: str = "") -> str:
        return f"/v1/{mount}/metadata/{subpath.lstrip('/')}"

    # ── Step dispatcher: strict (action, step_name) → handler ─────────

    async def _execute_step(
        self,
        step_name: str,
        task: Task,
        context_summary: str,
        step_id: uuid.UUID,
        publish_log: PublishLog,
        skill_input: dict | None = None,
        step_order: int = 1,
    ) -> None:
        if not skill_input:
            raise RuntimeError(
                "No skill_input received from supervisor. "
                "Task must have labels.tags set to a recognized action (e.g. ['vault','create'])."
            )

        action = skill_input.get("action")
        if not action:
            raise RuntimeError("skill_input missing 'action' field")

        action_def = find_action_by_name(action)
        if not action_def:
            raise RuntimeError(f"Unknown vault action: '{action}'")

        handlers = action_def["handlers"]
        idx = step_order - 1
        if idx < 0 or idx >= len(handlers):
            raise RuntimeError(
                f"step_order {step_order} out of range for action '{action}' "
                f"(has {len(handlers)} handlers)"
            )

        handler_name = handlers[idx]
        handler = getattr(self, handler_name, None)
        if not handler:
            raise RuntimeError(f"Skill has no handler method '{handler_name}'")

        await publish_log("INFO", f"[Step {step_order}] {step_name}", step_id)
        await handler(skill_input, task, step_id, publish_log)

    # ── Step handlers (uniform signature) ─────────────────────────────

    async def _step_authenticate(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        await publish_log("INFO", "Authenticating to Vault via token", step_id)
        async with self._client() as c:
            resp = await c.get("/v1/auth/token/lookup-self")
            resp.raise_for_status()
            policies = resp.json().get("data", {}).get("policies", [])
            await publish_log("INFO", f"Token valid — policies: {policies}", step_id)

    async def _step_write(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)

        raw_data = input_data.get("data")
        if isinstance(raw_data, str):
            try:
                secret_data = json.loads(raw_data)
            except json.JSONDecodeError as exc:
                raise ValueError(f"data field is not valid JSON: {exc}") from exc
        else:
            secret_data = raw_data

        if not secret_data:
            raise ValueError(
                f"No secret data resolved by LLM. skill_input.data={raw_data!r}. "
                "Check task description contains key/value pairs and LLM is reachable."
            )

        path = self._kv2_data_path(mount, subpath)
        await publish_log("INFO", f"Writing {mount}/{subpath} — keys: {list(secret_data.keys())}", step_id)

        async with self._client() as c:
            resp = await c.put(path, json={"data": secret_data})
            resp.raise_for_status()
            ver = resp.json().get("data", {}).get("version", "?")
            await publish_log("INFO", f"Secret written — version {ver} at {mount}/{subpath}", step_id)

    async def _step_read(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_data_path(mount, subpath)
        await publish_log("INFO", f"Reading secret from {mount}/{subpath}", step_id)

        async with self._client() as c:
            resp = await c.get(path)
            resp.raise_for_status()
            data = resp.json().get("data", {}).get("data", {})
            await publish_log("INFO", f"Secret retrieved — keys: {list(data.keys())}", step_id)

        self._result = {
            "status": "success",
            "result": {
                "message": f"Secret retrieved from {mount}/{subpath}",
                "secret_path": f"{mount}/{subpath}",
                "keys": list(data.keys()),
                "data": data,
            },
        }

    async def _step_list(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_metadata_path(mount, subpath)
        await publish_log("INFO", f"Listing secrets at {mount}/{subpath or '/'}", step_id)

        async with self._client() as c:
            resp = await c.request("LIST", path)
            resp.raise_for_status()
            keys = resp.json().get("data", {}).get("keys", [])
            await publish_log("INFO", f"Found {len(keys)} secret(s): {keys}", step_id)

        self._result = {
            "status": "success",
            "result": {
                "message": f"Found {len(keys)} secret(s) at {mount}/{subpath or '/'}",
                "path": f"{mount}/{subpath or '/'}",
                "keys": keys,
            },
        }

    async def _step_delete(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_data_path(mount, subpath)
        await publish_log("INFO", f"Deleting secret at {mount}/{subpath}", step_id)

        async with self._client() as c:
            resp = await c.delete(path)
            resp.raise_for_status()
            await publish_log("INFO", f"Secret deleted at {mount}/{subpath}", step_id)

        self._result = {
            "status": "success",
            "result": {
                "message": f"Secret deleted from {mount}/{subpath}",
                "secret_path": f"{mount}/{subpath}",
            },
        }

    async def _step_verify(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_data_path(mount, subpath)
        action = input_data.get("action", "")
        secret_path = f"{mount}/{subpath}"

        if "delete" in action:
            await publish_log("INFO", f"Verifying secret removed from {secret_path}", step_id)
            async with self._client() as c:
                resp = await c.get(path)
                if resp.status_code not in (404, 403):
                    raise RuntimeError(f"Verification failed — secret still exists at {secret_path}")
            await publish_log("INFO", f"Verified — secret removed from {secret_path}", step_id)
        else:
            await publish_log("INFO", f"Verifying secret at {secret_path}", step_id)
            async with self._client() as c:
                resp = await c.get(path)
                if resp.status_code == 404:
                    raise RuntimeError(f"Verification failed — secret not found at {secret_path}")
                resp.raise_for_status()
                data = resp.json().get("data", {}).get("data", {})
            await publish_log("INFO", f"Verified — secret has {len(data)} key(s)", step_id)
            is_read = "read" in action
            self._result = {
                "status": "success",
                "result": {
                    "message": f"Secret {'retrieved from' if is_read else 'written to'} {secret_path}",
                    "secret_path": secret_path,
                    "keys": list(data.keys()),
                    **({"data": data} if is_read else {}),
                },
            }

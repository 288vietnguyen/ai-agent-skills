import json
import os
import uuid

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.supervisor import Task
from app.services.skills.base import BaseSkill, PublishLog


class VaultSkill(BaseSkill):
    name = "vault"
    default_step_names = ["Authenticate", "Execute", "Verify"]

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
        """Return (mount, subpath) from structured input_data dict.

        Supports:
          {mount: "kv2", path: "dso/team/app"}   ← LLM-formatted action input
          {path: "secret/myapp"}                  ← combined path (old format)
          {mount: "secret", subpath: "app"}       ← separate fields (old format)
        """
        if "mount" in input_data and "path" in input_data:
            mount = input_data["mount"]
            path = input_data["path"].lstrip("/")
            # Strip mount prefix if user included it (e.g. "kv2/dso/..." → "dso/...")
            if path.startswith(f"{mount}/"):
                path = path[len(mount) + 1:]
            return mount, path
        if "path" in input_data:
            raw = input_data["path"].lstrip("/")
            parts = raw.split("/", 1)
            return parts[0], parts[1] if len(parts) > 1 else ""
        return input_data.get("mount", "secret"), input_data.get("subpath", "app")

    @staticmethod
    def _kv2_write_path(mount: str, subpath: str) -> str:
        return f"/v1/{mount}/data/{subpath.lstrip('/')}"

    @staticmethod
    def _kv2_read_path(mount: str, subpath: str) -> str:
        return f"/v1/{mount}/data/{subpath.lstrip('/')}"

    @staticmethod
    def _kv2_list_path(mount: str, subpath: str = "") -> str:
        return f"/v1/{mount}/metadata/{subpath.lstrip('/')}"

    @staticmethod
    def _kv2_delete_path(mount: str, subpath: str) -> str:
        return f"/v1/{mount}/data/{subpath.lstrip('/')}"

    # ── Step dispatcher ───────────────────────────────────────────────

    async def _execute_step(
        self,
        step_name: str,
        task: Task,
        context_summary: str,
        step_id: uuid.UUID,
        publish_log: PublishLog,
        skill_input: dict | None = None,
    ) -> None:
        # skill_input (LLM-formatted) takes precedence over raw task.labels
        input_data = skill_input or task.labels or {}
        n = step_name.lower()

        if any(k in n for k in ("auth", "login", "token")):
            await self._step_authenticate(input_data, step_id, publish_log)

        elif any(k in n for k in ("write", "create", "set", "store", "execute")):
            await self._step_write(input_data, task, step_id, publish_log)

        elif any(k in n for k in ("read", "get", "fetch")):
            await self._step_read(input_data, step_id, publish_log)

        elif any(k in n for k in ("list",)):
            await self._step_list(input_data, step_id, publish_log)

        elif any(k in n for k in ("delete", "revoke", "remove")):
            await self._step_delete(input_data, step_id, publish_log)

        elif any(k in n for k in ("policy", "acl")):
            await self._step_policy(input_data, step_id, publish_log)

        elif any(k in n for k in ("verify", "check")):
            await self._step_verify(input_data, step_id, publish_log)

        else:
            await publish_log("WARN", f"Unknown Vault step: '{step_name}' — skipping", step_id)

    # ── Individual step logic ─────────────────────────────────────────

    async def _step_authenticate(self, input_data: dict, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        await publish_log("INFO", "Authenticating to Vault via token", step_id)
        async with self._client() as c:
            resp = await c.get("/v1/auth/token/lookup-self")
            resp.raise_for_status()
            policies = resp.json().get("data", {}).get("policies", [])
            await publish_log("INFO", f"Token valid — policies: {policies}", step_id)

    async def _step_write(self, input_data: dict, task: Task, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)

        raw_data = input_data.get("data", {})
        if isinstance(raw_data, str):
            try:
                secret_data = json.loads(raw_data)
            except json.JSONDecodeError as exc:
                raise ValueError(f"data field is not valid JSON: {exc}") from exc
        else:
            secret_data = raw_data  # already dict from LLM output

        if not secret_data:
            raise ValueError("No secret data provided. Set data = {key: value}")

        path = self._kv2_write_path(mount, subpath)
        await publish_log("INFO", f"Writing secret to {mount}/{subpath} — keys: {list(secret_data.keys())}", step_id)

        async with self._client() as c:
            resp = await c.put(path, json={"data": secret_data})
            resp.raise_for_status()
            ver = resp.json().get("data", {}).get("version", "?")
            await publish_log("INFO", f"Secret written — version {ver} at {mount}/{subpath}", step_id)

    async def _step_read(self, input_data: dict, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_read_path(mount, subpath)
        await publish_log("INFO", f"Reading secret from {mount}/{subpath}", step_id)

        async with self._client() as c:
            resp = await c.get(path)
            resp.raise_for_status()
            data = resp.json().get("data", {}).get("data", {})
            await publish_log("INFO", f"Secret retrieved — keys: {list(data.keys())}", step_id)

    async def _step_list(self, input_data: dict, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_list_path(mount, subpath)
        await publish_log("INFO", f"Listing secrets at {mount}/{subpath or '/'}", step_id)

        async with self._client() as c:
            resp = await c.request("LIST", path)
            resp.raise_for_status()
            keys = resp.json().get("data", {}).get("keys", [])
            await publish_log("INFO", f"Found {len(keys)} secret(s): {keys}", step_id)

    async def _step_delete(self, input_data: dict, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_delete_path(mount, subpath)
        await publish_log("INFO", f"Deleting secret at {mount}/{subpath}", step_id)

        async with self._client() as c:
            resp = await c.delete(path)
            resp.raise_for_status()
            await publish_log("INFO", f"Secret deleted at {mount}/{subpath}", step_id)

    async def _step_policy(self, input_data: dict, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        policy_name = input_data.get("policy_name", "default")
        await publish_log("INFO", f"Fetching policy: {policy_name}", step_id)

        async with self._client() as c:
            resp = await c.get(f"/v1/sys/policies/acl/{policy_name}")
            resp.raise_for_status()
            await publish_log("INFO", f"Policy '{policy_name}' exists", step_id)

    async def _step_verify(self, input_data: dict, step_id: uuid.UUID, publish_log: PublishLog) -> None:
        mount, subpath = self._parse_path(input_data)
        path = self._kv2_read_path(mount, subpath)
        await publish_log("INFO", f"Verifying secret exists at {mount}/{subpath}", step_id)

        async with self._client() as c:
            resp = await c.get(path)
            if resp.status_code == 404:
                raise RuntimeError(f"Verification failed — secret not found at {mount}/{subpath}")
            resp.raise_for_status()
            data = resp.json().get("data", {}).get("data", {})
            await publish_log("INFO", f"Verified — secret has {len(data)} key(s)", step_id)

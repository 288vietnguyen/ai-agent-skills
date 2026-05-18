import logging
import uuid
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import require_auth
from app.models.mcp import MCPServer, MCPServerTool, GeneralSettingReadOnly
from app.schemas.mcp import (
    MCPServerOut, MCPServerDetailOut, MCPServerCreate, MCPServerUpdate,
    MCPToolOut, MCPToolCreate, PingResult,
)

logger = logging.getLogger("mcp-service.routers.mcp_servers")
router = APIRouter(prefix="/mcp-servers", tags=["mcp-servers"])

_LOCKED_ERROR = HTTPException(status.HTTP_423_LOCKED, "MCP is locked — all actions disabled by administrator")


async def _is_mcp_locked(db: AsyncSession) -> bool:
    result = await db.execute(
        select(GeneralSettingReadOnly).where(GeneralSettingReadOnly.key == "lock_mcp")
    )
    setting = result.scalar_one_or_none()
    return bool(setting and setting.value and setting.value.lower() in ("true", "1", "yes"))


async def _with_tool_count(db: AsyncSession, server: MCPServer) -> MCPServerOut:
    result = await db.execute(
        select(func.count()).select_from(MCPServerTool).where(MCPServerTool.server_id == server.id)
    )
    out = MCPServerOut.model_validate(server)
    out.tool_count = result.scalar_one()
    return out


# ── List ─────────────────────────────────────────────────────────────────────

@router.get("", response_model=list[MCPServerOut])
async def list_mcp_servers(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    result = await db.execute(select(MCPServer).order_by(MCPServer.name))
    return [await _with_tool_count(db, s) for s in result.scalars().all()]


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _call_vault_mcp(path: str, body: dict) -> dict | None:
    """POST to dso-vault-mcp inspector. Returns JSON or None on failure."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{settings.vault_mcp_url}{path}", json=body)
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        logger.warning("dso-vault-mcp call to %s failed: %s", path, exc)
        return None


async def _health_vault_mcp() -> PingResult:
    """Check vault-mcp health via GET /health — fast, no JSON-RPC overhead."""
    import time
    health_url = f"{settings.vault_mcp_url}/health"
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(health_url)
            latency_ms = int((time.monotonic() - start) * 1000)
            resp.raise_for_status()
            data = resp.json()
        process_up      = data.get("vault_mcp") == "running"
        vault_server = data.get("vault_server") == "connected"
        if process_up and vault_server:
            return PingResult(status="online",   latency_ms=latency_ms, message="Vault MCP connected")
        if process_up:
            return PingResult(status="degraded", latency_ms=latency_ms, message="Vault MCP running — Vault not connected (check VAULT_TOKEN)")
        return PingResult(status="offline", latency_ms=latency_ms, message="Vault MCP process stopped")
    except httpx.ConnectError as exc:
        logger.warning("Cannot reach vault-mcp at %s: %s", health_url, exc)
        return PingResult(status="offline", latency_ms=None, message=f"Cannot reach {settings.vault_mcp_url} — check VAULT_MCP_URL env var or container network")
    except Exception as exc:
        logger.warning("vault-mcp health check failed: %s", exc)
        return PingResult(status="offline", latency_ms=None, message=str(exc)[:120])


async def _upsert_tools(db: AsyncSession, server_id: uuid.UUID, tools: list[dict]) -> None:
    """Upsert tool rows returned from MCP server into the DB."""
    existing_result = await db.execute(
        select(MCPServerTool).where(MCPServerTool.server_id == server_id)
    )
    existing: dict[str, MCPServerTool] = {t.name: t for t in existing_result.scalars().all()}
    incoming_names = {t["name"] for t in tools}

    # Hard delete tools that are no longer in MCP server
    names_to_delete = set(existing.keys()) - incoming_names
    if names_to_delete:
        await db.execute(
            delete(MCPServerTool).where(
                (MCPServerTool.server_id == server_id) &
                (MCPServerTool.name.in_(names_to_delete))
            )
        )
        logger.info("Deleted %d tool(s) for server id=%s", len(names_to_delete), server_id)

    # Update or create tools
    for t in tools:
        name = t["name"]
        if name in existing:
            existing[name].description = t.get("description")
            existing[name].inputSchema = t.get("inputSchema")
        else:
            db.add(MCPServerTool(
                server_id=server_id,
                name=name,
                description=t.get("description"),
                inputSchema=t.get("inputSchema"),
            ))

    await db.commit()
    logger.info("Upserted %d tool(s) for server id=%s", len(tools), server_id)


# ── Register ─────────────────────────────────────────────────────────────────

@router.post("", response_model=MCPServerOut, status_code=status.HTTP_201_CREATED)
async def register_mcp_server(
    body: MCPServerCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    # 1. Inspect via dso-vault-mcp to verify connection and get tools
    inspect_result = await _call_vault_mcp("/inspect", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})

    initial_status = "offline"
    tools_to_sync: list[dict] = []
    if inspect_result and inspect_result.get("jsonrpc") == "2.0":
        result = inspect_result.get("result", {})
        initial_status = result.get("status", "offline")
        tools_to_sync = result.get("tools", [])

    # 2. Save server record
    server = MCPServer(
        name=body.name,
        url=body.url,
        host=body.host,
        port=body.port,
        status=initial_status,
        created_by=uuid.UUID(payload["sub"]),
    )
    db.add(server)
    try:
        await db.commit()
        await db.refresh(server)
    except Exception:
        logger.exception("Failed to register MCP server name=%s url=%s", body.name, body.url)
        raise

    # 3. Persist tools returned by dso-vault-mcp
    if tools_to_sync:
        await _upsert_tools(db, server.id, tools_to_sync)

    logger.info(
        "Registered MCP server id=%s name=%s status=%s tools=%d",
        server.id, server.name, initial_status, len(tools_to_sync),
    )
    return await _with_tool_count(db, server)


# ── Get detail ────────────────────────────────────────────────────────────────

@router.get("/{server_id}", response_model=MCPServerDetailOut)
async def get_mcp_server(
    server_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    result = await db.execute(
        select(MCPServer).options(selectinload(MCPServer.tools)).where(MCPServer.id == server_id)
    )
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "MCP server not found")
    out = MCPServerDetailOut.model_validate(server)
    out.tool_count = len(server.tools)
    out.tools = [MCPToolOut.model_validate(t) for t in server.tools]
    return out


# ── Update ────────────────────────────────────────────────────────────────────

@router.patch("/{server_id}", response_model=MCPServerOut)
async def update_mcp_server(
    server_id: uuid.UUID,
    body: MCPServerUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    result = await db.execute(select(MCPServer).where(MCPServer.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "MCP server not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(server, field, value)
    server.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(server)
    return await _with_tool_count(db, server)


# ── Delete ────────────────────────────────────────────────────────────────────

@router.delete("/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mcp_server(
    server_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    result = await db.execute(select(MCPServer).where(MCPServer.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "MCP server not found")
    if server.is_locked:
        raise HTTPException(status.HTTP_409_CONFLICT, "Server is locked and cannot be deleted")
    await db.delete(server)
    await db.commit()
    logger.info("Deleted MCP server id=%s name=%s", server_id, server.name)


# ── Ping (delegates to dso-vault-mcp) ────────────────────────────────────────

@router.post("/{server_id}/ping", response_model=PingResult)
async def ping_mcp_server(
    server_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    result = await db.execute(select(MCPServer).where(MCPServer.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "MCP server not found")

    ping_result = await _health_vault_mcp()

    server.status = ping_result.status
    server.updated_at = datetime.utcnow()
    await db.commit()

    logger.info("Ping server id=%s → status=%s latency=%sms", server_id, ping_result.status, ping_result.latency_ms)
    return ping_result


# ── Sync tools (re-inspect live server and update DB) ────────────────────────

@router.post("/{server_id}/sync-tools", response_model=list[MCPToolOut])
async def sync_tools(
    server_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    """
    Fetch current tool list from MCP server and upsert into the DB.
    """
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    result = await db.execute(select(MCPServer).where(MCPServer.id == server_id))
    server = result.scalar_one_or_none()
    if not server:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "MCP server not found")

    tools_response = await _call_vault_mcp("/mcp/tools", {})
    if not tools_response:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "MCP server unavailable")

    tools = tools_response.get("tools", [])
    server.status = "online" if tools else "offline"
    server.updated_at = datetime.utcnow()

    await _upsert_tools(db, server_id, tools)

    refreshed = await db.execute(
        select(MCPServerTool).where(MCPServerTool.server_id == server_id).order_by(MCPServerTool.name)
    )
    logger.info("Synced tools for server id=%s count=%d", server_id, len(tools))
    return [MCPToolOut.model_validate(t) for t in refreshed.scalars().all()]


# ── Tools ─────────────────────────────────────────────────────────────────────

@router.get("/{server_id}/tools", response_model=list[MCPToolOut])
async def list_tools(
    server_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    result = await db.execute(
        select(MCPServerTool)
        .where(MCPServerTool.server_id == server_id)
        .order_by(MCPServerTool.name)
    )
    return [MCPToolOut.model_validate(t) for t in result.scalars().all()]


@router.post("/{server_id}/tools", response_model=MCPToolOut, status_code=status.HTTP_201_CREATED)
async def add_tool(
    server_id: uuid.UUID,
    body: MCPToolCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    result = await db.execute(select(MCPServer).where(MCPServer.id == server_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "MCP server not found")
    tool = MCPServerTool(
        server_id=server_id,
        name=body.name,
        description=body.description,
        inputSchema=body.inputSchema,
    )
    db.add(tool)
    await db.commit()
    await db.refresh(tool)
    return MCPToolOut.model_validate(tool)


@router.delete("/{server_id}/tools/{tool_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tool(
    server_id: uuid.UUID,
    tool_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    if await _is_mcp_locked(db):
        raise _LOCKED_ERROR
    result = await db.execute(
        select(MCPServerTool).where(
            MCPServerTool.id == tool_id, MCPServerTool.server_id == server_id
        )
    )
    tool = result.scalar_one_or_none()
    if not tool:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tool not found")
    await db.delete(tool)
    await db.commit()



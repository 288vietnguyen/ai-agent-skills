import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.mcp import MCPServer, MCPServerTool
from app.redis_client import init_redis, close_redis
from app.routers import mcp_servers, health
from app.routers.mcp_servers import _call_vault_mcp, _upsert_tools

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mcp-service")

# ── Default servers seeded automatically on first start ───────────────────────
#
# Each entry describes a system MCP server that should always exist.
# `url` is derived at runtime from env vars so it works in every environment.
# Servers are marked is_locked=True so they cannot be deleted from the UI.

def _default_server_defs() -> list[dict]:
    vault_mcp_base = settings.vault_mcp_url.rstrip("/")
    return [
        {
            "name": "Vault MCP",
            "url":  f"{vault_mcp_base}/mcp",
            "host": vault_mcp_base.split("://")[-1].split(":")[0],
            "port": int(vault_mcp_base.split(":")[-1]) if ":" in vault_mcp_base.split("://")[-1] else None,
        },
    ]


async def _seed_default_servers() -> None:
    """Create locked default MCP server entries if they don't exist yet."""
    async with AsyncSessionLocal() as db:
        for defn in _default_server_defs():
            result = await db.execute(
                select(MCPServer).where(MCPServer.name == defn["name"])
            )
            existing = result.scalar_one_or_none()
            if existing:
                # Keep URL in sync with current env (service may have been renamed)
                if existing.url != defn["url"]:
                    existing.url  = defn["url"]
                    existing.host = defn["host"]
                    existing.port = defn["port"]
                    await db.commit()
                    logger.info("Updated default MCP server '%s' url → %s", defn["name"], defn["url"])
                continue

            # Call vault-mcp inspector (no url = inspect self) to get tools + status
            inspect_result = await _call_vault_mcp("/inspect", {})
            initial_status  = "offline"
            tools_to_sync: list[dict] = []
            if inspect_result:
                initial_status = inspect_result.get("status", "offline")
                tools_to_sync  = inspect_result.get("tools", [])

            server = MCPServer(
                name      = defn["name"],
                url       = defn["url"],
                host      = defn["host"],
                port      = defn["port"],
                status    = initial_status,
                is_locked = True,
            )
            db.add(server)
            await db.commit()
            await db.refresh(server)

            if tools_to_sync:
                await _upsert_tools(db, server.id, tools_to_sync)

            logger.info(
                "Seeded default MCP server '%s' status=%s tools=%d",
                defn["name"], initial_status, len(tools_to_sync),
            )


# ── App lifespan ──────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_redis()
    try:
        await _seed_default_servers()
    except Exception:
        logger.exception("Failed to seed default MCP servers — continuing startup")
    yield
    await close_redis()


app = FastAPI(
    title="DSO MCP Service",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(mcp_servers.router)
app.include_router(health.router)

"""Resource monitor sampler.

Periodically samples CPU/RAM (and net I/O when available) for:
  - Microservices (psutil per listening port → pid)
  - Infra containers (podman stats)
  - Active subagents (podman ps + stats for dso-skill-* containers)

Persists to config.resource_metrics. Pruned at 24h retention.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import psutil
from sqlalchemy import text

from app.database import AsyncSessionLocal

logger = logging.getLogger("general.resource_monitor")

SERVICE_PORTS: dict[str, int] = {
    "auth-service":        8001,
    "supervisor-service":  8002,
    "general-services":    8003,
    "user-control-service": 8004,
    "mcp-service":         8005,
    "vault-mcp-server":    8090,
}
INFRA_CONTAINERS: list[str] = ["dso-postgres", "dso-redis", "dso-pgbouncer", "dso-rabbitmq"]
SUBAGENT_PREFIX = "dso-skill-"

_POLL_INTERVAL = 10
_RETENTION_HOURS = 24
_PRUNE_EVERY_TICKS = 60  # every ~10 min

_pid_cache: dict[int, psutil.Process] = {}
_cpu_count: int = max(psutil.cpu_count() or 1, 1)


# ── psutil helpers ───────────────────────────────────────────────

def _proc_for_port(port: int) -> psutil.Process | None:
    try:
        for c in psutil.net_connections(kind="inet"):
            if c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN:
                if c.pid is None:
                    continue
                cached = _pid_cache.get(c.pid)
                if cached is not None and cached.is_running():
                    return cached
                p = psutil.Process(c.pid)
                _pid_cache[c.pid] = p
                return p
    except (psutil.AccessDenied, psutil.NoSuchProcess):
        return None
    return None


def sample_services() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, port in SERVICE_PORTS.items():
        p = _proc_for_port(port)
        if p is None:
            rows.append({
                "target_kind": "service", "target_name": name,
                "cpu_pct": 0.0, "mem_pct": 0.0, "mem_bytes": 0, "down": True,
            })
            continue
        try:
            cpu = p.cpu_percent(interval=None) / _cpu_count
            mem_pct = p.memory_percent()
            mem_bytes = p.memory_info().rss
            rows.append({
                "target_kind": "service", "target_name": name,
                "cpu_pct": float(cpu), "mem_pct": float(mem_pct),
                "mem_bytes": int(mem_bytes), "down": False,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            _pid_cache.pop(p.pid, None)
            rows.append({
                "target_kind": "service", "target_name": name,
                "cpu_pct": 0.0, "mem_pct": 0.0, "mem_bytes": 0, "down": True,
            })
    return rows


# ── podman helpers ───────────────────────────────────────────────

async def _podman(*args: str) -> bytes | None:
    try:
        proc = await asyncio.create_subprocess_exec(
            "podman", *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _err = await proc.communicate()
        if proc.returncode != 0:
            return None
        return out
    except (FileNotFoundError, OSError):
        return None


def _pct(raw: Any) -> float:
    try:
        return float(str(raw).rstrip("%").strip() or 0)
    except (TypeError, ValueError):
        return 0.0


async def _stats_for(names: list[str]) -> dict[str, dict]:
    if not names:
        return {}
    out = await _podman("stats", "--no-stream", "--format", "json", *names)
    if not out:
        return {}
    try:
        parsed = json.loads(out or b"[]")
    except json.JSONDecodeError:
        return {}
    return {row.get("Name") or row.get("name"): row for row in parsed if isinstance(row, dict)}


def _row_from_stats(kind: str, name: str, stats: dict | None) -> dict[str, Any]:
    if not stats:
        return {
            "target_kind": kind, "target_name": name,
            "cpu_pct": 0.0, "mem_pct": 0.0, "mem_bytes": 0, "down": True,
        }
    cpu_pct = _pct(stats.get("CPU") or stats.get("cpu_percent"))
    mem_pct = _pct(stats.get("MemPerc") or stats.get("mem_percent"))
    mem_bytes = stats.get("MemUsageBytes") or stats.get("mem_usage_bytes") or 0
    return {
        "target_kind": kind, "target_name": name,
        "cpu_pct": cpu_pct, "mem_pct": mem_pct,
        "mem_bytes": int(mem_bytes or 0), "down": False,
    }


async def sample_infra() -> list[dict[str, Any]]:
    stats = await _stats_for(INFRA_CONTAINERS)
    return [_row_from_stats("infra", n, stats.get(n)) for n in INFRA_CONTAINERS]


async def sample_subagents() -> list[dict[str, Any]]:
    out = await _podman("ps", "--filter", f"name={SUBAGENT_PREFIX}", "--format", "{{.Names}}")
    if not out:
        return []
    names = [n.strip() for n in out.decode().splitlines() if n.strip().startswith(SUBAGENT_PREFIX)]
    if not names:
        return []
    stats = await _stats_for(names)
    return [_row_from_stats("subagent", n, stats.get(n)) for n in names]


# ── persistence ──────────────────────────────────────────────────

async def persist(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    async with AsyncSessionLocal() as db:
        await db.execute(
            text("""
                INSERT INTO config.resource_metrics
                  (target_kind, target_name, cpu_pct, mem_pct, mem_bytes)
                VALUES (:target_kind, :target_name, :cpu_pct, :mem_pct, :mem_bytes)
            """),
            [{
                "target_kind": r["target_kind"],
                "target_name": r["target_name"],
                "cpu_pct": r["cpu_pct"],
                "mem_pct": r["mem_pct"],
                "mem_bytes": r["mem_bytes"],
            } for r in rows],
        )
        await db.commit()


async def prune_old(retention_hours: int = _RETENTION_HOURS) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(
            text("DELETE FROM config.resource_metrics WHERE ts < NOW() - make_interval(hours => :h)"),
            {"h": retention_hours},
        )
        await db.commit()


# ── live snapshot ────────────────────────────────────────────────

async def snapshot() -> dict[str, list[dict[str, Any]]]:
    services = sample_services()
    infra = await sample_infra()
    sub = await sample_subagents()
    return {"services": services, "infra": infra, "subagents": sub}


# ── background loop ──────────────────────────────────────────────

def _warm_up() -> None:
    psutil.cpu_percent(interval=None)
    for port in SERVICE_PORTS.values():
        p = _proc_for_port(port)
        if p is not None:
            try:
                p.cpu_percent(interval=None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass


async def run_resource_sampler() -> None:
    logger.info("Resource sampler started (poll_interval=%ds)", _POLL_INTERVAL)
    _warm_up()
    tick = 0
    while True:
        try:
            services = sample_services()
            infra = await sample_infra()
            sub = await sample_subagents()
            persisted = [r for r in services + infra + sub if not r.get("down")]
            await persist(persisted)
            tick += 1
            if tick % _PRUNE_EVERY_TICKS == 0:
                await prune_old()
        except Exception:
            logger.exception("Resource sampler tick failed")
        await asyncio.sleep(_POLL_INTERVAL)

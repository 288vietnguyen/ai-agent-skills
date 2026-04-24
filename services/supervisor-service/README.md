# Supervisor Service

> **Port:** 8002  
> **Stack:** FastAPI · PostgreSQL 15 (via PgBouncer) · Redis pub/sub · WebSocket · SSE  
> **DB user:** `svc_supervisor` — owns `tasks.*`, `mcp.*`, reads `auth.*`

Core domain service for the DSO MCP Controller platform. Manages task lifecycle, agent registry, MCP server catalogue, and real-time event streaming.

---

## Quick Start

### 1. Prerequisites

- Python 3.12+
- PostgreSQL + Redis running (`docker-compose up postgres redis pgbouncer`)
- **AuthService running** at port 8001 (JWKS endpoint for JWT validation)
- Root `.env` populated

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run

```bash
# Development (auto-reload)
uvicorn app.main:app --port 8002 --reload

# Production
uvicorn app.main:app --host 0.0.0.0 --port 8002 --workers 2
```

### 4. Verify

```bash
curl http://localhost:8002/health
# {"status":"ok","checks":{"database":"ok","redis":"ok"}}
```

---

## Docker

```bash
docker-compose up postgres redis pgbouncer auth-service supervisor-service
```

---

## API Reference

All endpoints (except `/health`) require `Authorization: Bearer <access_token>`.

Interactive docs: `http://localhost:8002/docs`

---

### Tasks

#### GET /tasks

List tasks with optional filters.

**Query params:** `status`, `agent_id`, `search`, `limit` (default 50), `offset`

**Response `200`:**
```json
[
  {
    "id": "uuid",
    "task_code": "TASK-20260419-A3F1",
    "name": "Terraform Apply Production",
    "status": "running",
    "priority": "high",
    "pipeline": "terraform",
    "assigned_agent_id": "uuid",
    "agent_name": "Agent-01",
    "tags": ["prod", "infra"],
    "timeout_minutes": 30,
    "progress_pct": 65,
    "steps_completed": 4,
    "steps_total": 6,
    "elapsed": "4m 12s",
    "created_at": "2026-04-19T10:00:00Z",
    "started_at": "2026-04-19T10:01:00Z",
    "completed_at": null,
    "error_message": null
  }
]
```

#### POST /tasks

Create a new task.

**Request:**
```json
{
  "name": "Terraform Apply Production",
  "description": "Apply changes to prod infra",
  "priority": "high",
  "pipeline": "terraform",
  "assigned_agent_id": "uuid",
  "tags": ["prod", "infra"],
  "timeout_minutes": 30,
  "steps": ["Init workspace", "Plan", "Review", "Apply", "Verify", "Notify"]
}
```

**Response `201`:** Task object (same shape as list item).

#### GET /tasks/{id}

Full task detail including steps and latest resource snapshot.

**Response `200`:**
```json
{
  "...task fields...",
  "description": "Full description",
  "steps": [
    { "step_order": 1, "name": "Init workspace", "status": "completed", "duration_ms": 12000 },
    { "step_order": 2, "name": "Plan", "status": "running", "duration_ms": null }
  ],
  "resources": {
    "cpu_pct": 42,
    "mem_pct": 61,
    "disk_io_mbps": 3.2,
    "net_mbps": 0.8
  }
}
```

#### PATCH /tasks/{id}

Update task status, priority, agent assignment, or progress.

```json
{ "status": "paused" }
```

Valid statuses: `queued`, `running`, `paused`, `completed`, `failed`, `cancelled`

**Side effect:** publishes a `status_changed` event to Redis channel `tasks:events:{task_id}`.

#### POST /tasks/{id}/clone

Clone a task (re-run): creates a new queued task with the same name, steps, and config.

**Response `201`:** New task object.

#### GET /tasks/{id}/logs

Paginated task logs.

**Query params:** `limit` (default 200), `offset`, `stream=true` (switches to SSE)

**Response `200`:**
```json
[
  { "id": 1, "level": "INFO", "message": "Workspace initialized", "logged_at": "..." },
  { "id": 2, "level": "STEP", "message": "[Step 1] Init workspace — COMPLETED", "logged_at": "..." }
]
```

With `?stream=true`: responds as `text/event-stream` (SSE), publishing new log entries in real time from Redis pub/sub.

#### PATCH /tasks/{id}/steps/{step_order}

Update step status (`pending` → `running` → `completed`/`failed`/`skipped`).

Automatically sets `started_at`, `completed_at`, and `duration_ms`.

---

### Process Monitor

#### GET /process-monitor

Aggregate view: task stats by status + all agents + all active tasks.

**Response `200`:**
```json
{
  "stats": {
    "total": 248,
    "running": 18,
    "queued": 34,
    "paused": 2,
    "completed": 192,
    "failed": 2,
    "cancelled": 0
  },
  "agents": [ { "...AgentOut..." } ],
  "tasks": [ { "...TaskOut (active only)..." } ]
}
```

---

### Agents

#### GET /agents

List all agents with current active task count.

#### GET /agents/{id}

Single agent detail.

#### POST /agents/{id}/heartbeat

Agent workers call this to report liveness and status.

```json
{ "status": "online" }
```


---

### WebSocket

#### WS /ws/tasks/{id}

Real-time task events (status changes, step updates, progress).

**Connection:** `ws://localhost:8002/ws/tasks/{task_id}?token=<access_token>`

**Message format:**
```json
{ "type": "status_changed", "task_id": "uuid", "status": "completed" }
```

Subscribes to Redis channel `tasks:events:{task_id}`.

#### WS /ws/agents

Real-time agent status changes.

**Connection:** `ws://localhost:8002/ws/agents?token=<access_token>`

Subscribes to Redis channel `agents:events`.

---

### GET /health

```json
{ "status": "ok", "checks": { "database": "ok", "redis": "ok" } }
```

---

## Project Structure

```
supervisor-service/
├── app/
│   ├── main.py                    # FastAPI app, CORS, lifespan
│   ├── config.py                  # Settings from root ../../.env
│   ├── database.py                # SQLAlchemy async → PgBouncer
│   ├── redis_client.py            # Async Redis connection
│   ├── deps.py                    # require_auth + ws_auth
│   ├── models/
│   │   └── supervisor.py          # ORM: Agent, Task, TaskStep, TaskLog,
│   │                              #   TaskResource, MCPServer, MCPServerTool
│   ├── schemas/
│   │   └── supervisor.py          # Pydantic request/response models
│   ├── routers/
│   │   ├── tasks.py               # GET/POST/PATCH /tasks + logs + steps + clone
│   │   ├── agents.py              # GET /agents + heartbeat
│   │   ├── process_monitor.py     # GET /process-monitor
│   │   ├── mcp_servers.py         # CRUD /mcp-servers + tools
│   │   ├── websocket.py           # WS /ws/tasks/{id} + /ws/agents
│   │   └── health.py              # GET /health
│   └── services/
│       └── jwks_cache.py          # Fetches + caches RS256 public key from AuthService
├── requirements.txt
├── Dockerfile
└── .env.example
```

---

## JWT Validation

Same pattern as GeneralSettingsService — fetches JWKS from AuthService once per hour:

1. `GET /auth/.well-known/jwks.json` → cache public key for 1 hour
2. Validate every JWT locally with `pyjwt` — no per-request network call

---

## Redis Key Patterns

| Key | Purpose |
|-----|---------|
| `tasks:events:{task_id}` | Pub/sub channel — WS clients + SSE stream subscribe here |
| `agents:events` | Pub/sub channel — agent status changes |

---

## Database Access

Connects as `svc_supervisor` via PgBouncer (transaction pooling).

| Schema | Access |
|--------|--------|
| `tasks.*` | Full — `tasks`, `task_steps`, `task_logs`, `task_resources`, `agents` |
| `auth.*` | SELECT only — `users` (for FK references) |

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PGBOUNCER_HOST` | `localhost` | PgBouncer host |
| `PGBOUNCER_PORT` | `6432` | PgBouncer port |
| `DB_SUPERVISOR_USER` | `svc_supervisor` | Service DB user |
| `DB_SUPERVISOR_PASSWORD` | — | Service DB password |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PASSWORD` | — | Redis password |
| `AUTH_SERVICE_URL` | `http://localhost:8001` | AuthService base URL (for JWKS) |
| `JWT_ISSUER` | `dso-mcp-controller` | Expected JWT issuer |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed CORS origins |

# General Settings Service

> **Port:** 8003  
> **Stack:** FastAPI · PostgreSQL 15 (via PgBouncer) · Redis pub/sub · WebSocket  
> **DB user:** `svc_general` — owns `config.*`, `audit.*`, `jira.*`, reads `auth.*`, `tasks.*`

Handles system-wide settings, dashboard aggregation, real-time notifications, audit logs, and Jira sprint data for the DSO MCP Controller platform.

---

## Quick Start

### 1. Prerequisites

- Python 3.12+
- PostgreSQL + Redis running (`docker-compose up postgres redis pgbouncer`)
- **AuthService running** at port 8001 (this service fetches JWKS from it to validate JWTs)
- Root `.env` populated

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run

```bash
# Development (auto-reload)
uvicorn app.main:app --port 8003 --reload

# Production
uvicorn app.main:app --host 0.0.0.0 --port 8003 --workers 2
```

### 4. Verify

```bash
curl http://localhost:8003/health
# {"status":"ok","checks":{"database":"ok","redis":"ok"}}
```

---

## Docker

```bash
# Full stack (auth must start first — general-settings depends on it for JWKS)
docker-compose up postgres redis pgbouncer auth-service general-settings-service
```

---

## API Reference

All endpoints (except `/health`) require `Authorization: Bearer <access_token>`.

Interactive docs: `http://localhost:8003/docs`

---

### GET /dashboard

Aggregate dashboard data: task stats, active Jira sprint, service health.

**Response `200`:**
```json
{
  "stats": {
    "total_today": 248,
    "running": 18,
    "queued": 34,
    "paused": 2,
    "failed": 2,
    "completed": 192
  },
  "jira_sprint": {
    "name": "Sprint 12",
    "status": "active",
    "progress_pct": 68,
    "total_points": 50,
    "completed_points": 34,
    "start_date": "2026-04-14",
    "end_date": "2026-04-25"
  },
  "system_health": {
    "auth_service": "ok",
    "supervisor_service": "unknown",
    "queue_worker": "unknown",
    "mcp_bridge": "unknown"
  }
}
```

> `system_health` pings each service's `/health` endpoint. Fields populate as each service is built.

---

### GET /settings/general

List all general settings (key/value pairs with type casting).

**Response `200`:**
```json
[
  { "key": "banner_enabled", "value": false, "value_type": "boolean", "category": "banner", "description": "Show system-wide banner" },
  { "key": "banner_message", "value": "", "value_type": "string", "category": "banner", "description": "Banner text content" },
  { "key": "lock_mcp",       "value": false, "value_type": "boolean", "category": "mcp",    "description": "Prevent MCP config changes" }
]
```

Values are cast to their native types (`boolean`, `integer`, `json`, `string`).

---

### PATCH /settings/general

Update one or more settings by key.

**Request:**
```json
{
  "settings": [
    { "key": "banner_enabled", "value": "true" },
    { "key": "banner_message", "value": "Maintenance at 22:00 UTC" }
  ]
}
```

**Response `200`:** `{ "message": "Updated 2 setting(s)" }`

---

### GET /settings/admin

Get admin-only settings (single-row config table).

**Response `200`:**
```json
{
  "max_concurrent_tasks": 10,
  "task_timeout_default_min": 30,
  "enable_task_retry": true,
  "max_retry_attempts": 3,
  "global_session_timeout": 60,
  "enforce_2fa": false,
  "min_password_length": 12,
  "password_complexity": "standard",
  "maintenance_mode": false
}
```

---

### PATCH /settings/admin

Update any subset of admin settings.

**Request:** Any fields from the response above (all optional).

```json
{ "maintenance_mode": true, "enforce_2fa": true }
```

**Response `200`:** Updated `AdminSettingsOut` object.

---

### GET /notifications

List notifications for the authenticated user.

**Query params:**
- `unread_only=true` — only return unread notifications
- `limit=50` — max results (default 50)

**Response `200`:**
```json
[
  {
    "id": "uuid",
    "type": "task.failed",
    "title": "Task Failed",
    "message": "Terraform Apply Production failed after 3 retries",
    "is_read": false,
    "created_at": "2026-04-19T11:00:00Z"
  }
]
```

---

### PATCH /notifications/{id}/read

Mark a single notification as read.

**Response `200`:** `{ "message": "Marked as read" }`

---

### PATCH /notifications/read-all

Mark all unread notifications for the current user as read.

**Response `200`:** `{ "message": "All notifications marked as read" }`

---

### WS /ws/notifications

Real-time notification push via WebSocket.

**Connection:** `ws://localhost:8003/ws/notifications?token=<access_token>`

**Message format (JSON):**
```json
{
  "id": "uuid",
  "type": "task.completed",
  "title": "Task Completed",
  "message": "Vault secret rotation finished in 2m 14s",
  "is_read": false,
  "created_at": "2026-04-19T11:05:00Z"
}
```

The connection subscribes to a Redis pub/sub channel `notifications:user:{user_id}`. Any service that creates a notification and publishes to that channel will have the message forwarded to all connected clients for that user.

---

### GET /audit-logs

Paginated audit log with filtering.

**Query params:**
- `user_id` — filter by user UUID
- `action` — partial match on action name (e.g. `task.`)
- `from_date` / `to_date` — ISO datetime range
- `limit` (default 50, max 500)
- `offset` (default 0)

**Response `200`:**
```json
[
  {
    "id": 1042,
    "user_id": "uuid",
    "action": "task.created",
    "resource_type": "task",
    "resource_id": "uuid",
    "old_value": null,
    "new_value": { "name": "Terraform Apply", "priority": "high" },
    "ip_address": "192.168.1.10",
    "created_at": "2026-04-19T10:00:00Z"
  }
]
```

---

### GET /jira/sprints

List the 10 most recent Jira sprints.

**Response `200`:**
```json
[
  {
    "id": "uuid",
    "name": "Sprint 12",
    "status": "active",
    "start_date": "2026-04-14",
    "end_date": "2026-04-25",
    "total_story_points": 50,
    "completed_story_points": 34
  }
]
```

---

### GET /jira/sprints/{sprint_id}/tasks

List all Jira tasks in a sprint.

**Response `200`:**
```json
[
  {
    "id": "uuid",
    "jira_key": "DSO-142",
    "summary": "Implement vault secret rotation",
    "priority": "high",
    "status": "In Progress",
    "due_date": "2026-04-22",
    "jira_url": "https://your-org.atlassian.net/browse/DSO-142"
  }
]
```

---

### GET /health

Infrastructure health check.

**Response `200`:**
```json
{
  "status": "ok",
  "checks": { "database": "ok", "redis": "ok" }
}
```

---

## Project Structure

```
general-settings-service/
├── app/
│   ├── main.py                        # FastAPI app, CORS, lifespan
│   ├── config.py                      # Settings from root ../../.env
│   ├── database.py                    # SQLAlchemy async → PgBouncer
│   ├── redis_client.py                # Async Redis connection
│   ├── deps.py                        # require_auth + ws_auth dependencies
│   ├── models/
│   │   └── settings.py                # ORM: GeneralSetting, AdminSettings,
│   │                                  #   AuditLog, Notification,
│   │                                  #   JiraSprint, JiraTask, TaskReadOnly
│   ├── schemas/
│   │   └── settings.py                # Pydantic request/response models
│   ├── routers/
│   │   ├── dashboard.py               # GET /dashboard
│   │   ├── settings.py                # GET/PATCH /settings/general + /admin
│   │   ├── notifications.py           # GET/PATCH /notifications + WS
│   │   ├── audit.py                   # GET /audit-logs
│   │   ├── jira.py                    # GET /jira/sprints*
│   │   └── health.py                  # GET /health
│   └── services/
│       ├── jwks_cache.py              # Fetches + caches RS256 public key from AuthService
│       └── dashboard_service.py       # Task stats aggregation + sprint + health ping
├── requirements.txt
├── Dockerfile
└── .env.example
```

---

## JWT Validation

This service does **not** have the RS256 private key. It validates JWTs by:

1. Fetching `GET /auth/.well-known/jwks.json` from AuthService on first request
2. Caching the public key for 1 hour (`jwks_cache.py`)
3. Verifying every JWT locally with `pyjwt` — no per-request network call to AuthService

Cache is invalidated automatically after 1 hour. Call `jwks_cache.invalidate_cache()` to force a refresh (e.g., after key rotation).

---

## WebSocket Notification Flow

```
SupervisorService              GeneralSettings              Browser Client
       │                            │                             │
       │  task.failed event         │                             │
       │ ──────────────────────────►│                             │
       │                            │  INSERT notifications row   │
       │                            │  PUBLISH notifications:     │
       │                            │    user:{id}  →  Redis      │
       │                            │                             │
       │                            │  Redis pub/sub delivers     │
       │                            │ ──────────────────────────► WS send
       │                            │                             │
```

---

## Redis Key Patterns

| Key | Purpose |
|-----|---------|
| `notifications:user:{user_id}` | Pub/sub channel — all connected WS clients subscribe here |

---

## Database Access

Connects as `svc_general` via PgBouncer (transaction pooling).

| Schema | Access |
|--------|--------|
| `config.*` | Full — `general_settings`, `admin_settings` |
| `audit.*` | Full — `audit_logs`, `notifications` |
| `jira.*` | Full — `jira_sprints`, `jira_tasks` |
| `auth.*` | SELECT only — `users` (for FK references) |
| `tasks.*` | SELECT only — `tasks` (for dashboard stats) |

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PGBOUNCER_HOST` | `localhost` | PgBouncer host |
| `PGBOUNCER_PORT` | `6432` | PgBouncer port |
| `DB_GENERAL_CTRL_USER` | `svc_general` | Service DB user |
| `DB_GENERAL_CTRL_PASSWORD` | — | Service DB password |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PASSWORD` | — | Redis password |
| `AUTH_SERVICE_URL` | `http://localhost:8001` | AuthService base URL (for JWKS) |
| `JWT_ISSUER` | `dso-mcp-controller` | Expected JWT issuer |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed CORS origins |

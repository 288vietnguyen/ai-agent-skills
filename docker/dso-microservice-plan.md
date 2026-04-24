# DSO MCP Controller — Microservice Architecture Plan

> **5 Services:** Auth · UserControl · TaskControl · MCPControl · GeneralControl  
> **Stack:** FastAPI (Python) · PostgreSQL 15 · Redis · RabbitMQ · React

---

## Executive Summary

DSO MCP Controller is built as 5 independent microservices sharing a PostgreSQL database, Redis cache, and RabbitMQ message broker. Each service owns a logical domain of the 20-table schema and communicates via REST (sync) or RabbitMQ events (async). The Vite dev server proxies API paths directly to individual services; in production, a reverse proxy (nginx/Caddy) handles the same routing.

**Key principles:**
- Stateless services (horizontal scalability)
- Async event-driven side effects (audit logs, notifications)
- JWT issued by Auth, validated per-service via shared public key
- Per-service PostgreSQL schema (logical isolation, single physical instance)
- RBAC enforced at service layer

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     Frontend (React + TypeScript)                │
│   Login · Dashboard · Task Queue · Process Monitor · Settings   │
└────────────────────────┬────────────────────────────────────────┘
                         │ HTTPS
                         ▼
         ┌───────────────────────────────────┐
         │   Vite Proxy (dev) / nginx (prod)  │
         │   Path-based routing per service   │
         └──┬──────┬──────┬──────┬──────┬────┘
            │      │      │      │      │
            ▼      ▼      ▼      ▼      ▼
         ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────────┐
         │Auth  │ │User  │ │Task  │ │MCP   │ │General   │
         │:8001 │ │Ctrl  │ │Ctrl  │ │Ctrl  │ │Control   │
         │      │ │:8002 │ │:8003 │ │:8004 │ │:8005     │
         └──┬───┘ └──┬───┘ └──┬───┘ └──┬───┘ └────┬─────┘
            │        │        │        │           │
            └────────┴────────┴────────┴───────────┘
                         │                │
              ┌──────────▼───────┐  ┌─────▼──────────────┐
              │  PostgreSQL 15   │  │   Redis Cache       │
              │  (20 tables,     │  │   Sessions · RBAC   │
              │  per-schema      │  │   JWT blacklist ·   │
              │  grants via      │  │   Task state ·      │
              │  PgBouncer pool) │  │   Pub/Sub notifs    │
              └──────────────────┘  └────────────────────┘

              ┌──────────────────────────────────────────┐
              │             RabbitMQ                     │
              │  task.lifecycle · user.events            │
              │  auth.events · mcp.registry              │
              │  (all consumed by GeneralControl)        │
              └──────────────────────────────────────────┘

              ┌──────────────────────────────────────────┐
              │   External Integrations (Async)          │
              │   Jira · GitLab · Vault · Jenkins · SMTP │
              └──────────────────────────────────────────┘
```

---

## 2. Per-Service Breakdown

### 2.1 Auth Service — Port 8001

**Owns:** `users` (auth fields), `sessions`, `access_tokens`

**REST Endpoints:**

```
POST   /auth/login                → Validate credentials, issue JWT + refresh token
POST   /auth/login/sso            → OAuth2 initiation (GitLab, Microsoft)
POST   /auth/logout               → Revoke session, blacklist token in Redis
POST   /auth/refresh              → Issue new JWT from valid refresh token
POST   /auth/verify               → Validate JWT (called by other services to validate tokens)
POST   /auth/2fa/setup            → Initialize TOTP for user
POST   /auth/2fa/verify           → Validate TOTP code
GET    /auth/sessions             → List active sessions for current user
DELETE /auth/sessions/{id}        → Revoke specific session
POST   /auth/token/service        → Issue/rotate service token (GitLab, Vault, etc.)
GET    /auth/.well-known/jwks.json → Public key for token validation
GET    /auth/health
```

**Tech:**
- FastAPI + PyJWT (RS256) + bcrypt + pyotp (TOTP)
- `cryptography.fernet` (AES-256 for access token encryption)
- SQLAlchemy + asyncpg
- Redis (session store + JWT blacklist)

**Events published:** `auth.login`, `auth.logout`, `auth.2fa_enabled`

---

### 2.2 UserControl Service — Port 8002

**Owns:** `users` (profile), `roles`, `permissions`, `role_permissions`, `user_policies`

**REST Endpoints:**

```
GET    /users                     → List users (paginated, filterable by role/status)
GET    /users/{id}                → Get user + extended info
PATCH  /users/{id}                → Update profile (name, avatar, timezone)
DELETE /users/{id}                → Soft-delete (status=deactivated)
PATCH  /users/{id}/role           → Assign/change role
GET    /users/{id}/policies       → Get security policies
PATCH  /users/{id}/policies       → Update password policy, session timeout, IP whitelist

GET    /roles                     → List all roles
GET    /roles/{id}                → Role details + permission matrix
POST   /roles                     → Create custom role
PATCH  /roles/{id}                → Update role name/description
DELETE /roles/{id}                → Delete (non-system roles only)

GET    /permissions               → All permissions grouped by component
PATCH  /role-permissions          → Bulk update permission matrix (grid submit)

GET    /health
```

**Tech:**
- FastAPI + SQLAlchemy + Pydantic
- Redis (cache roles + permissions, 5-min TTL, invalidated on update)

**Events published:** `user.created`, `user.updated`, `user.deleted`, `role.updated`

**RBAC cache shape:**
```json
{
  "role:Supervisor:permissions": {
    "dashboard": ["view"],
    "task_queue": ["view", "create", "execute"],
    "process_monitor": ["view"]
  }
}
```

---

### 2.3 TaskControl Service — Port 8003

**Owns:** `tasks`, `task_steps`, `task_logs`, `task_resources`, `agents`

**REST Endpoints:**

```
POST   /tasks                     → Create task (status=queued, publish to RabbitMQ)
GET    /tasks                     → List tasks (filter: status, priority, agent, date)
GET    /tasks/{id}                → Task detail + steps summary
PATCH  /tasks/{id}                → Update name/priority/timeout
DELETE /tasks/{id}                → Cancel task (if queued or paused)

GET    /tasks/{id}/steps          → List execution steps
PATCH  /tasks/{id}/steps/{order}  → Retry/skip a step manually

GET    /tasks/{id}/logs           → Paginated log entries (?offset=0&limit=100)
GET    /tasks/{id}/logs?stream=1  → SSE live log stream (Server-Sent Events)
POST   /tasks/{id}/logs           → Append log entry (agent internal use)

GET    /tasks/{id}/resources      → Resource snapshot list
GET    /tasks/{id}/resources/latest → Latest CPU/MEM/disk/network
POST   /tasks/{id}/resources      → Record snapshot (agent internal use)

GET    /agents                    → List agents (status, load)
POST   /agents/{id}/heartbeat     → Agent heartbeat (update last_heartbeat_at)
PATCH  /agents/{id}               → Update max_concurrent_tasks

GET    /process-monitor           → Aggregated: tasks by status, agent load per agent

WS     /ws/tasks/{id}            → WebSocket for real-time step/status updates

GET    /health
```

**Tech:**
- FastAPI + SQLAlchemy + asyncpg
- SSE (Server-Sent Events) for live logs
- WebSocket (`fastapi.websockets`) for real-time task state
- RabbitMQ producer (pika)

**Task execution flow:**
```
1. POST /tasks           → status=queued, published to task.lifecycle
2. Worker agent picks up from RabbitMQ queue
3. Agent calls PATCH /tasks/{id} → status=running
4. Agent calls PATCH /tasks/{id}/steps/{n} per step
5. Agent streams logs via POST /tasks/{id}/logs
6. Agent records resources via POST /tasks/{id}/resources
7. Agent calls PATCH /tasks/{id} → status=completed|failed
8. Event published → GeneralControl creates notification
```

**Events published:** `task.created`, `task.started`, `task.step_completed`, `task.completed`, `task.failed`

---

### 2.4 MCPControl Service — Port 8004

**Owns:** `mcp_servers`, `mcp_server_tools`

**REST Endpoints:**

```
GET    /mcp-servers               → List registered servers (status, tool count)
POST   /mcp-servers               → Register server → auto-discovers tools
GET    /mcp-servers/{id}          → Server details
PATCH  /mcp-servers/{id}          → Update URL/name, enable/disable, lock
DELETE /mcp-servers/{id}          → Unregister server
POST   /mcp-servers/{id}/health   → Ping server (update status)
POST   /mcp-servers/{id}/refresh  → Re-fetch tool list from server

GET    /mcp-servers/{id}/tools    → List tools for server
PATCH  /mcp-servers/{id}/tools/{tid} → Enable/disable a tool
DELETE /mcp-servers/{id}/tools/{tid} → Remove tool

GET    /tool-catalog              → Search all tools across all servers
GET    /tool-catalog/{id}         → Full tool schema (name, description, input_schema)

GET    /lock-status               → Read general_settings.lock_mcp (cross-service read)

GET    /health
```

**Tech:**
- FastAPI + httpx (for health checks + MCP discovery)
- `mcp` Python library (stdio/HTTP transports)
- Redis (tool catalog cache, 1-hour TTL)

**Tool discovery on registration:**
```python
1. Connect to MCP server via MCP protocol
2. Call list_tools RPC
3. Parse tool metadata (name, description, input JSON Schema)
4. Upsert into mcp_server_tools
5. Cache in Redis
6. Publish mcp.tools_refreshed event
```

**Events published:** `mcp.server_registered`, `mcp.server_unregistered`, `mcp.tools_refreshed`

---

### 2.5 GeneralControl Service — Port 8005

**Owns:** `general_settings`, `admin_settings`, `audit_logs`, `notifications`, `jira_sprints`, `jira_tasks`

This service is **primarily an async event worker** (consumes all RabbitMQ events) and also exposes REST APIs for settings and dashboard data.

**REST Endpoints:**

```
GET    /settings/general          → All general settings (banner, lock_mcp, monitoring)
PATCH  /settings/general/{key}    → Update one setting
POST   /settings/general/banner   → Update banner (text, type, enabled)

GET    /settings/admin            → Admin settings (task limits, security, danger zone)
PATCH  /settings/admin            → Update admin settings

GET    /audit-logs                → Paginated audit log (filter: action, user, date)
GET    /audit-logs/{id}           → Audit entry details

GET    /notifications             → Unread notifications for current user
PATCH  /notifications/{id}        → Mark as read
DELETE /notifications/{id}        → Delete

GET    /dashboard                 → Aggregated: Jira summary, sprint progress, task counts

GET    /jira-sprints              → Cached sprint list
GET    /jira-tasks                → Cached tasks (filter: assignee, sprint, status)
POST   /jira-sync                 → Trigger manual Jira sync

POST   /jira-webhook              → Jira push webhook handler

WS     /ws/notifications          → WebSocket for real-time notification delivery

GET    /health
```

**Async Event Consumer (RabbitMQ):**

```
Subscribes to: task.lifecycle, user.events, auth.events, mcp.registry

On each event:
  1. Write to audit_logs (immutable record)
  2. Create notification for relevant users (e.g., task.failed → notify creator)
  3. Broadcast via WebSocket to connected clients
  4. Apply side effects (e.g., task.completed → update Jira task status)
```

**Jira Sync (APScheduler, every 5 min):**
```
1. Fetch active sprints from Jira REST API
2. Upsert into jira_sprints
3. Fetch tasks (assigned to DSO users by email match)
4. Upsert into jira_tasks
5. Publish jira.synced event
```

**Tech:**
- FastAPI + SQLAlchemy
- Celery + APScheduler (scheduled Jira sync)
- pika (RabbitMQ consumer)
- `atlassian-python-api` (Jira client)
- WebSocket (`fastapi.websockets`) for notification push

---

## 3. Inter-Service Communication

### Synchronous (REST/HTTP)

Used for: data lookup, state queries, JWT validation.

```
Service → Auth (verify JWT when needed)
Frontend → any service (user-facing requests)
MCPControl → general_settings (read lock_mcp flag)
TaskControl → MCPControl (list available tools)
```

Pattern: `httpx.AsyncClient` with 5s timeout, 3-retry exponential backoff, circuit breaker on 5 failures.

### Asynchronous (RabbitMQ Events)

Used for: audit trail, notifications, downstream side effects.

**Event schema:**
```json
{
  "event_type": "task.completed",
  "timestamp": "2026-04-18T10:30:00Z",
  "source_service": "task-control",
  "user_id": "uuid",
  "resource_type": "task",
  "resource_id": "task-uuid",
  "data": { "task_code": "TASK-2847", "status": "completed" },
  "metadata": { "ip_address": "10.0.0.1" }
}
```

**RabbitMQ topology:**
```
Exchanges (topic, durable):
  task.lifecycle    →  task.created, task.started, task.completed, task.failed
  user.events       →  user.created, user.updated, user.deleted
  auth.events       →  auth.login, auth.logout, auth.2fa_enabled
  mcp.registry      →  mcp.registered, mcp.unregistered, mcp.tools_refreshed

Queues (durable, manual ack):
  audit.events      ← binds to all exchanges (GeneralControl)
  notify.events     ← binds to task.*, user.*, auth.* (GeneralControl)
  admin.alerts      ← binds to critical events only (GeneralControl)
  agent.tasks       ← binds to task.created (external agent workers)

Dead Letter:
  dlq.audit.events  ← failed messages after 3 retries, 24h retention
```

---

## 4. Shared Infrastructure

### Reverse Proxy / Dev Proxy

**Dev:** Vite proxy routes `/api/*` and `/ws/*` by path prefix directly to individual service ports (configured in each frontend's `vite.config.ts`).

**Production:** nginx (or Caddy) with the same path-prefix routing rules. Each service validates the JWT itself using the Auth service's public key from `/auth/.well-known/jwks.json`, injecting `X-User-ID` and `X-User-Roles` headers internally.

### PostgreSQL 15 (Shared, Logical Separation)

**Schema layout:**
```sql
CREATE SCHEMA auth;    -- users, sessions, access_tokens
CREATE SCHEMA rbac;    -- roles, permissions, role_permissions, user_policies
CREATE SCHEMA tasks;   -- tasks, task_steps, task_logs, task_resources, agents
CREATE SCHEMA mcp;     -- mcp_servers, mcp_server_tools
CREATE SCHEMA jira;    -- jira_sprints, jira_tasks
CREATE SCHEMA config;  -- general_settings, admin_settings
CREATE SCHEMA audit;   -- audit_logs, notifications
```

Each service has a dedicated DB user with `GRANT` only on its own schemas. Cross-schema reads (e.g., UserControl reading `auth.users`) granted explicitly as `SELECT` only.

**Connection pooling:** PgBouncer in transaction mode (`pool_size=25`, `max_client_conn=1000`).

### Redis (Shared)

| Key pattern | TTL | Content |
|-------------|-----|---------|
| `session:{token_hash}` | 30 min | `{user_id, roles}` |
| `jwt_blacklist:{hash}` | Until exp | `"1"` |
| `role:{name}:permissions` | 5 min | Permission map |
| `task:{id}` | Until complete | `{status, progress, step}` |
| `mcp:tools:{server_id}` | 1 hr | Tool list JSON |
| `rate:{ip}` | 1 min | Request count |

Redis Pub/Sub channel: `notifications:user:{user_id}` → read by GeneralControl WebSocket server.

### RabbitMQ

Durable exchanges + queues, manual ack, dead-letter queue after 3 retries (24h retention). Admin UI at `:15672`.

---

## 5. Security

### JWT Scheme

- **Algorithm:** RS256 (private key in Auth service, public key in `/auth/.well-known/jwks.json`)
- **Expiry:** 15 min (access token) + 7 days (refresh, httpOnly cookie)
- **Payload:** `sub`, `username`, `roles`, `permissions` (cached from RBAC), `iat`, `exp`, `iss`
- **Revocation:** Blacklist in Redis on logout or password change

### RBAC Enforcement (2 layers)

1. **Service decorator:**
   ```python
   @require_permission("task_queue:create")
   async def create_task(...)
   ```
3. **PostgreSQL RLS:** Row-level security for sensitive tables (optional, Phase 5)

### Token Encryption

Access tokens (GitLab, Vault, etc.) encrypted at rest with AES-256 (Fernet). Key stored in environment variable, never in DB. Only the last 8 chars stored as `token_hint` for UI display.

### Password Security

bcrypt (cost factor 12) via `passlib`. Policy enforced per `user_policies.password_policy`: Standard = 12 chars + mixed case + number + symbol.

### Audit Trail

`audit_logs` is append-only. No UPDATE/DELETE grants. IP address + user agent recorded on every action. Retention: 2 years.

---

## 6. Frontend Integration

**Base URL:** All requests go to `https://api.dso.company.com` (prod, nginx) or through the Vite dev proxy at `http://localhost:3000` / `http://localhost:3001` (dev).

**Axios interceptor pattern:**
```typescript
// Auto-attach JWT
client.interceptors.request.use(req => {
  req.headers.Authorization = `Bearer ${authStore.token}`;
  return req;
});

// Auto-refresh on 401
client.interceptors.response.use(null, async err => {
  if (err.response?.status === 401) {
    const { token } = await client.post('/auth/refresh', { refresh_token });
    authStore.setToken(token);
    return client.request(err.config);
  }
  throw err;
});
```

**Real-time patterns:**
- **Task logs:** `EventSource` (SSE) → `GET /api/tasks/{id}/logs?stream=1`
- **Task state updates:** `WebSocket` → `ws://api.../ws/tasks/{id}`
- **Notifications:** `WebSocket` → `ws://api.../ws/notifications`

---

## 7. Phased Implementation Roadmap

### Phase 1 — Foundation (Weeks 1–3)
**Auth + UserControl + base infrastructure**

- PostgreSQL 15 + 20 tables + schema grants
- Redis + RabbitMQ + Vite proxy (basic routing)
- **Auth Service:** login, refresh, verify, session management
- **UserControl Service:** user CRUD, role list, permission matrix (no enforcement yet)
- Docker Compose for local dev
- Frontend: Login page + User list page

### Phase 2 — Task Execution (Weeks 4–6)
**TaskControl + real-time logs**

- **TaskControl Service:** full task CRUD, SSE log stream, resource snapshots
- **Agent heartbeat:** agents table, heartbeat endpoint
- RabbitMQ `task.lifecycle` exchange wired up
- **GeneralControl skeleton:** async worker that consumes events and writes `audit_logs`
- Frontend: Task Queue, Task Detail (live logs), Process Monitor

### Phase 3 — MCP Registry (Weeks 7–8)
**MCPControl + tool discovery**

- **MCPControl Service:** server registration, tool discovery, cache
- Frontend: Settings > MCP Servers page
- Integration test: register dummy MCP server → tools auto-populated

### Phase 4 — Settings + Jira (Weeks 9–10)
**GeneralControl fully functional**

- **GeneralControl:** settings REST, Jira sync (APScheduler), notifications, WebSocket
- Jira sync: sprints + tasks cached every 5 min
- Frontend: Dashboard (Jira cards), Settings pages, notification bell
- End-to-end test: task completed → notification pushed to UI

### Phase 5 — RBAC + Hardening (Weeks 11–12)
**Full permission enforcement**

- Service-level JWT middleware (verify via Auth public key, inject X-User-ID/X-User-Roles)
- Redis RBAC cache (invalidated on role changes)
- UserControl: full permission matrix grid CRUD
- Frontend: Roles page (permission matrix), Admin User Control (set policies, 2FA)
- Token encryption for access_tokens
- Load test: 1000 concurrent users

### Phase 6 — Production Readiness (Weeks 13+)
**Containers, CI/CD, monitoring**

- Docker images for all 5 services
- Kubernetes manifests (Deployment, Service, Ingress, ConfigMap, Secret)
- GitHub Actions CI/CD: test → build → push → deploy
- Prometheus + Grafana (request latency, error rate, DB pool)
- OpenAPI/Swagger docs auto-generated per service
- Deployment runbook + security guidelines

---

## 8. Technology Stack Summary

| Layer | Technology | Reason |
|-------|-----------|--------|
| Dev proxy | Vite built-in proxy | Path-based routing to services, zero extra containers |
| Prod proxy | nginx | Lightweight, path-based upstream routing |
| All services | FastAPI (Python) | Async, automatic OpenAPI docs, matches existing Python scripts |
| ORM | SQLAlchemy + asyncpg | Mature async ORM, excellent PostgreSQL support |
| Validation | Pydantic v2 | First-class FastAPI integration |
| Auth crypto | PyJWT + bcrypt + cryptography | Industry-standard Python security libs |
| Database | PostgreSQL 15 | ACID, JSON, RLS, excellent Python drivers |
| Cache | Redis | Simple, fast, Pub/Sub for real-time notifs |
| Message broker | RabbitMQ | Durable queues, topic routing, DLQ support |
| Jira client | atlassian-python-api | Official Jira REST client for Python |
| Scheduled jobs | APScheduler | Lightweight, works inside FastAPI process |
| MCP client | mcp (Python lib) | Official MCP protocol support |
| Frontend | React 18 + TypeScript | Already designed in mockups |
| Containers | Docker + Compose | Standard reproducible dev environment |

---

## 9. Project Directory Structure

```
dso-mcp-controller/
├── services/
│   ├── auth/
│   │   ├── main.py          # FastAPI app, routes
│   │   ├── models.py        # SQLAlchemy: users, sessions, access_tokens
│   │   ├── schemas.py       # Pydantic request/response schemas
│   │   ├── crypto.py        # JWT, bcrypt, AES-256 helpers
│   │   └── Dockerfile
│   │
│   ├── user-control/
│   │   ├── main.py          # FastAPI app, routes
│   │   ├── models.py        # roles, permissions, user_policies
│   │   ├── schemas.py
│   │   └── Dockerfile
│   │
│   ├── task-control/
│   │   ├── main.py          # FastAPI app, routes, SSE, WebSocket
│   │   ├── models.py        # tasks, task_steps, task_logs, task_resources
│   │   ├── schemas.py
│   │   └── Dockerfile
│   │
│   ├── mcp-control/
│   │   ├── main.py
│   │   ├── models.py        # mcp_servers, mcp_server_tools
│   │   ├── schemas.py
│   │   ├── mcp_client.py    # MCP tool discovery logic
│   │   └── Dockerfile
│   │
│   └── general-control/
│       ├── main.py          # FastAPI app, REST endpoints, WebSocket
│       ├── worker.py        # RabbitMQ consumer (audit + notifications)
│       ├── jira_sync.py     # Jira API sync + APScheduler
│       ├── models.py        # general_settings, audit_logs, notifications, jira_*
│       ├── schemas.py
│       └── Dockerfile
│
├── shared/
│   ├── database.py          # SQLAlchemy session factory, PgBouncer config
│   ├── auth.py              # JWT decode, current_user dependency
│   ├── rbac.py              # require_permission decorator
│   ├── events.py            # RabbitMQ publish/consume helpers, event schemas
│   └── redis_client.py      # Redis connection, cache helpers
│
├── infrastructure/
│   ├── postgres/
│   │   ├── schema.sql       # All 20 tables + schemas + grants
│   │   └── seed.sql         # roles, permissions, admin_settings seed data
│   └── docker-compose.yml   # Postgres, Redis, RabbitMQ, PgBouncer
│
├── frontend/                # React 18 + TypeScript SPA
│   ├── src/
│   │   ├── services/
│   │   │   ├── api.ts       # Axios client with JWT interceptors
│   │   │   └── websocket.ts # Notification + task WebSocket clients
│   │   └── pages/           # All UI pages (Login, Dashboard, TaskDetail, etc.)
│   └── Dockerfile
│
└── README.md
```

---

## 10. Performance Targets

| Metric | Target |
|--------|--------|
| API p95 response time | < 200ms |
| Auth login | < 500ms (bcrypt intentionally slow) |
| Task log stream latency | < 10ms |
| Concurrent users | 500+ |
| Task throughput | 100 tasks/min |
| Audit log writes | 10,000/hr |
| Notification delivery | < 1s |

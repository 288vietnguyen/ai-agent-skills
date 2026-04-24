# DSO MCP Controller — Frontend → Backend API Integration Plan

> **Goal:** Replace all hardcoded mock data and direct DB calls in the React monolith
> with real HTTP API calls to four FastAPI backend microservices.

---

## 1. Target Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│              Frontend Monolith (React + TypeScript)              │
│                    services/frontend/  :3000                     │
│                                                                  │
│  LoginPage · Dashboard · TaskQueue · TaskDetail · CreateTask     │
│  ProcessMonitor · Settings · UserControl · RolePermission        │
└──────────────────────────┬──────────────────────────────────────┘
                           │  HTTP/JSON  (Vite proxy → nginx prod)
          ┌────────────────┼────────────────┐
          │                │                │                │
          ▼                ▼                ▼                ▼
   ┌────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
   │AuthService │  │ Supervisor   │  │ GeneralSet-  │  │ UserControl  │
   │  :8001     │  │  Service     │  │  tingsService│  │  Service     │
   │            │  │  :8002       │  │  :8003       │  │  :8004       │
   └─────┬──────┘  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘
         │                │                  │                  │
         └────────────────┴──────────────────┴──────────────────┘
                                    │
                    ┌───────────────┼────────────┐
                    ▼               ▼            ▼
             PostgreSQL 15       Redis 7      RabbitMQ 3
             (PgBouncer pool)  (cache/pubsub) (events)
```

---

## 2. Service Responsibilities

### 2.1 AuthService — Port 8001

Owns: authentication lifecycle, JWT issuance, sessions, 2FA.

| DB Tables | `auth.users` (auth fields), `auth.sessions`, `auth.access_tokens` |
|-----------|------------------------------------------------------------------|
| Redis | Session cache, JWT blacklist |
| Events published | `auth.login`, `auth.logout`, `auth.2fa_enabled` |

**Endpoints:**

```
POST  /auth/login              → credentials → JWT access + refresh cookie
POST  /auth/logout             → revoke session, blacklist token
POST  /auth/refresh            → new JWT from refresh cookie
POST  /auth/verify             → validate JWT (called by other services)
POST  /auth/2fa/setup          → initialize TOTP
POST  /auth/2fa/verify         → validate TOTP code
GET   /auth/sessions           → list active sessions for current user
DELETE /auth/sessions/{id}     → revoke session
GET   /auth/.well-known/jwks.json → RS256 public key
GET   /auth/health
```

**Response contract — POST /auth/login:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "id": "uuid",
    "username": "vnguyen",
    "full_name": "Viet Nguyen",
    "role": "Super Admin",
    "avatar_initials": "VN"
  }
}
```

---

### 2.2 SupervisorService — Port 8002

Owns: task lifecycle, agent management, MCP server registry, process monitoring.
This is the core domain of the "Supervisor AI" platform.

| DB Tables | `tasks.*`, `task_steps`, `task_logs`, `task_resources`, `agents`, `mcp_servers`, `mcp_server_tools` |
|-----------|------------------------------------------------------------------------------------------------------|
| Redis | Task state cache, agent heartbeat |
| Events published | `task.created`, `task.started`, `task.completed`, `task.failed`, `mcp.registered` |

**Endpoints:**

```
# Tasks
GET    /tasks                        → list (filter: status, agent, search, page)
POST   /tasks                        → create task
GET    /tasks/{id}                   → detail + steps + resources
PATCH  /tasks/{id}                   → update status (paused/running/cancelled/queued)
POST   /tasks/{id}/clone             → re-run (clone task)
GET    /tasks/{id}/logs              → paginated logs
GET    /tasks/{id}/logs?stream=1     → SSE live log stream
PATCH  /tasks/{id}/steps/{n}        → retry/skip a step

# Process Monitor
GET    /process-monitor              → summary stats + full task list

# Agents
GET    /agents                       → list agents with status + load
GET    /agents/{id}                  → agent detail
POST   /agents/{id}/heartbeat        → agent heartbeat (called by agent workers)

# MCP Servers
GET    /mcp-servers                  → list registered MCP servers
POST   /mcp-servers                  → register new server
GET    /mcp-servers/{id}             → server detail + tools
PATCH  /mcp-servers/{id}            → update server config
DELETE /mcp-servers/{id}            → unregister
GET    /mcp-servers/{id}/tools       → list discovered tools

# WebSocket
WS     /ws/tasks/{id}               → real-time step/status/progress events
WS     /ws/agents                   → agent status changes

GET    /health
```

**Response contract — GET /tasks:**
```json
[
  {
    "id": "uuid",
    "code": "TASK-20260419-0042",
    "name": "Terraform Apply Production",
    "status": "running",
    "priority": "high",
    "agent_id": "uuid",
    "agent_name": "Agent-01",
    "pipeline": "terraform",
    "tags": ["prod", "infra"],
    "timeout_minutes": 30,
    "progress_pct": 65,
    "steps_completed": 4,
    "steps_total": 6,
    "elapsed": "4m 12s",
    "created_at": "2026-04-19T10:00:00Z",
    "started_at": "2026-04-19T10:01:00Z"
  }
]
```

**Response contract — GET /tasks/{id} (detail):**
```json
{
  "...task fields above...",
  "description": "Full description",
  "steps": [
    { "order": 1, "name": "Init workspace", "status": "completed", "duration": "12s" },
    { "order": 2, "name": "Plan", "status": "running", "duration": null }
  ],
  "resources": {
    "cpu_pct": 42,
    "mem_pct": 61,
    "disk_io_mbps": 3.2,
    "net_mbps": 0.8
  }
}
```

---

### 2.3 GeneralSettingsService — Port 8003

Owns: system-wide settings, dashboard aggregation, notifications, audit logs, Jira sync.

| DB Tables | `config.general_settings`, `config.admin_settings`, `audit.audit_logs`, `audit.notifications`, `jira.jira_sprints`, `jira.jira_tasks` |
|-----------|---------------------------------------------------------------------------------------------------------------------------------------|
| Redis | Settings cache, notification pub/sub |
| Events consumed | All events → writes audit_logs, pushes notifications |

**Endpoints:**

```
# Dashboard
GET    /dashboard                    → task stats + Jira sprint + system health

# General Settings
GET    /settings/general             → all key/value settings
PATCH  /settings/general             → update one or many settings
GET    /settings/admin               → admin-only settings
PATCH  /settings/admin               → update admin settings

# Notifications
GET    /notifications                → list for current user (unread first)
PATCH  /notifications/{id}/read      → mark read
PATCH  /notifications/read-all       → mark all read
WS     /ws/notifications             → real-time push

# Audit Logs
GET    /audit-logs                   → paginated (filter: user, action, date)

# Jira (internal sync, exposed read-only)
GET    /jira/sprints                 → active + recent sprints
GET    /jira/sprints/{id}/tasks      → tasks in sprint

GET    /health
```

**Response contract — GET /dashboard:**
```json
{
  "stats": {
    "total_tasks_today": 248,
    "running": 18,
    "queued": 34,
    "failed": 2,
    "completed": 194
  },
  "jira_sprint": {
    "name": "Sprint 12",
    "progress_pct": 68,
    "open": 4,
    "in_progress": 7,
    "done": 24
  },
  "system_health": {
    "auth_service": "online",
    "supervisor_service": "online",
    "queue_worker": "warning",
    "mcp_bridge": "online"
  }
}
```

---

### 2.4 UserControlService — Port 8004

Owns: user profiles, RBAC (roles, permissions, policies).

| DB Tables | `auth.users` (profile fields), `rbac.roles`, `rbac.permissions`, `rbac.role_permissions`, `rbac.user_policies` |
|-----------|----------------------------------------------------------------------------------------------------------------|
| Redis | RBAC permission cache (invalidated on role changes) |
| Events published | `user.created`, `user.role_changed`, `user.blocked` |

**Endpoints:**

```
# Users
GET    /users                        → list (filter: role, status, search)
GET    /users/{id}                   → profile + role + policies
POST   /users                        → create user
PATCH  /users/{id}                   → update profile / role / status
DELETE /users/{id}                   → deactivate user
PATCH  /users/{id}/policy            → update password policy / session timeout

# Roles
GET    /roles                        → list all roles with color + permission count
GET    /roles/{id}                   → role detail + full permission matrix
POST   /roles                        → create role
PATCH  /roles/{id}                   → update name/description/color
DELETE /roles/{id}                   → delete (only non-system roles)

# Permissions
GET    /permissions                  → full permission matrix (component × type)
PUT    /roles/{id}/permissions       → replace full permission set for role
PATCH  /roles/{id}/permissions/{pid} → grant/revoke single permission

GET    /health
```

---

## 3. Frontend API Surface (Current → Real API Mapping)

### What needs real API backing today (frontend already calls these):

| Frontend Call | File | Target Service | Endpoint |
|--------------|------|----------------|----------|
| `authService.login()` | `services/auth.ts` | AuthService | `POST /auth/login` |
| `authService.logout()` | `services/auth.ts` | AuthService | `POST /auth/logout` |
| `authService.verify()` | `services/auth.ts` | AuthService | `POST /auth/verify` |
| `taskService.list()` | `services/taskService.ts` | SupervisorService | `GET /tasks` |
| `taskService.get()` | `services/taskService.ts` | SupervisorService | `GET /tasks/{id}` |
| `taskService.create()` | `services/taskService.ts` | SupervisorService | `POST /tasks` |
| `taskService.stop()` | `services/taskService.ts` | SupervisorService | `PATCH /tasks/{id}` |
| `taskService.pause()` | `services/taskService.ts` | SupervisorService | `PATCH /tasks/{id}` |
| `taskService.resume()` | `services/taskService.ts` | SupervisorService | `PATCH /tasks/{id}` |
| `taskService.retry()` | `services/taskService.ts` | SupervisorService | `PATCH /tasks/{id}` |
| `taskService.rerun()` | `services/taskService.ts` | SupervisorService | `POST /tasks/{id}/clone` |
| `taskService.processMonitor()` | `services/taskService.ts` | SupervisorService | `GET /process-monitor` |
| `taskService.agents()` | `services/taskService.ts` | SupervisorService | `GET /agents` |
| SSE log stream | `hooks/useTaskLogs.ts` | SupervisorService | `GET /tasks/{id}/logs?stream=1` |
| WebSocket events | `hooks/useTaskWebSocket.ts` | SupervisorService | `WS /ws/tasks/{id}` |

### What needs new frontend service files (pages exist but hardcoded):

| Page | Data Source | New Service File |
|------|-------------|------------------|
| `DashboardPage` | hardcoded stats | `services/dashboardService.ts` → GeneralSettingsService |
| `TaskDetailPage` logs | hardcoded mock | Already wired, needs real backend |
| Settings pages (Phase 4) | not built | `services/settingsService.ts` → GeneralSettingsService |
| User Control (Phase 5) | not built | `services/userService.ts` → UserControlService |
| Roles (Phase 5) | not built | `services/roleService.ts` → UserControlService |
| Notifications | not built | `services/notificationService.ts` → GeneralSettingsService |

---

## 4. Vite Proxy Routing (already configured in `vite.config.ts`)

```
/api/auth/*          → AuthService       :8001
/api/tasks/*         → SupervisorService :8002
/api/agents/*        → SupervisorService :8002
/api/process-monitor → SupervisorService :8002
/api/mcp-servers/*   → SupervisorService :8002
/api/tool-catalog/*  → SupervisorService :8002
/api/dashboard/*     → GeneralSettings   :8003
/api/settings/*      → GeneralSettings   :8003
/api/notifications/* → GeneralSettings   :8003
/api/audit-logs/*    → GeneralSettings   :8003
/api/jira/*          → GeneralSettings   :8003
/api/users/*         → UserControl       :8004
/api/roles/*         → UserControl       :8004
/api/permissions/*   → UserControl       :8004
/ws/tasks/*          → SupervisorService :8002 (WS)
/ws/notifications    → GeneralSettings   :8003 (WS)
```

> **Note:** `vite.config.ts` currently maps UserControl to `:8002` and GeneralSettings to `:8005`.
> Update the port assignments to match this plan when implementing.

---

## 5. JWT Flow

```
Login  →  AuthService issues JWT (RS256, 15-min expiry)
        →  JWT stored in Zustand (persisted localStorage key: dso-auth)
        →  Refresh token stored in httpOnly cookie

Every API request:
  Axios interceptor  →  Authorization: Bearer <token>

On 401 response:
  Axios interceptor  →  POST /api/auth/refresh (cookie-based, no body)
                    →  New JWT stored, request retried
                    →  On refresh failure → logout + redirect /login

Other services validate JWT:
  Option A (simple): Call POST /auth/verify on each request
  Option B (fast):   Decode JWT locally using cached JWKS public key
  Recommended: Option B with 1-hour JWKS cache, fallback to Option A
```

---

## 6. Inter-Service Communication

Services communicate with each other only for:
- JWT validation (any service → AuthService `/auth/verify` or JWKS)
- Tool discovery (SupervisorService reads MCP server tool list from its own DB)
- No direct service-to-service calls for user data — each service reads what it needs from shared DB under its granted schema permissions

**RabbitMQ events (async, fire-and-forget):**

| Publisher | Exchange | Event | Consumer |
|-----------|----------|-------|----------|
| AuthService | `auth.events` | `auth.login` | GeneralSettings (audit) |
| AuthService | `auth.events` | `auth.logout` | GeneralSettings (audit) |
| SupervisorService | `task.lifecycle` | `task.completed` | GeneralSettings (audit + notification) |
| SupervisorService | `task.lifecycle` | `task.failed` | GeneralSettings (audit + notification) |
| UserControlService | `user.events` | `user.role_changed` | GeneralSettings (audit) + AuthService (invalidate cache) |

---

## 7. Implementation Phases

### Phase 1 — AuthService (Priority: Blocking)
Everything is blocked until users can actually log in.

- [ ] FastAPI project scaffold (`services/auth-service/`)
- [ ] `POST /auth/login` — bcrypt verify, JWT RS256 issue, session create
- [ ] `POST /auth/logout` — blacklist token in Redis, revoke session
- [ ] `POST /auth/refresh` — validate refresh cookie, issue new JWT
- [ ] `POST /auth/verify` — decode and validate JWT
- [ ] `GET /auth/.well-known/jwks.json` — serve RS256 public key
- [ ] `GET /auth/health`
- [ ] Connect to PostgreSQL via PgBouncer (`svc_auth` user)
- [ ] Connect to Redis (session store + blacklist)
- [ ] Remove mock login fallback from `services/frontend/src/services/auth.ts`

**Deliverable:** Real login with `vnguyen / Admin@DSO2026!` seed user.

---

### Phase 2 — SupervisorService (Priority: Core Feature)

- [ ] FastAPI project scaffold (`services/supervisor-service/`)
- [ ] JWT validation middleware (decode via JWKS, inject user context)
- [ ] `GET/POST /tasks` — list and create
- [ ] `GET/PATCH /tasks/{id}` — detail and status update
- [ ] `POST /tasks/{id}/clone` — re-run
- [ ] `GET /tasks/{id}/logs` — paginated
- [ ] `GET /tasks/{id}/logs?stream=1` — SSE log stream
- [ ] `GET /process-monitor` — aggregated stats
- [ ] `GET /agents` — agent list
- [ ] `WS /ws/tasks/{id}` — real-time events via Redis pub/sub
- [ ] RabbitMQ publisher: `task.lifecycle` exchange

**Deliverable:** TaskQueue, TaskDetail, ProcessMonitor pages fully live.

---

### Phase 3 — GeneralSettingsService (Priority: Dashboard + Notifications)

- [ ] FastAPI project scaffold (`services/general-settings-service/`)
- [ ] `GET /dashboard` — aggregate stats from DB + Jira cache
- [ ] `GET/PATCH /settings/general` — general settings CRUD
- [ ] `GET /notifications` + mark read
- [ ] `WS /ws/notifications` — push via Redis pub/sub
- [ ] RabbitMQ consumer: all exchanges → write `audit_logs`, push notifications
- [ ] APScheduler: Jira sync every 5 min
- [ ] Frontend: wire `DashboardPage` to `GET /api/dashboard`
- [ ] Frontend: add `services/dashboardService.ts`

**Deliverable:** Live dashboard stats, notification bell, working settings page.

---

### Phase 4 — UserControlService (Priority: Admin)

- [ ] FastAPI project scaffold (`services/user-control-service/`)
- [ ] `GET/POST /users` — list and create
- [ ] `GET/PATCH/DELETE /users/{id}` — profile management
- [ ] `GET/POST/PATCH/DELETE /roles` — role CRUD
- [ ] `GET/PUT/PATCH /roles/{id}/permissions` — permission matrix
- [ ] Redis RBAC cache: invalidate on role change
- [ ] Frontend: build `UserControlPage`, `RolePermissionPage`
- [ ] Frontend: add `services/userService.ts`, `services/roleService.ts`

**Deliverable:** Full admin panel — create users, assign roles, manage permissions.

---

## 8. Backend Project Structure (per service)

```
services/
├── auth-service/
│   ├── app/
│   │   ├── main.py            # FastAPI app, lifespan, routers
│   │   ├── config.py          # Settings from env vars
│   │   ├── database.py        # SQLAlchemy async engine + session
│   │   ├── redis_client.py    # Redis connection
│   │   ├── models/            # SQLAlchemy ORM models
│   │   ├── schemas/           # Pydantic request/response models
│   │   ├── routers/
│   │   │   ├── auth.py        # All /auth/* endpoints
│   │   │   └── health.py
│   │   ├── services/
│   │   │   ├── jwt_service.py # RS256 issue/verify, JWKS
│   │   │   └── auth_service.py# Login logic, bcrypt, session
│   │   └── middleware/
│   │       └── jwt_auth.py    # FastAPI dependency for protected routes
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
│
├── supervisor-service/        # Same structure, tasks/agents/mcp domains
├── general-settings-service/  # Same structure, settings/notifications/jira
└── user-control-service/      # Same structure, users/roles/permissions
```

---

## 9. Frontend Changes Required

### `vite.config.ts` — Update port map to match this plan:
```ts
AUTH_SERVICE_URL    → :8001  (no change)
SUPERVISOR_URL      → :8002  (rename from TASK_CTRL_URL)
GENERAL_SETTINGS_URL→ :8003  (rename from GENERAL_CTRL_URL)
USER_CTRL_URL       → :8004  (port change from :8002)
```

### `services/frontend/src/services/` — Files to update:
| File | Change |
|------|--------|
| `auth.ts` | Remove mock fallback after Phase 1 is live |
| `taskService.ts` | No URL changes (paths already correct) |
| `dashboardService.ts` | **Create new** — `GET /api/dashboard` |
| `settingsService.ts` | **Create new** — `GET/PATCH /api/settings/general` |
| `notificationService.ts` | **Create new** — `GET /api/notifications`, `WS /ws/notifications` |
| `userService.ts` | **Create new** — `GET/POST/PATCH /api/users` |
| `roleService.ts` | **Create new** — `GET/POST/PATCH /api/roles`, `/api/permissions` |

### `services/frontend/src/pages/` — Pages to wire up:
| Page | Phase | Action |
|------|-------|--------|
| `LoginPage` | 1 | Remove dev quick-login button when auth live |
| `DashboardPage` | 3 | Replace hardcoded stats with `GET /api/dashboard` |
| `TaskQueuePage` | 2 | Already wired — confirm real data shape |
| `TaskDetailPage` | 2 | Already wired — confirm SSE + WS |
| `CreateTaskPage` | 2 | Already wired — confirm real data shape |
| `ProcessMonitorPage` | 2 | Already wired — confirm real data shape |
| `NotificationsPage` | 3 | **Create new** |
| `GeneralSettingsPage` | 3 | **Create new** |
| `MCPServersPage` | 2 | **Create new** |
| `UserControlPage` | 4 | **Create new** |
| `RolePermissionPage` | 4 | **Create new** |

---

## 10. Shared Python Utilities

Create `services/shared/` (installed as local package in each service):

```
services/shared/
├── jwt_utils.py     # RS256 decode, JWKS fetch + cache, inject_user dep
├── rabbitmq.py      # aio-pika connection, publisher helper
├── redis_utils.py   # Connection pool, get/set/delete helpers
└── audit.py         # Publish audit event to RabbitMQ
```

Each service adds to `requirements.txt`:
```
../shared   # editable local install
fastapi[all]>=0.115
sqlalchemy[asyncio]>=2.0
asyncpg
pyjwt[crypto]
bcrypt
aio-pika
redis[hiredis]
httpx
```

---

## 11. `.env` Updates Needed

Add to root `.env` and `.env.example`:

```bash
# Rename service ports to match this plan
SUPERVISOR_SERVICE_URL=http://localhost:8002
GENERAL_SETTINGS_URL=http://localhost:8003
USER_CTRL_URL=http://localhost:8004   # port changed from 8002

# RS256 key pair (generate with: openssl genrsa -out keys/private.pem 2048)
JWT_PRIVATE_KEY_PATH=./keys/private.pem
JWT_PUBLIC_KEY_PATH=./keys/public.pem

# Jira (for GeneralSettingsService)
JIRA_BASE_URL=https://your-org.atlassian.net
JIRA_USER=your-email@example.com
JIRA_API_TOKEN=change_me
JIRA_PROJECT_KEY=DSO
```

---

## 12. Success Criteria per Phase

| Phase | Can do this without mock data |
|-------|-------------------------------|
| 1 — Auth | Login with real DB user, JWT in localStorage, logout works |
| 2 — Supervisor | Create a task, see it appear in queue, view live logs, see agent list |
| 3 — GeneralSettings | Dashboard shows real task counts, notification bell updates in real-time |
| 4 — UserControl | Create a user, assign role, see permission matrix update |

# DSO AI Agent Control — Microservices Memory

## Architecture Overview

**Stack:** FastAPI (Python) · React 18 (TypeScript) · PostgreSQL 15 · Redis 7 · RabbitMQ 3  
**Pattern:** Microservices, event-driven async (RabbitMQ), JWT RS256 auth, Docker Compose  
**Auth model:** All services validate tokens via `POST /auth/verify` (Auth Service acts as gateway)

```
Browser (React :3000)
    │
    ├─ /api/auth/*          → Auth Service       :8001
    ├─ /api/tasks/*         → Supervisor Service  :8002
    ├─ /api/agents/*        → Supervisor Service  :8002
    ├─ /api/process-monitor → Supervisor Service  :8002
    ├─ /api/dashboard/*     → General Settings    :8003
    ├─ /api/settings/*      → General Settings    :8003
    ├─ /api/notifications/* → General Settings    :8003
    ├─ /api/audit-logs/*    → General Settings    :8003
    ├─ /api/jira/*          → General Settings    :8003
    ├─ /api/users/*         → User Control        :8004
    ├─ /api/roles/*         → User Control        :8004
    ├─ /api/permissions/*   → User Control        :8004
    ├─ /ws/tasks/*          → Supervisor WS       :8002
    └─ /ws/notifications    → General Settings WS :8003
```

---

## Services

### 1. Auth Service — `:8001`
**Path:** `services/auth-service/`  
**Responsibility:** Authentication lifecycle, JWT (RS256) issuance, sessions, 2FA (TOTP), token blacklist

**Key files:**
- `app/routers/auth.py` — All auth endpoints
- `app/services/auth_service.py` — Business logic (bcrypt, sessions)
- `app/services/jwt_service.py` — RS256 JWT sign/verify, JWKS endpoint
- `app/models/auth.py` — users, sessions, access_tokens tables
- `app/schemas/auth.py` — Pydantic request/response models

**Endpoints:**
```
POST   /auth/login                  → JWT access + refresh tokens
POST   /auth/logout                 → Revoke session, blacklist token
POST   /auth/refresh                → New access token from refresh
POST   /auth/verify                 → Validate token (called by other services)
POST   /auth/2fa/setup              → Generate TOTP secret + QR URI
POST   /auth/2fa/verify             → Verify TOTP code
GET    /auth/.well-known/jwks.json  → Public RS256 key (JWKS)
DELETE /auth/sessions/{id}          → Revoke specific session
GET    /auth/health
```

**Infrastructure:**
- **Redis:** JWT blacklist (token revocation), session cache
- **Postgres:** users, sessions, access_tokens tables (via PgBouncer)

**JWT details:**
- Algorithm: RS256, Expiry: 15 min (access), 7d (refresh)
- Key pair in `services/auth-service/keys/` (gitignored)
- Generate with `generate_keys.sh`

---

### 2. Supervisor Service — `:8002`
**Path:** `services/supervisor-service/`  
**Responsibility:** Task lifecycle, agent management, MCP server registry, real-time monitoring

**Key files:**
- `app/routers/tasks.py` — Task CRUD, logs (paginated + SSE)
- `app/routers/agents.py` — Agent list, heartbeat, status
- `app/routers/process_monitor.py` — System stats aggregation
- `app/routers/websocket.py` — Real-time task event stream
- `app/models/supervisor.py` — tasks, task_steps, task_logs, task_resources, agents, mcp_servers, mcp_server_tools

**Endpoints:**
```
GET    /tasks                       → List (filter by status/priority/pipeline, paginated)
POST   /tasks                       → Create task
GET    /tasks/{id}                  → Detail + steps + resources
PATCH  /tasks/{id}                  → Update status (run/pause/cancel)
POST   /tasks/{id}/clone            → Re-run task
GET    /tasks/{id}/logs             → Paginated logs
GET    /tasks/{id}/logs?stream=1    → SSE live log stream
GET    /process-monitor             → Aggregated stats + summary
GET    /agents                      → Agent list
POST   /agents/{id}/heartbeat       → Agent heartbeat
GET    /mcp-servers                 → Registered MCP servers
POST   /mcp-servers                 → Register new MCP server
WS     /ws/tasks/{id}               → Real-time task events
GET    /health
```

**Infrastructure:**
- **Redis:** Task status cache, pub/sub for real-time events
- **RabbitMQ:** Publishes task events → consumed by General Settings
- **Postgres:** tasks, task_steps, task_logs, task_resources, agents, mcp_servers tables

**Task statuses:** `pending → running → paused | completed | failed | cancelled`

---

### 3. General Settings Service — `:8003`
**Path:** `services/general-settings-service/`  
**Responsibility:** Dashboard aggregation, system settings, notifications, audit logs, Jira sync

**Key files:**
- `app/routers/dashboard.py` — Dashboard stats + health
- `app/routers/settings.py` — General & admin settings CRUD
- `app/routers/notifications.py` — In-app notification bell + WebSocket
- `app/routers/audit.py` — Immutable audit log
- `app/routers/jira.py` — Cached Jira sprint/task data
- `app/services/` — RabbitMQ consumer, Jira sync scheduler (APScheduler, 5 min)

**Endpoints:**
```
GET    /dashboard                   → Task stats + Jira sprint + system health
GET    /settings/general            → All general settings
PATCH  /settings/general            → Update settings (banner, MCP lock, monitoring)
GET    /settings/admin              → Admin-only settings
PATCH  /settings/admin              → Update (task execution, security, danger zone)
GET    /notifications               → User notifications list
PATCH  /notifications/{id}/read     → Mark as read
PATCH  /notifications/read-all      → Mark all read
WS     /ws/notifications            → Real-time notification push
GET    /audit-logs                  → Paginated audit log
GET    /jira/sprints                → Sprint list
GET    /jira/sprints/{id}/tasks     → Tasks in sprint
GET    /health
```

**Infrastructure:**
- **RabbitMQ:** Consumes ALL service events → writes audit_logs, dispatches notifications
- **Postgres:** general_settings, admin_settings, audit_logs, notifications, jira_sprints, jira_tasks

**Settings categories:**
- `general_settings`: dev_banner, mcp_lock_enabled, monitoring_enabled, theme
- `admin_settings`: max_concurrent_tasks, default_timeout, 2fa_required, session_timeout, danger-zone flags

---

### 4. User Control Service — `:8004`
**Path:** `services/user-control-service/`  
**Responsibility:** User profiles, RBAC (roles, permissions, policies), user management

**Key files:**
- `app/routers/users.py` — User CRUD + policy management
- `app/routers/roles.py` — Role CRUD + permission matrix
- `app/models/user_control.py` — users, roles, permissions, role_permissions, user_policies
- `app/services/jwks_cache.py` — JWT validation via Auth Service JWKS

**Endpoints:**
```
GET    /users                       → List users
GET    /users/{id}                  → User detail
POST   /users                       → Create user
PATCH  /users/{id}                  → Update profile / role
DELETE /users/{id}                  → Deactivate user
PATCH  /users/{id}/policy           → Update security policy
GET    /roles                       → List roles
GET    /roles/{id}                  → Role + full permission matrix
POST   /roles                       → Create custom role
PATCH  /roles/{id}                  → Update role
DELETE /roles/{id}                  → Delete (non-system roles only)
GET    /permissions                 → Full permission matrix
PUT    /roles/{id}/permissions      → Replace all permissions for role
PATCH  /roles/{id}/permissions/{pid}→ Grant/revoke single permission
GET    /health
```

**Infrastructure:**
- **Redis:** RBAC permission cache (5-min TTL, invalidated on role change)
- **Postgres:** users (profile), roles, permissions, role_permissions, user_policies

**Built-in roles:** Super Admin, Supervisor, Operator, Viewer  
**Permission components:** dashboard, task_queue, process_monitor, agents, mcp_servers, general_settings, admin_settings, user_control, role_permission, analytics  
**Permission types:** view, create, edit, delete, execute

**user_policies fields:** password_expiry_days, max_sessions, session_timeout_minutes, ip_whitelist (ARRAY), mfa_required, 2fa_method

---

### 5. MCP Service — `:8005`
**Path:** `services/mcp-service/`  
**Responsibility:** MCP (Model Context Protocol) server bridge, tool discovery, tool execution

**Key files:**
- `app/routers/` — MCP tool endpoints
- `app/models/`, `app/schemas/`, `app/services/` — Standard structure

**Environment:**
```
VAULT_MCP_URL=http://dso-vault-mcp:8090
AUTH_SERVICE_URL=http://auth-service:8001
```

---

### 6. Vault MCP Server — `:8090`
**Path:** `mcp-servers/vault-mcp-server/`  
**Type:** Docker container (official vault-mcp-server binary + Python inspector)  
**Responsibility:** HashiCorp Vault integration via MCP protocol

**Environment:**
```
VAULT_ADDR=http://host.containers.internal:8200
VAULT_TOKEN=${VAULT_TOKEN}
VAULT_NAMESPACE=${VAULT_NAMESPACE}
```

---

## Infrastructure

### PostgreSQL `:5432` (pooled via PgBouncer `:6432`)
**Container:** `dso-postgres`  
**Pool mode:** transaction, max 1000 connections  
**Init SQL:** `database/init/` (01-init.sql → 02-tables.sql → 03-seed.sql)

**All 20 tables:**

| Table | Owner Service |
|-------|--------------|
| users | Auth + User Control |
| sessions | Auth |
| access_tokens | Auth |
| roles | User Control |
| permissions | User Control |
| role_permissions | User Control |
| user_policies | User Control |
| tasks | Supervisor |
| task_steps | Supervisor |
| task_logs | Supervisor |
| task_resources | Supervisor |
| agents | Supervisor |
| mcp_servers | Supervisor |
| mcp_server_tools | Supervisor |
| jira_sprints | General Settings |
| jira_tasks | General Settings |
| general_settings | General Settings |
| admin_settings | General Settings |
| audit_logs | General Settings |
| notifications | General Settings |

### Redis `:6379`
- JWT blacklist (Auth)
- Session cache (Auth)
- RBAC permission cache (User Control, 5-min TTL)
- Task status / pub-sub (Supervisor)
- General pub/sub for real-time events

### RabbitMQ `:5672` (management `:15672`)
- **Publishers:** Supervisor Service (task events), User Control (RBAC changes)
- **Consumer:** General Settings Service → audit_logs + notifications
- VHost: `dso`

---

## Frontend

**Path:** `services/frontend/`  
**Tech:** React 18 + TypeScript + Vite 6 + Zustand + Axios  
**Dev port:** `:3000`

**Pages → Backend mapping:**

| Page | Service |
|------|---------|
| LoginPage | Auth :8001 |
| DashboardPage | General Settings :8003 |
| TaskQueuePage | Supervisor :8002 |
| TaskDetailPage | Supervisor :8002 |
| CreateTaskPage | Supervisor :8002 |
| ProcessMonitorPage | Supervisor :8002 |
| GeneralSettingsPage | General Settings :8003 |
| UserInfoPage | User Control :8004 |
| UserControlPage | User Control :8004 |
| RolePermissionPage | User Control :8004 |
| AgentsPage | Supervisor :8002 |
| MCPServersPage | Supervisor :8002 |

**API layer:** `services/frontend/src/services/`  
**Real-time:** `useTaskWebSocket.ts` (WS :8002), notification WS (:8003)

---

## External Integrations

| Integration | Service | Config |
|-------------|---------|--------|
| Jira | General Settings | JIRA_BASE_URL, JIRA_USER, JIRA_API_TOKEN, JIRA_PROJECT_KEY |
| HashiCorp Vault | MCP Service + Vault MCP | VAULT_ADDR, VAULT_TOKEN, VAULT_NAMESPACE |
| Terraform Enterprise | MCP (dso_terraform_server) | TFE credentials via Vault |
| QE / Test automation | MCP (dso_qe_server) | Configured via skills-md/qe-skills/ |

---

## Key Env Variables

```bash
# Auth
JWT_PRIVATE_KEY_PATH=./keys/private.pem
JWT_PUBLIC_KEY_PATH=./keys/public.pem
JWT_ALGORITHM=RS256
JWT_EXPIRY_MINUTES=15

# Service URLs (internal Docker network)
AUTH_SERVICE_URL=http://auth-service:8001
SUPERVISOR_SERVICE_URL=http://supervisor-service:8002
GENERAL_SETTINGS_URL=http://general-settings-service:8003
USER_CTRL_URL=http://user-control-service:8004
MCP_SERVICE_URL=http://mcp-service:8005

# Postgres
POSTGRES_DB=dso
POSTGRES_HOST=dso-pgbouncer
POSTGRES_PORT=6432

# Redis
REDIS_HOST=dso-redis
REDIS_PORT=6379

# RabbitMQ
RABBITMQ_HOST=dso-rabbitmq
RABBITMQ_VHOST=dso
```

---

## Development Commands

```bash
# Start full stack
docker compose up -d

# Start specific service
docker compose up -d auth-service

# View logs
docker compose logs -f auth-service

# Frontend dev server
cd services/frontend && npm run dev

# Generate RS256 keys
cd services/auth-service && ./generate_keys.sh

# Reset database
docker compose down -v && docker compose up -d
```

---

## Planning Documents

| File | Purpose |
|------|---------|
| `dso-microservice-plan.md` | Architecture blueprint, event flows, JWT design |
| `plans/frontend-backend-api-plan.md` | Frontend↔Backend integration strategy, phased plan |
| `database/dso-database-schema.md` | Full schema with all 20 tables, field types, constraints |
| `database/dso-erd.svg` | Entity relationship diagram |
| `README.md` | Project overview + setup |
| `README-QE.md` | QE skill documentation |

---

## Seed Credentials (dev only)

| Role | Username | Password |
|------|----------|----------|
| Super Admin | `admin` | `Admin@2026!` |
| Supervisor | `supervisor` | `Supervisor@2026!` |
| Operator | `operator` | `Operator@2026!` |
| Viewer | `viewer` | `Viewer@2026!` |

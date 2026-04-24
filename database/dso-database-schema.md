# DSO MCP Controller — Database Schema

> Derived from UI design: Login, Dashboard, Task Queue, Process Monitor,  
> Task Detail, Settings, User Info, Admin, Roles pages.  
> Engine: **PostgreSQL 15+**

---

## Domain Overview

| Domain | Tables | Description |
|--------|--------|-------------|
| Auth & Identity | `users`, `sessions`, `access_tokens` | Authentication, profiles, service tokens |
| RBAC | `roles`, `permissions`, `role_permissions`, `user_policies` | Role-based access control |
| Tasks | `tasks`, `task_steps`, `task_logs`, `task_resources` | Task lifecycle and execution |
| Infrastructure | `agents`, `mcp_servers`, `mcp_server_tools` | Agents and MCP connections |
| Jira Integration | `jira_tasks`, `jira_sprints` | Synced Jira data for dashboard |
| Configuration | `general_settings`, `admin_settings` | System-wide settings |
| System | `audit_logs`, `notifications` | Observability and alerts |

---

## Auth & Identity

### `users`
Primary user record. Source: Login, User Info, Admin User Control pages.

```sql
CREATE TABLE users (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_code       VARCHAR(25) UNIQUE NOT NULL,          -- USR-20250112-0041
  username        VARCHAR(50) UNIQUE NOT NULL,
  full_name       VARCHAR(100) NOT NULL,
  email           VARCHAR(150) UNIQUE NOT NULL,
  email_verified  BOOLEAN     DEFAULT FALSE,
  password_hash   VARCHAR(255) NOT NULL,
  role_id         UUID        REFERENCES roles(id) ON DELETE SET NULL,
  status          VARCHAR(20) DEFAULT 'pending'
                  CHECK (status IN ('active','blocked','pending','deactivated')),
  is_2fa_enabled  BOOLEAN     DEFAULT FALSE,
  timezone        VARCHAR(50) DEFAULT 'UTC',
  avatar_url      VARCHAR(500),
  member_since    DATE        DEFAULT CURRENT_DATE,
  last_login_at   TIMESTAMP,
  created_at      TIMESTAMP   DEFAULT NOW(),
  updated_at      TIMESTAMP   DEFAULT NOW(),
  created_by      UUID        REFERENCES users(id)
);

CREATE INDEX idx_users_email    ON users(email);
CREATE INDEX idx_users_role_id  ON users(role_id);
CREATE INDEX idx_users_status   ON users(status);
```

---

### `sessions`
Active login sessions. Source: Login page, Admin security settings.

```sql
CREATE TABLE sessions (
  id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash   VARCHAR(255) NOT NULL,
  ip_address   INET,
  user_agent   TEXT,
  expires_at   TIMESTAMP   NOT NULL,
  created_at   TIMESTAMP   DEFAULT NOW(),
  revoked_at   TIMESTAMP
);

CREATE INDEX idx_sessions_user_id    ON sessions(user_id);
CREATE INDEX idx_sessions_expires_at ON sessions(expires_at);
```

---

### `access_tokens`
Encrypted service credentials per user. Source: User Info page (GitLab, TFE, Atlassian, Jenkins, Vault tokens).

```sql
CREATE TABLE access_tokens (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  service         VARCHAR(20) NOT NULL
                  CHECK (service IN ('gitlab','tfe','atlassian','jenkins','vault')),
  token_encrypted BYTEA       NOT NULL,   -- AES-256 encrypted at rest
  token_hint      VARCHAR(30),            -- e.g. 'glpat-••••xxxx' for UI display
  is_active       BOOLEAN     DEFAULT TRUE,
  created_at      TIMESTAMP   DEFAULT NOW(),
  rotated_at      TIMESTAMP,
  last_used_at    TIMESTAMP,
  expires_at      TIMESTAMP,
  UNIQUE (user_id, service)
);

CREATE INDEX idx_access_tokens_user_id ON access_tokens(user_id);
```

---

## RBAC

### `roles`
User role definitions. Source: Roles page (Super Admin, Supervisor, Operator, Viewer).

```sql
CREATE TABLE roles (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name        VARCHAR(50) UNIQUE NOT NULL,
  description VARCHAR(200),
  color       VARCHAR(7),                 -- Hex color for UI badge e.g. '#EF4444'
  is_system   BOOLEAN     DEFAULT FALSE,  -- System roles cannot be deleted
  created_at  TIMESTAMP   DEFAULT NOW(),
  updated_at  TIMESTAMP   DEFAULT NOW(),
  created_by  UUID        REFERENCES users(id)
);

-- Seed data
INSERT INTO roles (name, description, color, is_system) VALUES
  ('Super Admin', 'Full system access',          '#EF4444', TRUE),
  ('Supervisor',  'Monitor and control tasks',   '#8B5CF6', TRUE),
  ('Operator',    'Execute and manage tasks',    '#F59E0B', TRUE),
  ('Viewer',      'Read-only access',            '#10B981', FALSE);
```

---

### `permissions`
All component × permission-type combinations. Source: Roles page permission matrix.

```sql
CREATE TABLE permissions (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  component       VARCHAR(30) NOT NULL
                  CHECK (component IN (
                    'dashboard','task_queue','process_monitor','agents',
                    'mcp_servers','general_settings','admin_settings',
                    'user_control','role_permission','analytics'
                  )),
  permission_type VARCHAR(10) NOT NULL
                  CHECK (permission_type IN (
                    'view','create','update','delete','execute','admin','grant'
                  )),
  UNIQUE (component, permission_type)
);
```

---

### `role_permissions`
Junction table: which permissions are granted to each role. Source: Roles page permission matrix checkboxes.

```sql
CREATE TABLE role_permissions (
  role_id       UUID      NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
  permission_id UUID      NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
  granted       BOOLEAN   DEFAULT FALSE,
  updated_at    TIMESTAMP DEFAULT NOW(),
  updated_by    UUID      REFERENCES users(id),
  PRIMARY KEY (role_id, permission_id)
);
```

---

### `user_policies`
Per-user security policy overrides. Source: Admin > User Control > Set Policy panel.

```sql
CREATE TABLE user_policies (
  id                   UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id              UUID        UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  password_policy      VARCHAR(10) DEFAULT 'standard'
                       CHECK (password_policy IN ('weak','standard','strong')),
  session_timeout_min  INT         DEFAULT 30,
  ip_whitelist         INET[],                -- Allowed IP ranges; NULL = unrestricted
  force_mfa_reset      BOOLEAN     DEFAULT FALSE,
  max_login_attempts   INT         DEFAULT 5,
  account_expiry_days  INT,                   -- NULL = no expiry
  updated_at           TIMESTAMP   DEFAULT NOW(),
  updated_by           UUID        REFERENCES users(id)
);
```

---

## Tasks

### `tasks`
Core task record. Source: Task Queue, Task Detail pages.

```sql
CREATE TABLE tasks (
  id                UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  task_code         VARCHAR(20) UNIQUE NOT NULL,  -- TASK-2847
  name              VARCHAR(200) NOT NULL,
  status            VARCHAR(15) DEFAULT 'queued'
                    CHECK (status IN ('queued','running','paused','completed','failed','cancelled')),
  priority          VARCHAR(10) DEFAULT 'medium'
                    CHECK (priority IN ('high','medium','low')),
  pipeline          VARCHAR(100),
  assigned_agent_id UUID        REFERENCES agents(id) ON DELETE SET NULL,
  created_by        UUID        REFERENCES users(id),
  tags              TEXT[],
  timeout_minutes   INT         DEFAULT 30,
  progress_pct      SMALLINT    DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
  created_at        TIMESTAMP   DEFAULT NOW(),
  started_at        TIMESTAMP,
  completed_at      TIMESTAMP,
  error_message     TEXT,
  metadata          JSONB
);

CREATE INDEX idx_tasks_status          ON tasks(status);
CREATE INDEX idx_tasks_assigned_agent  ON tasks(assigned_agent_id);
CREATE INDEX idx_tasks_created_by      ON tasks(created_by);
CREATE INDEX idx_tasks_created_at      ON tasks(created_at DESC);
```

---

### `task_steps`
Ordered execution steps inside a task. Source: Task Detail > Execution Steps timeline.

```sql
CREATE TABLE task_steps (
  id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  task_id       UUID        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  step_order    SMALLINT    NOT NULL,
  name          VARCHAR(200) NOT NULL,
  status        VARCHAR(10) DEFAULT 'pending'
                CHECK (status IN ('pending','running','completed','failed','skipped')),
  started_at    TIMESTAMP,
  completed_at  TIMESTAMP,
  duration_ms   INT,
  error_message TEXT,
  UNIQUE (task_id, step_order)
);

CREATE INDEX idx_task_steps_task_id ON task_steps(task_id);
```

---

### `task_logs`
Timestamped execution log entries. Source: Task Detail > Live Log panel.

```sql
CREATE TABLE task_logs (
  id        BIGSERIAL   PRIMARY KEY,
  task_id   UUID        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  step_id   UUID        REFERENCES task_steps(id) ON DELETE SET NULL,
  logged_at TIMESTAMP   DEFAULT NOW(),
  level     VARCHAR(5)  NOT NULL
            CHECK (level IN ('INFO','WARN','ERROR','STEP','LIVE','DEBUG')),
  message   TEXT        NOT NULL
);

CREATE INDEX idx_task_logs_task_id   ON task_logs(task_id);
CREATE INDEX idx_task_logs_logged_at ON task_logs(logged_at DESC);
```

---

### `task_resources`
Point-in-time resource snapshots during execution. Source: Task Detail > Resource Usage charts.

```sql
CREATE TABLE task_resources (
  id             BIGSERIAL    PRIMARY KEY,
  task_id        UUID         NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  recorded_at    TIMESTAMP    DEFAULT NOW(),
  cpu_pct        SMALLINT     CHECK (cpu_pct BETWEEN 0 AND 100),
  memory_pct     SMALLINT     CHECK (memory_pct BETWEEN 0 AND 100),
  disk_io_mbps   NUMERIC(8,2),
  network_mbps   NUMERIC(8,2)
);

CREATE INDEX idx_task_resources_task_id     ON task_resources(task_id);
CREATE INDEX idx_task_resources_recorded_at ON task_resources(recorded_at DESC);
```

---

## Infrastructure

### `agents`
AI agent workers that execute tasks. Source: Process Monitor, Task Detail pages.

```sql
CREATE TABLE agents (
  id                   UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name                 VARCHAR(50) UNIQUE NOT NULL,   -- Agent-01, Agent-02
  status               VARCHAR(10) DEFAULT 'offline'
                       CHECK (status IN ('online','offline','busy')),
  max_concurrent_tasks INT         DEFAULT 5,
  created_at           TIMESTAMP   DEFAULT NOW(),
  last_heartbeat_at    TIMESTAMP
);
```

---

### `mcp_servers`
MCP server connection registry. Source: Settings > MCP Servers page.

```sql
CREATE TABLE mcp_servers (
  id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name       VARCHAR(100) NOT NULL,
  url        VARCHAR(500) NOT NULL,
  host       VARCHAR(255),
  port       INT,
  status     VARCHAR(10) DEFAULT 'offline'
             CHECK (status IN ('online','offline','degraded')),
  is_locked  BOOLEAN     DEFAULT FALSE,  -- from Lock MCP setting
  created_at TIMESTAMP   DEFAULT NOW(),
  updated_at TIMESTAMP   DEFAULT NOW(),
  created_by UUID        REFERENCES users(id)
);
```

---

### `mcp_server_tools`
Tools exposed by each MCP server. Source: Settings > MCP Servers > Tools table (Name, Description, Input).

```sql
CREATE TABLE mcp_server_tools (
  id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  server_id    UUID        NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
  name         VARCHAR(100) NOT NULL,
  description  TEXT,
  input_schema JSONB,       -- JSON Schema for tool inputs
  is_enabled   BOOLEAN     DEFAULT TRUE,
  created_at   TIMESTAMP   DEFAULT NOW()
);

CREATE INDEX idx_mcp_tools_server_id ON mcp_server_tools(server_id);
```

---

## Jira Integration

### `jira_sprints`
Cached sprint data. Source: Dashboard > Sprint Overview card.

```sql
CREATE TABLE jira_sprints (
  id                     UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name                   VARCHAR(100) NOT NULL,   -- 'MCP Alpha Sprint 3'
  status                 VARCHAR(10) DEFAULT 'planned'
                         CHECK (status IN ('active','completed','planned')),
  start_date             DATE,
  end_date               DATE,
  total_story_points     INT         DEFAULT 0,
  completed_story_points INT         DEFAULT 0,
  synced_at              TIMESTAMP   DEFAULT NOW()
);
```

---

### `jira_tasks`
Cached Jira issue data. Source: Dashboard > My Jira Tasks panel.

```sql
CREATE TABLE jira_tasks (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  jira_key    VARCHAR(20) UNIQUE NOT NULL,  -- DSO-1042
  summary     VARCHAR(500) NOT NULL,
  priority    VARCHAR(10)
              CHECK (priority IN ('highest','high','medium','low','lowest')),
  status      VARCHAR(50),                  -- Raw Jira status label
  sprint_id   UUID        REFERENCES jira_sprints(id) ON DELETE SET NULL,
  assignee_id UUID        REFERENCES users(id) ON DELETE SET NULL,
  due_date    DATE,
  jira_url    VARCHAR(500),
  synced_at   TIMESTAMP   DEFAULT NOW()
);

CREATE INDEX idx_jira_tasks_assignee_id ON jira_tasks(assignee_id);
CREATE INDEX idx_jira_tasks_sprint_id   ON jira_tasks(sprint_id);
```

---

## Configuration

### `general_settings`
Key-value store for General Settings page. Source: Settings > General (Banner, Lock MCP, Monitor Resources).

```sql
CREATE TABLE general_settings (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  key         VARCHAR(100) UNIQUE NOT NULL,
  value       TEXT,
  value_type  VARCHAR(10) DEFAULT 'string'
              CHECK (value_type IN ('string','boolean','integer','json')),
  category    VARCHAR(50),   -- 'banner' | 'mcp' | 'monitoring'
  description VARCHAR(200),
  updated_at  TIMESTAMP   DEFAULT NOW(),
  updated_by  UUID        REFERENCES users(id)
);

-- Seed data
INSERT INTO general_settings (key, value, value_type, category, description) VALUES
  ('banner_enabled',      'false',   'boolean', 'banner',     'Show system-wide banner'),
  ('banner_message',      '',        'string',  'banner',     'Banner text content'),
  ('banner_type',         'info',    'string',  'banner',     'info | warning | error'),
  ('lock_mcp',            'false',   'boolean', 'mcp',        'Prevent MCP config changes'),
  ('monitor_resources',   'true',    'boolean', 'monitoring', 'Enable resource usage tracking'),
  ('resource_alert_cpu',  '90',      'integer', 'monitoring', 'CPU alert threshold %'),
  ('resource_alert_mem',  '85',      'integer', 'monitoring', 'Memory alert threshold %');
```

---

### `admin_settings`
Global admin configuration. Source: Settings > Admin (Task Execution, Security, Danger Zone).

```sql
CREATE TABLE admin_settings (
  id                       UUID      PRIMARY KEY DEFAULT gen_random_uuid(),
  -- Task Execution
  max_concurrent_tasks     INT       DEFAULT 10,
  task_timeout_default_min INT       DEFAULT 30,
  enable_task_retry        BOOLEAN   DEFAULT TRUE,
  max_retry_attempts       INT       DEFAULT 3,
  -- Security & Access
  global_session_timeout   INT       DEFAULT 60,   -- minutes
  enforce_2fa              BOOLEAN   DEFAULT FALSE,
  min_password_length      INT       DEFAULT 12,
  password_complexity      VARCHAR(10) DEFAULT 'standard'
                           CHECK (password_complexity IN ('weak','standard','strong')),
  allowed_ip_ranges        INET[],                 -- NULL = unrestricted
  -- Danger Zone
  maintenance_mode         BOOLEAN   DEFAULT FALSE,
  updated_at               TIMESTAMP DEFAULT NOW(),
  updated_by               UUID      REFERENCES users(id)
);
```

---

## System

### `audit_logs`
Immutable record of every user action. Source: Admin settings — "all access is monitored".

```sql
CREATE TABLE audit_logs (
  id            BIGSERIAL    PRIMARY KEY,
  user_id       UUID         REFERENCES users(id) ON DELETE SET NULL,
  action        VARCHAR(100) NOT NULL,   -- 'user.login' | 'task.created' | 'role.updated'
  resource_type VARCHAR(50),             -- 'user' | 'task' | 'role' | 'mcp_server'
  resource_id   UUID,
  old_value     JSONB,
  new_value     JSONB,
  ip_address    INET,
  user_agent    TEXT,
  created_at    TIMESTAMP    DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_user_id    ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_created_at ON audit_logs(created_at DESC);
CREATE INDEX idx_audit_logs_action     ON audit_logs(action);
```

---

### `notifications`
In-app notification bell items. Source: Dashboard header (bell icon with unread count).

```sql
CREATE TABLE notifications (
  id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  type       VARCHAR(50),               -- 'task_failed' | 'token_expiring' | 'login_alert'
  title      VARCHAR(200),
  message    TEXT,
  is_read    BOOLEAN     DEFAULT FALSE,
  created_at TIMESTAMP   DEFAULT NOW(),
  read_at    TIMESTAMP
);

CREATE INDEX idx_notifications_user_id ON notifications(user_id);
CREATE INDEX idx_notifications_is_read ON notifications(user_id, is_read);
```

---

## Entity Relationships (summary)

```
users ──────────────── role_id ──► roles
users ──────────────── 1:1 ──────► user_policies
users ──────────────── 1:N ──────► access_tokens
users ──────────────── 1:N ──────► sessions
users ──────────────── 1:N ──────► tasks (created_by)
users ──────────────── 1:N ──────► notifications
users ──────────────── 1:N ──────► audit_logs
users ──────────────── 1:N ──────► jira_tasks (assignee)

roles ──────────────── 1:N ──────► role_permissions
permissions ─────────── 1:N ──────► role_permissions

agents ─────────────── 1:N ──────► tasks (assigned_agent_id)

tasks ──────────────── 1:N ──────► task_steps
tasks ──────────────── 1:N ──────► task_logs
tasks ──────────────── 1:N ──────► task_resources
task_steps ─────────── 1:N ──────► task_logs (step_id)

mcp_servers ─────────── 1:N ──────► mcp_server_tools

jira_sprints ─────────── 1:N ──────► jira_tasks
```

---

## Table Count

| Domain | Count |
|--------|-------|
| Auth & Identity | 3 |
| RBAC | 4 |
| Tasks | 4 |
| Infrastructure | 3 |
| Jira Integration | 2 |
| Configuration | 2 |
| System | 2 |
| **Total** | **20 tables** |

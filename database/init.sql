-- ================================================================
-- init.sql — Full DSO database bootstrap
-- Order: extensions → schemas → users/grants → tables → seed data
-- ================================================================

-- ── Extensions ───────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- ── Schemas ──────────────────────────────────────────────────────
CREATE SCHEMA IF NOT EXISTS auth;
CREATE SCHEMA IF NOT EXISTS rbac;
CREATE SCHEMA IF NOT EXISTS tasks;
CREATE SCHEMA IF NOT EXISTS mcp;
CREATE SCHEMA IF NOT EXISTS jira;
CREATE SCHEMA IF NOT EXISTS config;
CREATE SCHEMA IF NOT EXISTS audit;

-- ── Per-service DB users & grants ────────────────────────────────

-- Auth Service
CREATE USER svc_auth WITH PASSWORD 'auth_svc_2026';
GRANT USAGE  ON SCHEMA auth  TO svc_auth;
GRANT USAGE  ON SCHEMA rbac  TO svc_auth;
GRANT USAGE  ON SCHEMA audit TO svc_auth;
GRANT ALL    ON ALL TABLES IN SCHEMA auth  TO svc_auth;
GRANT ALL    ON ALL TABLES IN SCHEMA audit TO svc_auth;
GRANT SELECT ON ALL TABLES IN SCHEMA rbac  TO svc_auth;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth  GRANT ALL    ON TABLES TO svc_auth;
ALTER DEFAULT PRIVILEGES IN SCHEMA rbac  GRANT SELECT ON TABLES TO svc_auth;

-- UserControl Service
CREATE USER svc_user WITH PASSWORD 'user_svc_2026';
GRANT USAGE ON SCHEMA rbac TO svc_user;
GRANT USAGE ON SCHEMA auth TO svc_user;
GRANT ALL   ON ALL TABLES IN SCHEMA rbac TO svc_user;
GRANT ALL   ON ALL TABLES IN SCHEMA auth TO svc_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA rbac GRANT ALL ON TABLES TO svc_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth GRANT ALL ON TABLES TO svc_user;

-- TaskControl Service
CREATE USER svc_task WITH PASSWORD 'task_svc_2026';
GRANT USAGE  ON SCHEMA tasks TO svc_task;
GRANT USAGE  ON SCHEMA rbac  TO svc_task;
GRANT ALL    ON ALL TABLES IN SCHEMA tasks TO svc_task;
GRANT SELECT ON ALL TABLES IN SCHEMA rbac  TO svc_task;
ALTER DEFAULT PRIVILEGES IN SCHEMA tasks GRANT ALL    ON TABLES TO svc_task;
ALTER DEFAULT PRIVILEGES IN SCHEMA rbac  GRANT SELECT ON TABLES TO svc_task;

-- Supervisor Service
CREATE USER svc_supervisor WITH PASSWORD 'supervisor_svc_2026';
GRANT USAGE  ON SCHEMA tasks TO svc_supervisor;
GRANT USAGE  ON SCHEMA mcp   TO svc_supervisor;
GRANT USAGE  ON SCHEMA auth  TO svc_supervisor;
GRANT ALL    ON ALL TABLES IN SCHEMA tasks TO svc_supervisor;
GRANT ALL    ON ALL TABLES IN SCHEMA mcp   TO svc_supervisor;
GRANT SELECT ON ALL TABLES IN SCHEMA auth  TO svc_supervisor;
ALTER DEFAULT PRIVILEGES IN SCHEMA tasks GRANT ALL    ON TABLES TO svc_supervisor;
ALTER DEFAULT PRIVILEGES IN SCHEMA mcp   GRANT ALL    ON TABLES TO svc_supervisor;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth  GRANT SELECT ON TABLES TO svc_supervisor;

-- MCP Service
CREATE USER svc_mcp WITH PASSWORD 'mcp_svc_2026';
GRANT USAGE  ON SCHEMA mcp    TO svc_mcp;
GRANT USAGE  ON SCHEMA config TO svc_mcp;
GRANT USAGE  ON SCHEMA auth   TO svc_mcp;
GRANT ALL    ON ALL TABLES IN SCHEMA mcp    TO svc_mcp;
GRANT SELECT ON ALL TABLES IN SCHEMA config TO svc_mcp;
GRANT SELECT ON auth.users                  TO svc_mcp;
ALTER DEFAULT PRIVILEGES IN SCHEMA mcp    GRANT ALL    ON TABLES TO svc_mcp;
ALTER DEFAULT PRIVILEGES IN SCHEMA config GRANT SELECT ON TABLES TO svc_mcp;

-- GeneralControl Service
CREATE USER svc_general WITH PASSWORD 'general_svc_2026';
GRANT USAGE  ON SCHEMA config TO svc_general;
GRANT USAGE  ON SCHEMA audit  TO svc_general;
GRANT USAGE  ON SCHEMA jira   TO svc_general;
GRANT USAGE  ON SCHEMA auth   TO svc_general;
GRANT USAGE  ON SCHEMA tasks  TO svc_general;
GRANT ALL    ON ALL TABLES IN SCHEMA config TO svc_general;
GRANT ALL    ON ALL TABLES IN SCHEMA audit  TO svc_general;
GRANT ALL    ON ALL TABLES IN SCHEMA jira   TO svc_general;
GRANT SELECT ON ALL TABLES IN SCHEMA auth   TO svc_general;
GRANT SELECT ON ALL TABLES IN SCHEMA tasks  TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA config GRANT ALL    ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA audit  GRANT ALL    ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA jira   GRANT ALL    ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth   GRANT SELECT ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA tasks  GRANT SELECT ON TABLES TO svc_general;
GRANT INSERT, UPDATE, DELETE ON auth.access_tokens TO svc_general;

-- ── Tables ───────────────────────────────────────────────────────

-- RBAC (before auth.users — FK resolved below)
CREATE TABLE rbac.roles (
  id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  name        VARCHAR(50)  UNIQUE NOT NULL,
  description VARCHAR(200),
  color       VARCHAR(7),
  is_system   BOOLEAN      DEFAULT FALSE,
  created_at  TIMESTAMP    DEFAULT NOW(),
  updated_at  TIMESTAMP    DEFAULT NOW(),
  created_by  UUID         -- FK to auth.users added after
);

CREATE TABLE rbac.permissions (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  component       VARCHAR(30) NOT NULL
                  CHECK (component IN (
                    'dashboard','task_queue','resource_monitor','agents',
                    'mcp_servers','general_settings','admin_settings',
                    'user_control','role_permission','analytics','notifications'
                  )),
  permission_type VARCHAR(10) NOT NULL
                  CHECK (permission_type IN (
                    'view','create','update','delete','execute','admin','grant'
                  )),
  UNIQUE (component, permission_type)
);

-- Auth & Identity
CREATE TABLE auth.users (
  id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  user_code       VARCHAR(25)  UNIQUE NOT NULL,
  username        VARCHAR(50)  UNIQUE NOT NULL,
  full_name       VARCHAR(100) NOT NULL,
  email           VARCHAR(150) UNIQUE NOT NULL,
  email_verified  BOOLEAN      DEFAULT FALSE,
  password_hash   VARCHAR(255) NOT NULL,
  role_id         UUID         REFERENCES rbac.roles(id) ON DELETE SET NULL,
  status          VARCHAR(20)  DEFAULT 'pending'
                  CHECK (status IN ('active','blocked','pending','deactivated')),
  is_2fa_enabled  BOOLEAN      DEFAULT FALSE,
  totp_secret     VARCHAR(64),
  timezone        VARCHAR(50)  DEFAULT 'UTC',
  avatar_url      VARCHAR(500),
  member_since    DATE         DEFAULT CURRENT_DATE,
  last_login_at   TIMESTAMP,
  created_at      TIMESTAMP    DEFAULT NOW(),
  updated_at      TIMESTAMP    DEFAULT NOW(),
  created_by      UUID         REFERENCES auth.users(id) ON DELETE SET NULL
);

CREATE INDEX idx_users_email   ON auth.users(email);
CREATE INDEX idx_users_role_id ON auth.users(role_id);
CREATE INDEX idx_users_status  ON auth.users(status);

-- Resolve circular FK: roles.created_by → auth.users
ALTER TABLE rbac.roles
  ADD CONSTRAINT fk_roles_created_by
  FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

CREATE TABLE auth.sessions (
  id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID         NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  token_hash  VARCHAR(255) NOT NULL,
  ip_address  VARCHAR(45),
  user_agent  TEXT,
  expires_at  TIMESTAMP    NOT NULL,
  created_at  TIMESTAMP    DEFAULT NOW(),
  revoked_at  TIMESTAMP
);

CREATE INDEX idx_sessions_user_id    ON auth.sessions(user_id);
CREATE INDEX idx_sessions_expires_at ON auth.sessions(expires_at);

CREATE TABLE auth.access_tokens (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         UUID        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  service         VARCHAR(20) NOT NULL
                  CHECK (service IN ('Gitlab','TFE','Atlassian','Jenkins','Vault')),
  token_encrypted BYTEA       NOT NULL,
  token_hint      VARCHAR(30),
  is_active       BOOLEAN     DEFAULT TRUE,
  created_at      TIMESTAMP   DEFAULT NOW(),
  rotated_at      TIMESTAMP,
  last_used_at    TIMESTAMP,
  expires_at      TIMESTAMP,
  UNIQUE (user_id, service)
);

CREATE INDEX idx_access_tokens_user_id ON auth.access_tokens(user_id);

-- RBAC (continued)
CREATE TABLE rbac.role_permissions (
  role_id       UUID      NOT NULL REFERENCES rbac.roles(id) ON DELETE CASCADE,
  permission_id UUID      NOT NULL REFERENCES rbac.permissions(id) ON DELETE CASCADE,
  granted       BOOLEAN   DEFAULT FALSE,
  updated_at    TIMESTAMP DEFAULT NOW(),
  updated_by    UUID      REFERENCES auth.users(id) ON DELETE SET NULL,
  PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE rbac.user_policies (
  id                   UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id              UUID        UNIQUE NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  password_policy      VARCHAR(10) DEFAULT 'standard'
                       CHECK (password_policy IN ('weak','standard','strong')),
  session_timeout_min  INT         DEFAULT 30,
  ip_whitelist         TEXT[],
  force_mfa_reset      BOOLEAN     DEFAULT FALSE,
  max_login_attempts   INT         DEFAULT 5,
  account_expiry_days  INT,
  updated_at           TIMESTAMP   DEFAULT NOW(),
  updated_by           UUID        REFERENCES auth.users(id) ON DELETE SET NULL
);

-- Tasks
CREATE TABLE tasks.tasks (
  id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  task_code       VARCHAR(20)  UNIQUE NOT NULL,
  name            VARCHAR(200) NOT NULL,
  description     TEXT,
  status          VARCHAR(15)  DEFAULT 'queued'
                  CHECK (status IN ('queued','running','paused','completed','failed','cancelled')),
  priority        VARCHAR(10)  DEFAULT 'medium'
                  CHECK (priority IN ('high','medium','low')),
  pipeline        VARCHAR(100),
  created_by      UUID,
  tags            TEXT[],
  labels          JSONB,
  timeout_minutes INT          DEFAULT 30,
  progress_pct    SMALLINT     DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
  created_at      TIMESTAMPTZ  DEFAULT NOW(),
  started_at      TIMESTAMPTZ,
  completed_at    TIMESTAMPTZ,
  error_message   TEXT,
  subagent        VARCHAR(100),
  metadata        JSONB
);

CREATE INDEX idx_tasks_status     ON tasks.tasks(status);
CREATE INDEX idx_tasks_created_by ON tasks.tasks(created_by);
CREATE INDEX idx_tasks_created_at ON tasks.tasks(created_at DESC);

CREATE TABLE tasks.task_steps (
  id            UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  task_id       UUID         NOT NULL REFERENCES tasks.tasks(id) ON DELETE CASCADE,
  step_order    SMALLINT     NOT NULL,
  name          VARCHAR(200) NOT NULL,
  status        VARCHAR(10)  DEFAULT 'pending'
                CHECK (status IN ('pending','running','completed','failed','skipped')),
  started_at    TIMESTAMPTZ,
  completed_at  TIMESTAMPTZ,
  duration_ms   INT,
  error_message TEXT,
  UNIQUE (task_id, step_order)
);

CREATE INDEX idx_task_steps_task_id ON tasks.task_steps(task_id);

CREATE TABLE tasks.task_logs (
  id        BIGSERIAL   PRIMARY KEY,
  task_id   UUID        NOT NULL REFERENCES tasks.tasks(id) ON DELETE CASCADE,
  step_id   UUID        REFERENCES tasks.task_steps(id) ON DELETE SET NULL,
  logged_at TIMESTAMPTZ DEFAULT NOW(),
  level     VARCHAR(5)  NOT NULL
            CHECK (level IN ('INFO','WARN','ERROR','STEP','LIVE','DEBUG')),
  message   TEXT        NOT NULL
);

CREATE INDEX idx_task_logs_task_id   ON tasks.task_logs(task_id);
CREATE INDEX idx_task_logs_logged_at ON tasks.task_logs(logged_at DESC);

-- MCP
CREATE TABLE mcp.mcp_servers (
  id         UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  name       VARCHAR(100) NOT NULL,
  url        VARCHAR(500) NOT NULL,
  host       VARCHAR(255),
  port       INT,
  status     VARCHAR(10)  DEFAULT 'offline'
             CHECK (status IN ('online','offline','degraded')),
  is_locked  BOOLEAN      DEFAULT FALSE,
  created_at TIMESTAMP    DEFAULT NOW(),
  updated_at TIMESTAMP    DEFAULT NOW(),
  created_by UUID         REFERENCES auth.users(id) ON DELETE SET NULL
);

CREATE TABLE mcp.mcp_server_tools (
  id           UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  server_id    UUID         NOT NULL REFERENCES mcp.mcp_servers(id) ON DELETE CASCADE,
  name         VARCHAR(100) NOT NULL,
  description  TEXT,
  input_schema JSONB,
  is_enabled   BOOLEAN      DEFAULT TRUE,
  created_at   TIMESTAMP    DEFAULT NOW()
);

CREATE INDEX idx_mcp_tools_server_id ON mcp.mcp_server_tools(server_id);

-- Jira
CREATE TABLE jira.jira_sprints (
  id                     UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  name                   VARCHAR(100) NOT NULL,
  status                 VARCHAR(10)  DEFAULT 'planned'
                         CHECK (status IN ('active','completed','planned')),
  start_date             DATE,
  end_date               DATE,
  total_story_points     INT          DEFAULT 0,
  completed_story_points INT          DEFAULT 0,
  synced_at              TIMESTAMP    DEFAULT NOW()
);

CREATE TABLE jira.jira_tasks (
  id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  jira_key    VARCHAR(20)  UNIQUE NOT NULL,
  summary     VARCHAR(500) NOT NULL,
  priority    VARCHAR(10)
              CHECK (priority IN ('highest','high','medium','low','lowest')),
  status      VARCHAR(50),
  sprint_id   UUID         REFERENCES jira.jira_sprints(id) ON DELETE SET NULL,
  assignee_id UUID         REFERENCES auth.users(id) ON DELETE SET NULL,
  due_date    DATE,
  jira_url    VARCHAR(500),
  synced_at   TIMESTAMP    DEFAULT NOW()
);

CREATE INDEX idx_jira_tasks_assignee_id ON jira.jira_tasks(assignee_id);
CREATE INDEX idx_jira_tasks_sprint_id   ON jira.jira_tasks(sprint_id);

-- Config
CREATE TABLE config.general_settings (
  id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  key         VARCHAR(100) UNIQUE NOT NULL,
  value       TEXT,
  value_type  VARCHAR(10)  DEFAULT 'string'
              CHECK (value_type IN ('string','boolean','integer','json')),
  category    VARCHAR(50),
  description VARCHAR(200),
  updated_at  TIMESTAMP    DEFAULT NOW(),
  updated_by  UUID         REFERENCES auth.users(id) ON DELETE SET NULL
);

CREATE TABLE config.admin_settings (
  id                       UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  max_concurrent_tasks     INT         DEFAULT 10,
  task_timeout_default_min INT         DEFAULT 30,
  enable_task_retry        BOOLEAN     DEFAULT TRUE,
  max_retry_attempts       INT         DEFAULT 3,
  global_session_timeout   INT         DEFAULT 60,
  enforce_2fa              BOOLEAN     DEFAULT FALSE,
  min_password_length      INT         DEFAULT 12,
  password_complexity      VARCHAR(10) DEFAULT 'standard'
                           CHECK (password_complexity IN ('weak','standard','strong')),
  allowed_ip_ranges        TEXT[],
  maintenance_mode         BOOLEAN     DEFAULT FALSE,
  updated_at               TIMESTAMP   DEFAULT NOW(),
  updated_by               UUID        REFERENCES auth.users(id) ON DELETE SET NULL
);

-- Resource monitoring time-series
CREATE TYPE config.target_kind AS ENUM ('service', 'infra', 'subagent');

CREATE TABLE config.resource_metrics (
  id           BIGSERIAL    PRIMARY KEY,
  ts           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
  target_kind  config.target_kind NOT NULL,
  target_name  VARCHAR(120) NOT NULL,
  cpu_pct      REAL         NOT NULL,
  mem_pct      REAL         NOT NULL,
  mem_bytes    BIGINT,
  net_in       BIGINT,
  net_out      BIGINT
);
CREATE INDEX idx_resource_metrics_ts_target ON config.resource_metrics (ts DESC, target_name);
CREATE INDEX idx_resource_metrics_kind_ts   ON config.resource_metrics (target_kind, ts DESC);

-- Audit & Notifications
CREATE TABLE audit.audit_logs (
  id            BIGSERIAL    PRIMARY KEY,
  user_id       UUID         REFERENCES auth.users(id) ON DELETE SET NULL,
  action        VARCHAR(100) NOT NULL,
  resource_type VARCHAR(50),
  resource_id   UUID,
  old_value     JSONB,
  new_value     JSONB,
  ip_address    VARCHAR(45),
  user_agent    TEXT,
  created_at    TIMESTAMP    DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_user_id    ON audit.audit_logs(user_id);
CREATE INDEX idx_audit_logs_created_at ON audit.audit_logs(created_at DESC);
CREATE INDEX idx_audit_logs_action     ON audit.audit_logs(action);

CREATE TABLE audit.notifications (
  id         UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID         NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  type       VARCHAR(50),
  title      VARCHAR(200),
  message    TEXT,
  is_read    BOOLEAN      DEFAULT FALSE,
  created_at TIMESTAMP    DEFAULT NOW(),
  read_at    TIMESTAMP
);

CREATE INDEX idx_notifications_user_id ON audit.notifications(user_id);
CREATE INDEX idx_notifications_is_read ON audit.notifications(user_id, is_read);

-- ── Seed data ─────────────────────────────────────────────────────

-- Roles
INSERT INTO rbac.roles (name, description, color, is_system) VALUES
  ('Super Admin', 'Full system access — can manage all settings, users, and services', '#EF4444', TRUE),
  ('Supervisor',  'Monitor and control tasks — full task/agent visibility',             '#8B5CF6', TRUE),
  ('Operator',    'Execute and manage tasks — create/run tasks, no admin access',       '#F59E0B', TRUE),
  ('Viewer',      'Read-only access to dashboard and task queue',                       '#10B981', FALSE);

-- Permissions matrix
INSERT INTO rbac.permissions (component, permission_type) VALUES
  ('dashboard',        'view'),
  ('task_queue',       'view'),   ('task_queue',       'create'), ('task_queue',       'update'),
  ('task_queue',       'delete'), ('task_queue',       'execute'),
  ('resource_monitor', 'view'),
  ('mcp_servers',      'view'),   ('mcp_servers',      'create'), ('mcp_servers',      'update'),
  ('mcp_servers',      'delete'),
  ('general_settings', 'view'),   ('general_settings', 'update'),
  ('admin_settings',   'view'),   ('admin_settings',   'update'), ('admin_settings',   'admin'),
  ('user_control',     'view'),   ('user_control',     'update'), ('user_control',     'admin'),
  ('role_permission',  'view'),   ('role_permission',  'update'), ('role_permission',  'grant'),
  ('analytics',        'view'),
  ('notifications',    'view');

-- Super Admin: all permissions
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT (SELECT id FROM rbac.roles WHERE name = 'Super Admin'), id, TRUE
FROM rbac.permissions;

-- Supervisor: view all + full task control
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT (SELECT id FROM rbac.roles WHERE name = 'Supervisor'), id, TRUE
FROM rbac.permissions
WHERE component IN ('dashboard','task_queue','resource_monitor','mcp_servers','general_settings','analytics')
   OR (component = 'user_control' AND permission_type = 'view');

-- Operator: task execute + view
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT (SELECT id FROM rbac.roles WHERE name = 'Operator'), id, TRUE
FROM rbac.permissions
WHERE (component = 'task_queue' AND permission_type IN ('view','create','execute'))
   OR (component IN ('dashboard','resource_monitor') AND permission_type = 'view');

-- Viewer: view only
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT (SELECT id FROM rbac.roles WHERE name = 'Viewer'), id, TRUE
FROM rbac.permissions
WHERE permission_type = 'view'
  AND component IN ('dashboard','task_queue');

-- Default admin user (login: admin / password)
INSERT INTO auth.users (
  user_code, username, full_name, email, email_verified,
  password_hash, role_id, status, is_2fa_enabled, timezone
) VALUES (
  'USR-20260419-0001',
  'admin',
  'Administrator',
  'admin@dso.local',
  TRUE,
  crypt('password', gen_salt('bf', 12)),
  (SELECT id FROM rbac.roles WHERE name = 'Super Admin'),
  'active',
  FALSE,
  'UTC'
);

INSERT INTO rbac.user_policies (user_id, password_policy, session_timeout_min, max_login_attempts)
VALUES (
  (SELECT id FROM auth.users WHERE username = 'admin'),
  'standard', 60, 5
);

-- General settings
INSERT INTO config.general_settings (key, value, value_type, category, description) VALUES
  ('banner_enabled',     'false', 'boolean', 'banner',     'Show system-wide banner'),
  ('banner_message',     '',      'string',  'banner',     'Banner text content'),
  ('banner_type',        'info',  'string',  'banner',     'info | warning | error'),
  ('lock_mcp',           'false', 'boolean', 'mcp',        'Prevent MCP config changes'),
  ('monitor_resources',  'true',  'boolean', 'monitoring', 'Enable resource usage tracking'),
  ('resource_alert_cpu', '90',    'integer', 'monitoring', 'CPU alert threshold %'),
  ('resource_alert_mem', '85',    'integer', 'monitoring', 'Memory alert threshold %');

-- Admin settings (single row)
INSERT INTO config.admin_settings DEFAULT VALUES;

-- ================================================================
-- 02-tables.sql  —  All 20 tables
-- ================================================================

-- ── RBAC (must be created before auth.users due to FK) ──────────

CREATE TABLE rbac.roles (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name        VARCHAR(50) UNIQUE NOT NULL,
  description VARCHAR(200),
  color       VARCHAR(7),
  is_system   BOOLEAN     DEFAULT FALSE,
  created_at  TIMESTAMP   DEFAULT NOW(),
  updated_at  TIMESTAMP   DEFAULT NOW(),
  created_by  UUID        -- FK to auth.users added after that table is created
);

CREATE TABLE rbac.permissions (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  component       VARCHAR(30) NOT NULL
                  CHECK (component IN (
                    'dashboard','task_queue','process_monitor','agents',
                    'mcp_servers','general_settings','admin_settings',
                    'user_control','role_permission','analytics','notifications'
                  )),
  permission_type VARCHAR(10) NOT NULL
                  CHECK (permission_type IN (
                    'view','create','update','delete','execute','admin','grant'
                  )),
  UNIQUE (component, permission_type)
);

-- ── Auth & Identity ──────────────────────────────────────────────

CREATE TABLE auth.users (
  id              UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_code       VARCHAR(25) UNIQUE NOT NULL,
  username        VARCHAR(50) UNIQUE NOT NULL,
  full_name       VARCHAR(100) NOT NULL,
  email           VARCHAR(150) UNIQUE NOT NULL,
  email_verified  BOOLEAN     DEFAULT FALSE,
  password_hash   VARCHAR(255) NOT NULL,
  role_id         UUID        REFERENCES rbac.roles(id) ON DELETE SET NULL,
  status          VARCHAR(20) DEFAULT 'pending'
                  CHECK (status IN ('active','blocked','pending','deactivated')),
  is_2fa_enabled  BOOLEAN     DEFAULT FALSE,
  totp_secret     VARCHAR(64),
  timezone        VARCHAR(50) DEFAULT 'UTC',
  avatar_url      VARCHAR(500),
  member_since    DATE        DEFAULT CURRENT_DATE,
  last_login_at   TIMESTAMP,
  created_at      TIMESTAMP   DEFAULT NOW(),
  updated_at      TIMESTAMP   DEFAULT NOW(),
  created_by      UUID        REFERENCES auth.users(id) ON DELETE SET NULL
);

CREATE INDEX idx_users_email   ON auth.users(email);
CREATE INDEX idx_users_role_id ON auth.users(role_id);
CREATE INDEX idx_users_status  ON auth.users(status);

-- Now add the FK from roles back to users (circular resolved)
ALTER TABLE rbac.roles
  ADD CONSTRAINT fk_roles_created_by
  FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

CREATE TABLE auth.sessions (
  id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      UUID        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  token_hash   VARCHAR(255) NOT NULL,
  ip_address   VARCHAR(45),
  user_agent   TEXT,
  expires_at   TIMESTAMP   NOT NULL,
  created_at   TIMESTAMP   DEFAULT NOW(),
  revoked_at   TIMESTAMP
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

-- ── RBAC (continued) ─────────────────────────────────────────────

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

-- ── Infrastructure (agents before tasks FK) ──────────────────────

CREATE TABLE tasks.agents (
  id                   UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name                 VARCHAR(50) UNIQUE NOT NULL,
  status               VARCHAR(10) DEFAULT 'offline'
                       CHECK (status IN ('online','offline','busy')),
  max_concurrent_tasks INT         DEFAULT 5,
  created_at           TIMESTAMP   DEFAULT NOW(),
  last_heartbeat_at    TIMESTAMP
);

-- ── Tasks ────────────────────────────────────────────────────────

CREATE TABLE tasks.tasks (
  id                UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  task_code         VARCHAR(20) UNIQUE NOT NULL,
  name              VARCHAR(200) NOT NULL,
  description       TEXT,
  status            VARCHAR(15) DEFAULT 'queued'
                    CHECK (status IN ('queued','running','paused','completed','failed','cancelled')),
  priority          VARCHAR(10) DEFAULT 'medium'
                    CHECK (priority IN ('high','medium','low')),
  pipeline          VARCHAR(100),
  assigned_agent_id UUID        REFERENCES tasks.agents(id) ON DELETE SET NULL,
  created_by        UUID        REFERENCES auth.users(id) ON DELETE SET NULL,
  tags              TEXT[],
  labels            JSONB,
  timeout_minutes   INT         DEFAULT 30,
  progress_pct      SMALLINT    DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
  created_at        TIMESTAMP   DEFAULT NOW(),
  started_at        TIMESTAMP,
  completed_at      TIMESTAMP,
  error_message     TEXT,
  metadata          JSONB
);

CREATE INDEX idx_tasks_status         ON tasks.tasks(status);
CREATE INDEX idx_tasks_assigned_agent ON tasks.tasks(assigned_agent_id);
CREATE INDEX idx_tasks_created_by     ON tasks.tasks(created_by);
CREATE INDEX idx_tasks_created_at     ON tasks.tasks(created_at DESC);

CREATE TABLE tasks.task_steps (
  id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  task_id       UUID        NOT NULL REFERENCES tasks.tasks(id) ON DELETE CASCADE,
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

CREATE INDEX idx_task_steps_task_id ON tasks.task_steps(task_id);

CREATE TABLE tasks.task_logs (
  id        BIGSERIAL   PRIMARY KEY,
  task_id   UUID        NOT NULL REFERENCES tasks.tasks(id) ON DELETE CASCADE,
  step_id   UUID        REFERENCES tasks.task_steps(id) ON DELETE SET NULL,
  logged_at TIMESTAMP   DEFAULT NOW(),
  level     VARCHAR(5)  NOT NULL
            CHECK (level IN ('INFO','WARN','ERROR','STEP','LIVE','DEBUG')),
  message   TEXT        NOT NULL
);

CREATE INDEX idx_task_logs_task_id   ON tasks.task_logs(task_id);
CREATE INDEX idx_task_logs_logged_at ON tasks.task_logs(logged_at DESC);

CREATE TABLE tasks.task_resources (
  id           BIGSERIAL    PRIMARY KEY,
  task_id      UUID         NOT NULL REFERENCES tasks.tasks(id) ON DELETE CASCADE,
  recorded_at  TIMESTAMP    DEFAULT NOW(),
  cpu_pct      SMALLINT     CHECK (cpu_pct BETWEEN 0 AND 100),
  memory_pct   SMALLINT     CHECK (memory_pct BETWEEN 0 AND 100),
  disk_io_mbps NUMERIC(8,2),
  network_mbps NUMERIC(8,2)
);

CREATE INDEX idx_task_resources_task_id     ON tasks.task_resources(task_id);
CREATE INDEX idx_task_resources_recorded_at ON tasks.task_resources(recorded_at DESC);

-- ── MCP ──────────────────────────────────────────────────────────

CREATE TABLE mcp.mcp_servers (
  id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name       VARCHAR(100) NOT NULL,
  url        VARCHAR(500) NOT NULL,
  host       VARCHAR(255),
  port       INT,
  status     VARCHAR(10) DEFAULT 'offline'
             CHECK (status IN ('online','offline','degraded')),
  is_locked  BOOLEAN     DEFAULT FALSE,
  created_at TIMESTAMP   DEFAULT NOW(),
  updated_at TIMESTAMP   DEFAULT NOW(),
  created_by UUID        REFERENCES auth.users(id) ON DELETE SET NULL
);

CREATE TABLE mcp.mcp_server_tools (
  id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  server_id    UUID        NOT NULL REFERENCES mcp.mcp_servers(id) ON DELETE CASCADE,
  name         VARCHAR(100) NOT NULL,
  description  TEXT,
  input_schema JSONB,
  is_enabled   BOOLEAN     DEFAULT TRUE,
  created_at   TIMESTAMP   DEFAULT NOW()
);

CREATE INDEX idx_mcp_tools_server_id ON mcp.mcp_server_tools(server_id);

-- ── Jira ─────────────────────────────────────────────────────────

CREATE TABLE jira.jira_sprints (
  id                     UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  name                   VARCHAR(100) NOT NULL,
  status                 VARCHAR(10) DEFAULT 'planned'
                         CHECK (status IN ('active','completed','planned')),
  start_date             DATE,
  end_date               DATE,
  total_story_points     INT         DEFAULT 0,
  completed_story_points INT         DEFAULT 0,
  synced_at              TIMESTAMP   DEFAULT NOW()
);

CREATE TABLE jira.jira_tasks (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  jira_key    VARCHAR(20) UNIQUE NOT NULL,
  summary     VARCHAR(500) NOT NULL,
  priority    VARCHAR(10)
              CHECK (priority IN ('highest','high','medium','low','lowest')),
  status      VARCHAR(50),
  sprint_id   UUID        REFERENCES jira.jira_sprints(id) ON DELETE SET NULL,
  assignee_id UUID        REFERENCES auth.users(id) ON DELETE SET NULL,
  due_date    DATE,
  jira_url    VARCHAR(500),
  synced_at   TIMESTAMP   DEFAULT NOW()
);

CREATE INDEX idx_jira_tasks_assignee_id ON jira.jira_tasks(assignee_id);
CREATE INDEX idx_jira_tasks_sprint_id   ON jira.jira_tasks(sprint_id);

-- ── Config ───────────────────────────────────────────────────────

CREATE TABLE config.general_settings (
  id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  key         VARCHAR(100) UNIQUE NOT NULL,
  value       TEXT,
  value_type  VARCHAR(10) DEFAULT 'string'
              CHECK (value_type IN ('string','boolean','integer','json')),
  category    VARCHAR(50),
  description VARCHAR(200),
  updated_at  TIMESTAMP   DEFAULT NOW(),
  updated_by  UUID        REFERENCES auth.users(id) ON DELETE SET NULL
);

CREATE TABLE config.admin_settings (
  id                       UUID      PRIMARY KEY DEFAULT gen_random_uuid(),
  max_concurrent_tasks     INT       DEFAULT 10,
  task_timeout_default_min INT       DEFAULT 30,
  enable_task_retry        BOOLEAN   DEFAULT TRUE,
  max_retry_attempts       INT       DEFAULT 3,
  global_session_timeout   INT       DEFAULT 60,
  enforce_2fa              BOOLEAN   DEFAULT FALSE,
  min_password_length      INT       DEFAULT 12,
  password_complexity      VARCHAR(10) DEFAULT 'standard'
                           CHECK (password_complexity IN ('weak','standard','strong')),
  allowed_ip_ranges        TEXT[],
  maintenance_mode         BOOLEAN   DEFAULT FALSE,
  updated_at               TIMESTAMP DEFAULT NOW(),
  updated_by               UUID      REFERENCES auth.users(id) ON DELETE SET NULL
);

-- ── Audit & Notifications ─────────────────────────────────────────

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
  id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  type       VARCHAR(50),
  title      VARCHAR(200),
  message    TEXT,
  is_read    BOOLEAN     DEFAULT FALSE,
  created_at TIMESTAMP   DEFAULT NOW(),
  read_at    TIMESTAMP
);

CREATE INDEX idx_notifications_user_id ON audit.notifications(user_id);
CREATE INDEX idx_notifications_is_read ON audit.notifications(user_id, is_read);

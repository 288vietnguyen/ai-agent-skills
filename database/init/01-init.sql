-- ================================================================
-- 01-init.sql  —  Extensions, schemas, per-service DB users
-- Runs first when the postgres container starts fresh
-- ================================================================

-- Extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";   -- gen_random_uuid(), crypt()
CREATE EXTENSION IF NOT EXISTS "pg_trgm";    -- text search on logs/names

-- ── Schemas ─────────────────────────────────────────────────────
CREATE SCHEMA IF NOT EXISTS auth;      -- users, sessions, access_tokens
CREATE SCHEMA IF NOT EXISTS rbac;      -- roles, permissions, role_permissions, user_policies
CREATE SCHEMA IF NOT EXISTS tasks;     -- tasks, task_steps, task_logs, task_resources, agents
CREATE SCHEMA IF NOT EXISTS mcp;       -- mcp_servers, mcp_server_tools
CREATE SCHEMA IF NOT EXISTS jira;      -- jira_sprints, jira_tasks
CREATE SCHEMA IF NOT EXISTS config;    -- general_settings, admin_settings
CREATE SCHEMA IF NOT EXISTS audit;     -- audit_logs, notifications

-- ── Per-service DB users ─────────────────────────────────────────
-- Auth Service  (owns: auth.*, reads: rbac.*)
CREATE USER svc_auth     WITH PASSWORD 'auth_svc_2026';
GRANT USAGE  ON SCHEMA auth TO svc_auth;
GRANT USAGE  ON SCHEMA rbac TO svc_auth;
GRANT USAGE  ON SCHEMA audit TO svc_auth;
GRANT ALL    ON ALL TABLES  IN SCHEMA auth TO svc_auth;
GRANT ALL    ON ALL TABLES  IN SCHEMA audit TO svc_auth;
GRANT SELECT ON ALL TABLES  IN SCHEMA rbac TO svc_auth;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth GRANT ALL    ON TABLES TO svc_auth;
ALTER DEFAULT PRIVILEGES IN SCHEMA rbac GRANT SELECT ON TABLES TO svc_auth;

-- UserControl Service  (owns: rbac.*, auth.users — manages users and roles)
CREATE USER svc_user     WITH PASSWORD 'user_svc_2026';
GRANT USAGE  ON SCHEMA rbac TO svc_user;
GRANT USAGE  ON SCHEMA auth TO svc_user;
GRANT ALL    ON ALL TABLES  IN SCHEMA rbac TO svc_user;
GRANT ALL    ON ALL TABLES  IN SCHEMA auth TO svc_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA rbac GRANT ALL ON TABLES TO svc_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth GRANT ALL ON TABLES TO svc_user;

-- TaskControl Service  (owns: tasks.*, reads: rbac.roles)
CREATE USER svc_task     WITH PASSWORD 'task_svc_2026';
GRANT USAGE  ON SCHEMA tasks TO svc_task;
GRANT USAGE  ON SCHEMA rbac  TO svc_task;
GRANT ALL    ON ALL TABLES   IN SCHEMA tasks TO svc_task;
GRANT SELECT ON ALL TABLES   IN SCHEMA rbac  TO svc_task;
ALTER DEFAULT PRIVILEGES IN SCHEMA tasks GRANT ALL    ON TABLES TO svc_task;
ALTER DEFAULT PRIVILEGES IN SCHEMA rbac  GRANT SELECT ON TABLES TO svc_task;

-- Supervisor Service  (owns: tasks.*, mcp.*, reads: auth.users)
CREATE USER svc_supervisor WITH PASSWORD 'supervisor_svc_2026';
GRANT USAGE  ON SCHEMA tasks TO svc_supervisor;
GRANT USAGE  ON SCHEMA mcp   TO svc_supervisor;
GRANT USAGE  ON SCHEMA auth  TO svc_supervisor;
GRANT ALL    ON ALL TABLES   IN SCHEMA tasks TO svc_supervisor;
GRANT ALL    ON ALL TABLES   IN SCHEMA mcp   TO svc_supervisor;
GRANT SELECT ON ALL TABLES   IN SCHEMA auth  TO svc_supervisor;
ALTER DEFAULT PRIVILEGES IN SCHEMA tasks GRANT ALL    ON TABLES TO svc_supervisor;
ALTER DEFAULT PRIVILEGES IN SCHEMA mcp   GRANT ALL    ON TABLES TO svc_supervisor;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth  GRANT SELECT ON TABLES TO svc_supervisor;

-- MCP Service  (owns: mcp.*, reads: config.general_settings, auth.users)
CREATE USER svc_mcp      WITH PASSWORD 'mcp_svc_2026';
GRANT USAGE  ON SCHEMA mcp    TO svc_mcp;
GRANT USAGE  ON SCHEMA config TO svc_mcp;
GRANT USAGE  ON SCHEMA auth   TO svc_mcp;
GRANT ALL    ON ALL TABLES    IN SCHEMA mcp    TO svc_mcp;
GRANT SELECT ON ALL TABLES    IN SCHEMA config TO svc_mcp;
GRANT SELECT ON auth.users                     TO svc_mcp;
ALTER DEFAULT PRIVILEGES IN SCHEMA mcp    GRANT ALL    ON TABLES TO svc_mcp;
ALTER DEFAULT PRIVILEGES IN SCHEMA config GRANT SELECT ON TABLES TO svc_mcp;

-- GeneralControl Service  (owns: config.*, audit.*, jira.*, reads: auth.users, tasks.tasks)
CREATE USER svc_general  WITH PASSWORD 'general_svc_2026';
GRANT USAGE  ON SCHEMA config TO svc_general;
GRANT USAGE  ON SCHEMA audit  TO svc_general;
GRANT USAGE  ON SCHEMA jira   TO svc_general;
GRANT USAGE  ON SCHEMA auth   TO svc_general;
GRANT USAGE  ON SCHEMA tasks  TO svc_general;
GRANT ALL    ON ALL TABLES    IN SCHEMA config TO svc_general;
GRANT ALL    ON ALL TABLES    IN SCHEMA audit  TO svc_general;
GRANT ALL    ON ALL TABLES    IN SCHEMA jira   TO svc_general;
GRANT SELECT ON ALL TABLES    IN SCHEMA auth   TO svc_general;
GRANT SELECT ON ALL TABLES    IN SCHEMA tasks  TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA config GRANT ALL    ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA audit  GRANT ALL    ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA jira   GRANT ALL    ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth   GRANT SELECT ON TABLES TO svc_general;
ALTER DEFAULT PRIVILEGES IN SCHEMA tasks  GRANT SELECT ON TABLES TO svc_general;
-- access_tokens managed by general-settings-service
GRANT INSERT, UPDATE, DELETE ON auth.access_tokens TO svc_general;

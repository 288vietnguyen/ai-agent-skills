-- ================================================================
-- 03-seed.sql  —  Default data + first user
-- Password hashed with pgcrypto bcrypt (cost 12) at runtime
-- ================================================================

-- ── Roles ────────────────────────────────────────────────────────
INSERT INTO rbac.roles (name, description, color, is_system) VALUES
  ('Super Admin', 'Full system access — can manage all settings, users, and services', '#EF4444', TRUE),
  ('Supervisor',  'Monitor and control tasks — full task/agent visibility',             '#8B5CF6', TRUE),
  ('Operator',    'Execute and manage tasks — create/run tasks, no admin access',       '#F59E0B', TRUE),
  ('Viewer',      'Read-only access to dashboard and task queue',                       '#10B981', FALSE);

-- ── Permissions matrix ───────────────────────────────────────────
INSERT INTO rbac.permissions (component, permission_type) VALUES
  ('dashboard',        'view'),
  ('task_queue',       'view'),   ('task_queue',       'create'), ('task_queue',       'update'),
  ('task_queue',       'delete'), ('task_queue',       'execute'),
  ('process_monitor',  'view'),
  ('agents',           'view'),   ('agents',           'update'),
  ('mcp_servers',      'view'),   ('mcp_servers',      'create'), ('mcp_servers',      'update'),
  ('mcp_servers',      'delete'),
  ('general_settings', 'view'),   ('general_settings', 'update'),
  ('admin_settings',   'view'),   ('admin_settings',   'update'), ('admin_settings',   'admin'),
  ('user_control',     'view'),   ('user_control',     'update'), ('user_control',     'admin'),
  ('role_permission',  'view'),   ('role_permission',  'update'), ('role_permission',  'grant'),
  ('analytics',        'view'),
  ('notifications',    'view');

-- Grant all permissions to Super Admin
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT
  (SELECT id FROM rbac.roles WHERE name = 'Super Admin'),
  id,
  TRUE
FROM rbac.permissions;

-- Grant Supervisor: view all + full task control
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT
  (SELECT id FROM rbac.roles WHERE name = 'Supervisor'),
  id,
  TRUE
FROM rbac.permissions
WHERE component IN ('dashboard','task_queue','process_monitor','agents','mcp_servers','general_settings','analytics')
   OR (component = 'user_control' AND permission_type = 'view');

-- Grant Operator: task execute + view
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT
  (SELECT id FROM rbac.roles WHERE name = 'Operator'),
  id,
  TRUE
FROM rbac.permissions
WHERE (component = 'task_queue' AND permission_type IN ('view','create','execute'))
   OR (component IN ('dashboard','process_monitor','agents') AND permission_type = 'view');

-- Grant Viewer: view only
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT
  (SELECT id FROM rbac.roles WHERE name = 'Viewer'),
  id,
  TRUE
FROM rbac.permissions
WHERE permission_type = 'view'
  AND component IN ('dashboard','task_queue','process_monitor');

-- ── Default admin user ───────────────────────────────────────────
-- Login: admin / password
-- Change password immediately after first login via Admin > Users
INSERT INTO auth.users (
  user_code,
  username,
  full_name,
  email,
  email_verified,
  password_hash,
  role_id,
  status,
  is_2fa_enabled,
  timezone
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

-- Default policy for admin user
INSERT INTO rbac.user_policies (user_id, password_policy, session_timeout_min, max_login_attempts)
VALUES (
  (SELECT id FROM auth.users WHERE username = 'admin'),
  'standard',
  60,
  5
);

-- ── General settings ─────────────────────────────────────────────
INSERT INTO config.general_settings (key, value, value_type, category, description) VALUES
  ('banner_enabled',     'false',  'boolean', 'banner',     'Show system-wide banner'),
  ('banner_message',     '',       'string',  'banner',     'Banner text content'),
  ('banner_type',        'info',   'string',  'banner',     'info | warning | error'),
  ('lock_mcp',           'false',  'boolean', 'mcp',        'Prevent MCP config changes'),
  ('monitor_resources',  'true',   'boolean', 'monitoring', 'Enable resource usage tracking'),
  ('resource_alert_cpu', '90',     'integer', 'monitoring', 'CPU alert threshold %'),
  ('resource_alert_mem', '85',     'integer', 'monitoring', 'Memory alert threshold %');

-- ── Admin settings (single row) ──────────────────────────────────
INSERT INTO config.admin_settings DEFAULT VALUES;

-- ── Seed agents ──────────────────────────────────────────────────
INSERT INTO tasks.agents (name, status, max_concurrent_tasks) VALUES
  ('Agent-01', 'online',  5),
  ('Agent-02', 'online',  5),
  ('Agent-03', 'offline', 3),
  ('Agent-04', 'offline', 3);

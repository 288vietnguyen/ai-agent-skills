-- Migration: add notifications:view permission and grant to Super Admin

-- 1. Widen the component CHECK constraint to include 'notifications'
ALTER TABLE rbac.permissions
  DROP CONSTRAINT IF EXISTS permissions_component_check;

ALTER TABLE rbac.permissions
  ADD CONSTRAINT permissions_component_check
  CHECK (component IN (
    'dashboard','task_queue','process_monitor','agents',
    'mcp_servers','general_settings','admin_settings',
    'user_control','role_permission','analytics','notifications'
  ));

-- 2. Insert the new permission
INSERT INTO rbac.permissions (component, permission_type)
VALUES ('notifications', 'view')
ON CONFLICT DO NOTHING;

-- 3. Grant to Super Admin
INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT
  (SELECT id FROM rbac.roles WHERE name = 'Super Admin'),
  id,
  TRUE
FROM rbac.permissions
WHERE component = 'notifications' AND permission_type = 'view'
ON CONFLICT DO NOTHING;

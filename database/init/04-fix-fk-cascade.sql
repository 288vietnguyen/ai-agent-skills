-- ================================================================
-- 04-fix-fk-cascade.sql
-- Add ON DELETE SET NULL to all audit FK columns that reference
-- auth.users(id) without a delete rule — these blocked user deletion.
-- ================================================================

-- auth.users.created_by (self-referential)
ALTER TABLE auth.users DROP CONSTRAINT IF EXISTS users_created_by_fkey;
ALTER TABLE auth.users
  ADD CONSTRAINT users_created_by_fkey
  FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

-- rbac.role_permissions.updated_by
ALTER TABLE rbac.role_permissions DROP CONSTRAINT IF EXISTS role_permissions_updated_by_fkey;
ALTER TABLE rbac.role_permissions
  ADD CONSTRAINT role_permissions_updated_by_fkey
  FOREIGN KEY (updated_by) REFERENCES auth.users(id) ON DELETE SET NULL;

-- rbac.user_policies.updated_by
ALTER TABLE rbac.user_policies DROP CONSTRAINT IF EXISTS user_policies_updated_by_fkey;
ALTER TABLE rbac.user_policies
  ADD CONSTRAINT user_policies_updated_by_fkey
  FOREIGN KEY (updated_by) REFERENCES auth.users(id) ON DELETE SET NULL;

-- tasks.tasks.created_by
ALTER TABLE tasks.tasks DROP CONSTRAINT IF EXISTS tasks_created_by_fkey;
ALTER TABLE tasks.tasks
  ADD CONSTRAINT tasks_created_by_fkey
  FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

-- mcp.mcp_servers.created_by
ALTER TABLE mcp.mcp_servers DROP CONSTRAINT IF EXISTS mcp_servers_created_by_fkey;
ALTER TABLE mcp.mcp_servers
  ADD CONSTRAINT mcp_servers_created_by_fkey
  FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

-- config.general_settings.updated_by
ALTER TABLE config.general_settings DROP CONSTRAINT IF EXISTS general_settings_updated_by_fkey;
ALTER TABLE config.general_settings
  ADD CONSTRAINT general_settings_updated_by_fkey
  FOREIGN KEY (updated_by) REFERENCES auth.users(id) ON DELETE SET NULL;

-- config.admin_settings.updated_by
ALTER TABLE config.admin_settings DROP CONSTRAINT IF EXISTS admin_settings_updated_by_fkey;
ALTER TABLE config.admin_settings
  ADD CONSTRAINT admin_settings_updated_by_fkey
  FOREIGN KEY (updated_by) REFERENCES auth.users(id) ON DELETE SET NULL;

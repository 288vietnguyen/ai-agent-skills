-- ================================================================
-- 003_resource_monitor.sql
--
-- 1. Drop process_monitor permission rows (frontend page deprecated)
-- 2. Replace component CHECK constraint to swap process_monitor → resource_monitor
-- 3. Insert resource_monitor:view + grant to Super Admin + Operator
-- 4. Create config.target_kind enum + config.resource_metrics table
-- ================================================================

BEGIN;

-- ── 1. Permission cleanup ───────────────────────────────────────

DELETE FROM rbac.permissions WHERE component = 'process_monitor';

ALTER TABLE rbac.permissions DROP CONSTRAINT permissions_component_check;
ALTER TABLE rbac.permissions ADD CONSTRAINT permissions_component_check
  CHECK (component IN (
    'dashboard','task_queue','agents','mcp_servers','general_settings',
    'admin_settings','user_control','role_permission','analytics',
    'notifications','resource_monitor'
  ));

-- ── 2. New permission + grants ──────────────────────────────────

INSERT INTO rbac.permissions (component, permission_type) VALUES ('resource_monitor', 'view');

INSERT INTO rbac.role_permissions (role_id, permission_id, granted)
SELECT r.id, p.id, TRUE
  FROM rbac.roles r, rbac.permissions p
 WHERE r.name IN ('Super Admin', 'Operator')
   AND p.component = 'resource_monitor';

-- ── 3. Time-series storage ──────────────────────────────────────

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

GRANT SELECT, INSERT, DELETE ON config.resource_metrics TO svc_general;
GRANT USAGE, SELECT ON SEQUENCE config.resource_metrics_id_seq TO svc_general;

COMMIT;

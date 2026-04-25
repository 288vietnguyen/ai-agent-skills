-- ================================================================
-- 002_timestamptz_and_schema_cleanup.sql
--
-- 1. Convert TIMESTAMP → TIMESTAMPTZ on task tables
-- 2. Drop tasks.agents + tasks.task_resources (removed from schema)
-- 3. Drop assigned_agent_id from tasks.tasks + related index/FK
-- 4. Drop created_by FK (now bare UUID, no ref to auth.users)
-- ================================================================

BEGIN;

-- ── 1. Drop objects that reference tasks.agents ─────────────────

-- Drop the FK index first
DROP INDEX IF EXISTS tasks.idx_tasks_assigned_agent;

-- Drop assigned_agent_id from tasks (FK → agents)
ALTER TABLE tasks.tasks DROP COLUMN IF EXISTS assigned_agent_id;

-- Drop task_resources (references tasks.tasks only)
DROP TABLE IF EXISTS tasks.task_resources;

-- Drop agents table
DROP TABLE IF EXISTS tasks.agents;

-- ── 2. Drop created_by FK constraint (now bare UUID) ────────────

DO $$
DECLARE
    cname text;
BEGIN
    SELECT conname INTO cname
      FROM pg_constraint
     WHERE conrelid = 'tasks.tasks'::regclass
       AND confrelid = 'auth.users'::regclass;
    IF cname IS NOT NULL THEN
        EXECUTE format('ALTER TABLE tasks.tasks DROP CONSTRAINT %I', cname);
    END IF;
END $$;

-- ── 3. Convert TIMESTAMP → TIMESTAMPTZ ──────────────────────────

ALTER TABLE tasks.tasks
    ALTER COLUMN created_at  TYPE TIMESTAMPTZ USING created_at  AT TIME ZONE 'UTC',
    ALTER COLUMN started_at  TYPE TIMESTAMPTZ USING started_at  AT TIME ZONE 'UTC',
    ALTER COLUMN completed_at TYPE TIMESTAMPTZ USING completed_at AT TIME ZONE 'UTC';

ALTER TABLE tasks.task_steps
    ALTER COLUMN started_at  TYPE TIMESTAMPTZ USING started_at  AT TIME ZONE 'UTC',
    ALTER COLUMN completed_at TYPE TIMESTAMPTZ USING completed_at AT TIME ZONE 'UTC';

ALTER TABLE tasks.task_logs
    ALTER COLUMN logged_at   TYPE TIMESTAMPTZ USING logged_at   AT TIME ZONE 'UTC';

COMMIT;

BEGIN;

ALTER TABLE config.admin_settings
  ADD COLUMN IF NOT EXISTS maintenance_message   TEXT        DEFAULT '',
  ADD COLUMN IF NOT EXISTS maintenance_end_time  TIMESTAMPTZ;

COMMIT;

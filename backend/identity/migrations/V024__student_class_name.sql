-- Optional class label. Empty means the student has no class yet.
-- The runner holds pg_advisory_xact_lock. This file does not.
-- Down drops class_name. Stored values are discarded.

ALTER TABLE students ADD COLUMN IF NOT EXISTS class_name text NOT NULL DEFAULT '';

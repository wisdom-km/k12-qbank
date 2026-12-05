-- Drop the optional class label. Stored class names are discarded.
-- The runner holds pg_advisory_xact_lock. This file does not.

ALTER TABLE students DROP COLUMN IF EXISTS class_name;

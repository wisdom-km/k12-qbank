-- Teacher decision operation key, evidence, and recheck. Empty means an old row.
-- No backfill. The runner holds pg_advisory_xact_lock. This file does not.

ALTER TABLE teacher_decision
    ADD COLUMN operation_key text NOT NULL DEFAULT '';

ALTER TABLE teacher_decision
    ADD COLUMN evidence_intake_id text NOT NULL DEFAULT '';

ALTER TABLE teacher_decision
    ADD COLUMN needs_recheck boolean NOT NULL DEFAULT false;

ALTER TABLE teacher_decision
    ADD COLUMN recheck_reason text NOT NULL DEFAULT '';

ALTER TABLE teacher_decision
    ADD COLUMN recheck_marked_at timestamptz NULL;

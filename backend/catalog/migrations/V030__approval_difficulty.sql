-- Question difficulty on the approval row. Empty means unlabeled.
-- No foreign key and no backfill. The runner holds pg_advisory_xact_lock. This file does not.

ALTER TABLE approvals
    ADD COLUMN difficulty text NOT NULL DEFAULT '';

ALTER TABLE approvals
    ADD CONSTRAINT approvals_difficulty_check
    CHECK (difficulty IN ('', 'basic', 'medium', 'hard'));

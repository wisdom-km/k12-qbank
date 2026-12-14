-- Batch issue intent, per-student results, and create/import idempotency keys.
-- Empty operation keys are not stored. No backfill.
-- The runner holds pg_advisory_xact_lock. This file does not.

CREATE TABLE paper_issue_batch (
    teacher_id text NOT NULL,
    operation_key text NOT NULL,
    intent_digest text NOT NULL,
    batch_id text NOT NULL,
    status text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (teacher_id, operation_key)
);

CREATE INDEX paper_issue_batch_operation_key ON paper_issue_batch (operation_key);

CREATE TABLE paper_issue_batch_item (
    teacher_id text NOT NULL,
    operation_key text NOT NULL,
    student_id text NOT NULL,
    status text NOT NULL,
    paper_id text NOT NULL DEFAULT '',
    error_code text NOT NULL DEFAULT '',
    error_message text NOT NULL DEFAULT '',
    PRIMARY KEY (teacher_id, operation_key, student_id),
    FOREIGN KEY (teacher_id, operation_key)
        REFERENCES paper_issue_batch (teacher_id, operation_key)
);

CREATE TABLE student_create_key (
    created_by text NOT NULL,
    operation_key text NOT NULL,
    intent_digest text NOT NULL,
    student_id text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (created_by, operation_key)
);

CREATE TABLE roster_import_apply (
    created_by text NOT NULL,
    operation_key text NOT NULL,
    preview_token text NOT NULL,
    summary_json text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (created_by, operation_key)
);

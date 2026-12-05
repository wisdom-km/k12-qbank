-- Parent read-only share links. Store hashes only. The runner holds the lock.
-- This file does not. There is no foreign key.

CREATE TABLE IF NOT EXISTS parent_share_links (
    share_id text PRIMARY KEY,
    token_hash text NOT NULL UNIQUE,
    passcode_hash text NOT NULL,
    student_id text NOT NULL,
    subject_id text NOT NULL,
    scope text NOT NULL DEFAULT 'term',
    term_key text NOT NULL DEFAULT '',
    include_name boolean NOT NULL DEFAULT false,
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz NULL,
    failed_attempts integer NOT NULL DEFAULT 0,
    locked_until timestamptz NULL,
    last_viewed_at timestamptz NULL,
    view_count integer NOT NULL DEFAULT 0,
    CONSTRAINT parent_share_links_scope_known CHECK (scope IN ('term', 'all'))
);

CREATE INDEX IF NOT EXISTS parent_share_links_student_subject_revoked
    ON parent_share_links (student_id, subject_id, revoked_at);

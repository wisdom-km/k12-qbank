-- Mastery archive and immutable report editions.
-- No foreign keys. Existing score and review rows are not rewritten.

CREATE TABLE student_mastery_records (
    record_id text PRIMARY KEY,
    student_id text NOT NULL,
    subject_id text NOT NULL,
    target_kind text NOT NULL,
    target_id text NOT NULL,
    suggested_level text NOT NULL DEFAULT 'insufficient_evidence',
    confirmed_level text NOT NULL DEFAULT '',
    evidence_count integer NOT NULL DEFAULT 0,
    verified_count integer NOT NULL DEFAULT 0,
    evidence_digest text NOT NULL DEFAULT '',
    teacher_note text NOT NULL DEFAULT '',
    confirmed_by text NOT NULL DEFAULT '',
    confirmed_at timestamptz NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT student_mastery_records_kind CHECK (target_kind IN ('point', 'method')),
    CONSTRAINT student_mastery_records_suggested CHECK (
        suggested_level IN ('L1', 'L2', 'L3', 'L4', 'L5', 'insufficient_evidence')
    ),
    CONSTRAINT student_mastery_records_confirmed CHECK (
        confirmed_level IN ('', 'L1', 'L2', 'L3', 'L4', 'L5', 'insufficient_evidence')
    ),
    CONSTRAINT student_mastery_records_target UNIQUE (
        student_id, subject_id, target_kind, target_id
    )
);

CREATE TABLE report_publications (
    publication_id text PRIMARY KEY,
    student_id text NOT NULL,
    subject_id text NOT NULL,
    period_kind text NOT NULL DEFAULT 'term',
    period_key text NOT NULL DEFAULT '',
    edition_no integer NOT NULL,
    status text NOT NULL DEFAULT 'published',
    supersedes_publication_id text NOT NULL DEFAULT '',
    evidence_digest text NOT NULL,
    metrics_version text NOT NULL DEFAULT '2026.12.13',
    snapshot_json jsonb NOT NULL,
    pause_reason text NOT NULL DEFAULT '',
    published_by text NOT NULL,
    published_at timestamptz NOT NULL,
    paused_at timestamptz NULL,
    CONSTRAINT report_publications_period CHECK (
        period_kind IN ('single', 'weekly', 'monthly', 'term')
    ),
    CONSTRAINT report_publications_status CHECK (
        status IN ('published', 'paused', 'superseded')
    ),
    CONSTRAINT report_publications_edition UNIQUE (
        student_id, subject_id, period_kind, period_key, edition_no
    )
);

CREATE INDEX report_publications_student_period
    ON report_publications (student_id, subject_id, period_kind, period_key);

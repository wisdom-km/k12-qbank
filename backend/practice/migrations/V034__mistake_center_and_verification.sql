-- Mistake center. One confirmed non-correct answer is one row.
-- No foreign keys. Historical decision rows are not rewritten.

CREATE TABLE mistake_records (
    mistake_id text PRIMARY KEY,
    student_id text NOT NULL,
    subject_id text NOT NULL,
    source_paper_id text NOT NULL,
    source_order_no integer NOT NULL,
    source_question_version_id text NOT NULL,
    source_decision_id text NOT NULL,
    first_verdict text NOT NULL,
    lifecycle_status text NOT NULL DEFAULT 'pending_correction',
    cause_category text NOT NULL DEFAULT 'unattributed',
    attributed_point_id text NOT NULL DEFAULT '',
    attributed_method_id text NOT NULL DEFAULT '',
    teacher_analysis text NOT NULL DEFAULT '',
    ai_explanation text NOT NULL DEFAULT '',
    correction_paper_id text NOT NULL DEFAULT '',
    correction_order_no integer NOT NULL DEFAULT 0,
    verification_paper_id text NOT NULL DEFAULT '',
    verification_order_no integer NOT NULL DEFAULT 0,
    verification_question_version_id text NOT NULL DEFAULT '',
    verification_confirmed_at timestamptz NULL,
    repeat_error_count integer NOT NULL DEFAULT 0,
    previous_mastery_status text NOT NULL DEFAULT '',
    mastered_by text NOT NULL DEFAULT '',
    mastered_at timestamptz NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL,
    CONSTRAINT mistake_records_first_verdict CHECK (
        first_verdict IN ('incorrect', 'partial', 'blank')
    ),
    CONSTRAINT mistake_records_lifecycle CHECK (
        lifecycle_status IN (
            'pending_correction',
            'corrected',
            'pending_verification',
            'mastered',
            'needs_consolidation',
            'interval_review',
            'reopened',
            'invalidated'
        )
    ),
    CONSTRAINT mistake_records_cause CHECK (
        cause_category IN (
            'concept',
            'method',
            'execution',
            'reading',
            'blank_unattempted',
            'unattributed'
        )
    ),
    CONSTRAINT mistake_records_source_anchor UNIQUE (source_paper_id, source_order_no)
);

CREATE INDEX mistake_records_student_subject_status
    ON mistake_records (student_id, subject_id, lifecycle_status);

CREATE TABLE mistake_events (
    event_id text PRIMARY KEY,
    mistake_id text NOT NULL,
    event_type text NOT NULL,
    from_status text NOT NULL DEFAULT '',
    to_status text NOT NULL DEFAULT '',
    paper_id text NOT NULL DEFAULT '',
    order_no integer NOT NULL DEFAULT 0,
    question_version_id text NOT NULL DEFAULT '',
    decision_id text NOT NULL DEFAULT '',
    actor_user_id text NOT NULL DEFAULT '',
    note text NOT NULL DEFAULT '',
    occurred_at timestamptz NOT NULL
);

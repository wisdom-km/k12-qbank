-- Student login binding, portal switches, and personal review cards.
-- No foreign keys. Existing rows stay where they are.

ALTER TABLE users DROP CONSTRAINT users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ('admin', 'teacher', 'student'));

CREATE TABLE student_account_links (
    student_id text PRIMARY KEY,
    user_id text NOT NULL UNIQUE,
    status text NOT NULL CHECK (status IN ('active', 'disabled')),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz
);

CREATE TABLE student_portal_grants (
    student_id text NOT NULL,
    subject_id text NOT NULL,
    allow_mistakes boolean NOT NULL DEFAULT true,
    allow_mistake_answers boolean NOT NULL DEFAULT false,
    allow_mistake_images boolean NOT NULL DEFAULT false,
    allow_reports boolean NOT NULL DEFAULT true,
    allow_boards boolean NOT NULL DEFAULT false,
    daily_card_limit integer NOT NULL DEFAULT 10 CHECK (daily_card_limit BETWEEN 1 AND 100),
    daily_minutes_target integer NOT NULL DEFAULT 20 CHECK (daily_minutes_target BETWEEN 5 AND 180),
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (student_id, subject_id)
);

CREATE TABLE student_review_cards (
    record_id text PRIMARY KEY,
    student_id text NOT NULL,
    subject_id text NOT NULL,
    card_id text NOT NULL,
    card_version_no integer NOT NULL CHECK (card_version_no >= 1),
    source_kind text NOT NULL CHECK (source_kind IN ('teacher_task', 'mistake', 'self_study')),
    state text NOT NULL CHECK (state IN ('active', 'stable', 'paused')),
    interval_days integer NOT NULL DEFAULT 0 CHECK (interval_days >= 0),
    consecutive_easy integer NOT NULL DEFAULT 0 CHECK (consecutive_easy >= 0),
    due_at timestamptz NOT NULL,
    last_reviewed_at timestamptz,
    revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    UNIQUE (student_id, card_id, card_version_no)
);

CREATE TABLE student_review_events (
    event_id text PRIMARY KEY,
    record_id text NOT NULL,
    student_id text NOT NULL,
    operation_key text NOT NULL,
    rating text NOT NULL CHECK (rating IN ('forgot', 'hard', 'remembered', 'easy', 'skip')),
    prev_interval_days integer NOT NULL,
    next_interval_days integer NOT NULL,
    result_state text NOT NULL CHECK (result_state IN ('active', 'stable', 'paused')),
    result_revision integer NOT NULL CHECK (result_revision >= 1),
    result_due_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL,
    UNIQUE (record_id, operation_key)
);

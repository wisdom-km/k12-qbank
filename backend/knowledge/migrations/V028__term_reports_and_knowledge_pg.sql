-- Term-scoped teacher reviews and the knowledge catalog.
-- Existing review rows keep term_key ''. A later term inserts a new row.
-- The runner holds pg_advisory_xact_lock. This file does not.

ALTER TABLE student_report_reviews ADD COLUMN term_key text NOT NULL DEFAULT '';

ALTER TABLE student_report_reviews DROP CONSTRAINT student_report_reviews_pkey;

ALTER TABLE student_report_reviews ADD PRIMARY KEY (student_id, subject_id, term_key);

ALTER TABLE student_enrollment_events DROP CONSTRAINT IF EXISTS student_enrollment_events_type_known;

ALTER TABLE student_enrollment_events ADD CONSTRAINT student_enrollment_events_type_known CHECK (
    event_type IN ('enrolled', 'archived', 'reactivated', 'grade_adjusted', 'class_changed', 'imported_update')
);

CREATE TABLE knowledge_points (
    point_id text PRIMARY KEY,
    subject_id text NOT NULL,
    grade_band text NOT NULL DEFAULT 'junior',
    name text NOT NULL,
    parent_id text NOT NULL DEFAULT '',
    prerequisite_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    created_at timestamptz NOT NULL,
    chapter_name text NOT NULL DEFAULT '',
    CONSTRAINT knowledge_points_grade_band CHECK (grade_band IN ('primary', 'junior', 'senior'))
);

CREATE TABLE question_knowledge_tags (
    question_version_id text NOT NULL,
    point_id text NOT NULL,
    created_at timestamptz NOT NULL,
    role text NOT NULL DEFAULT 'support',
    PRIMARY KEY (question_version_id, point_id),
    CONSTRAINT question_knowledge_tags_role CHECK (role IN ('primary', 'support'))
);

CREATE TABLE knowledge_methods (
    method_id text PRIMARY KEY,
    subject_id text NOT NULL,
    display_name text NOT NULL,
    created_at timestamptz NOT NULL
);

CREATE TABLE question_method_tags (
    question_version_id text NOT NULL,
    method_id text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (question_version_id, method_id)
);

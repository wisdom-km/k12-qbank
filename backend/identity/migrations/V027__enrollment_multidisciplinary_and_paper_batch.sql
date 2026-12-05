-- Enrollment, roster scope, and paper-batch snapshots.
-- Old paper and score rows keep the empty default. This file does not backfill them.
-- No foreign keys. The runner holds the migration lock. This file does not.

ALTER TABLE institution_settings
    ADD COLUMN enabled_subjects text[] NOT NULL DEFAULT ARRAY['math','chinese','english','physics','chemistry','biology','geography'],
    ADD COLUMN max_grade_code integer NOT NULL DEFAULT 12,
    ADD COLUMN term_overrides_json jsonb NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE institution_settings
    ADD CONSTRAINT institution_settings_max_grade_known CHECK (max_grade_code IN (6, 9, 12));

ALTER TABLE users
    ADD COLUMN student_roster_scope text NOT NULL DEFAULT 'none',
    ADD COLUMN can_view_all_subjects boolean NOT NULL DEFAULT false;

ALTER TABLE users
    ADD CONSTRAINT users_student_roster_scope_known CHECK (student_roster_scope IN ('none', 'own', 'school'));

ALTER TABLE students
    ADD COLUMN entry_grade_code integer NULL,
    ADD COLUMN entry_academic_year integer NULL,
    ADD COLUMN enrolled_on date NULL,
    ADD COLUMN grade_offset integer NOT NULL DEFAULT 0,
    ADD COLUMN auto_promote boolean NOT NULL DEFAULT true;

ALTER TABLE students
    ADD CONSTRAINT students_entry_grade_code_range CHECK (
        entry_grade_code IS NULL OR (entry_grade_code >= 1 AND entry_grade_code <= 12)
    ),
    ADD CONSTRAINT students_entry_academic_year_range CHECK (
        entry_academic_year IS NULL OR (entry_academic_year >= 2000 AND entry_academic_year <= 2100)
    ),
    ADD CONSTRAINT students_grade_offset_range CHECK (grade_offset >= -4 AND grade_offset <= 4);

CREATE TABLE student_subjects (
    student_id text NOT NULL,
    subject_id text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (student_id, subject_id)
);

INSERT INTO student_subjects (student_id, subject_id, created_at)
SELECT student_id, subject_id, COALESCE(created_at, now())
FROM students
WHERE subject_id <> ''
ON CONFLICT (student_id, subject_id) DO NOTHING;

CREATE TABLE student_enrollment_events (
    event_id text PRIMARY KEY,
    student_id text NOT NULL,
    event_type text NOT NULL,
    grade_label text NOT NULL DEFAULT '',
    class_name text NOT NULL DEFAULT '',
    grade_offset integer NOT NULL DEFAULT 0,
    actor_user_id text NOT NULL DEFAULT '',
    note text NOT NULL DEFAULT '',
    occurred_at timestamptz NOT NULL,
    CONSTRAINT student_enrollment_events_type_known CHECK (
        event_type IN ('enrolled', 'archived', 'reactivated', 'grade_adjusted', 'class_changed')
    )
);

ALTER TABLE papers
    ADD COLUMN paper_title text NOT NULL DEFAULT '',
    ADD COLUMN batch_id text NOT NULL DEFAULT '',
    ADD COLUMN grade_snapshot text NOT NULL DEFAULT '',
    ADD COLUMN term_key text NOT NULL DEFAULT '',
    ADD COLUMN class_name_snapshot text NOT NULL DEFAULT '';

ALTER TABLE student_exam_scores
    ADD COLUMN grade_snapshot text NOT NULL DEFAULT '',
    ADD COLUMN term_key text NOT NULL DEFAULT '';

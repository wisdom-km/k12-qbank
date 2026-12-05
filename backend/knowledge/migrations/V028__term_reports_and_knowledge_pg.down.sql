-- Drop knowledge tables, then restore the one-row review key.
-- Rows stored for a named term are removed so the old primary key can return.
-- A blank term_key row, including every review from before this migration, stays.

DROP TABLE IF EXISTS question_method_tags;
DROP TABLE IF EXISTS knowledge_methods;
DROP TABLE IF EXISTS question_knowledge_tags;
DROP TABLE IF EXISTS knowledge_points;

DELETE FROM student_enrollment_events WHERE event_type = 'imported_update';

ALTER TABLE student_enrollment_events DROP CONSTRAINT IF EXISTS student_enrollment_events_type_known;

ALTER TABLE student_enrollment_events ADD CONSTRAINT student_enrollment_events_type_known CHECK (
    event_type IN ('enrolled', 'archived', 'reactivated', 'grade_adjusted', 'class_changed')
);

DELETE FROM student_report_reviews WHERE term_key <> '';

ALTER TABLE student_report_reviews DROP CONSTRAINT IF EXISTS student_report_reviews_pkey;

ALTER TABLE student_report_reviews DROP COLUMN IF EXISTS term_key;

ALTER TABLE student_report_reviews ADD PRIMARY KEY (student_id, subject_id);

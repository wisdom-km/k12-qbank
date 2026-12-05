ALTER TABLE student_exam_scores
    DROP COLUMN IF EXISTS term_key,
    DROP COLUMN IF EXISTS grade_snapshot;

ALTER TABLE papers
    DROP COLUMN IF EXISTS class_name_snapshot,
    DROP COLUMN IF EXISTS term_key,
    DROP COLUMN IF EXISTS grade_snapshot,
    DROP COLUMN IF EXISTS batch_id,
    DROP COLUMN IF EXISTS paper_title;

DROP TABLE IF EXISTS student_enrollment_events;
DROP TABLE IF EXISTS student_subjects;

ALTER TABLE students DROP CONSTRAINT IF EXISTS students_grade_offset_range;
ALTER TABLE students DROP CONSTRAINT IF EXISTS students_entry_academic_year_range;
ALTER TABLE students DROP CONSTRAINT IF EXISTS students_entry_grade_code_range;

ALTER TABLE students
    DROP COLUMN IF EXISTS auto_promote,
    DROP COLUMN IF EXISTS grade_offset,
    DROP COLUMN IF EXISTS enrolled_on,
    DROP COLUMN IF EXISTS entry_academic_year,
    DROP COLUMN IF EXISTS entry_grade_code;

ALTER TABLE users DROP CONSTRAINT IF EXISTS users_student_roster_scope_known;

ALTER TABLE users
    DROP COLUMN IF EXISTS can_view_all_subjects,
    DROP COLUMN IF EXISTS student_roster_scope;

ALTER TABLE institution_settings DROP CONSTRAINT IF EXISTS institution_settings_max_grade_known;

ALTER TABLE institution_settings
    DROP COLUMN IF EXISTS term_overrides_json,
    DROP COLUMN IF EXISTS max_grade_code,
    DROP COLUMN IF EXISTS enabled_subjects;

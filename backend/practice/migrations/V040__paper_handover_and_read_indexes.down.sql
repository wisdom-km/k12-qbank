-- A moved paper stays with the teacher who holds it now. Only the note of who issued it is lost.
DROP INDEX IF EXISTS ai_run_started;
DROP INDEX IF EXISTS mistake_records_verification;
DROP INDEX IF EXISTS mistake_records_correction;
DROP INDEX IF EXISTS mistake_events_mistake;
DROP INDEX IF EXISTS papers_file;
DROP INDEX IF EXISTS papers_teacher_issued;
DROP INDEX IF EXISTS papers_student;
ALTER TABLE papers DROP COLUMN IF EXISTS issued_by;

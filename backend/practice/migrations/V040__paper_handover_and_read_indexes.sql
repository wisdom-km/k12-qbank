-- A paper can move to the teacher who takes over its student. teacher_id is who is responsible now.
-- issued_by keeps who issued it. Empty means teacher_id issued it. Printed content does not change.
ALTER TABLE papers ADD COLUMN issued_by text NOT NULL DEFAULT '';

-- Reads that walked the whole table until now.
CREATE INDEX papers_student ON papers (student_id);
CREATE INDEX papers_teacher_issued ON papers (teacher_id, issued_on);
CREATE INDEX papers_file ON papers (file_id) WHERE file_id IS NOT NULL;
CREATE INDEX mistake_events_mistake ON mistake_events (mistake_id, occurred_at);
CREATE INDEX mistake_records_correction ON mistake_records (correction_paper_id) WHERE correction_paper_id <> '';
CREATE INDEX mistake_records_verification ON mistake_records (verification_paper_id) WHERE verification_paper_id <> '';
CREATE INDEX ai_run_started ON ai_run (started_at);

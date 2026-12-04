-- L4 per-question answer style. One nullable column, no backfill, no foreign key.
-- The runner holds pg_advisory_xact_lock. This file does not.

ALTER TABLE question_layout_override
    ADD COLUMN answer_style text NULL;

ALTER TABLE question_layout_override
    ADD CONSTRAINT question_layout_override_answer_style_check
    CHECK (answer_style IS NULL OR answer_style IN ('auto', 'inline', 'box'));

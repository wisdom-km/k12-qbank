ALTER TABLE question_layout_override DROP CONSTRAINT IF EXISTS question_layout_override_answer_style_check;

ALTER TABLE question_layout_override DROP COLUMN IF EXISTS answer_style;

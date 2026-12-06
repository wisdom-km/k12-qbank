ALTER TABLE approvals DROP CONSTRAINT IF EXISTS approvals_difficulty_check;

ALTER TABLE approvals DROP COLUMN IF EXISTS difficulty;

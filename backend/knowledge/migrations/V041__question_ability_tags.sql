-- The one main ability a question tests. No row means it is not labeled yet.
-- Keys come from backend/kernel/abilities.py. Existing questions are not backfilled.
CREATE TABLE question_ability_tags (
    question_version_id text PRIMARY KEY,
    subject_id text NOT NULL,
    ability_key text NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT question_ability_tags_key CHECK (ability_key <> '')
);

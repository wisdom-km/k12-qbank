-- Reverse V033. V028 tables stay. New columns and the five new tables go away.

DROP TABLE IF EXISTS knowledge_pack_apply;

DROP TABLE IF EXISTS knowledge_card_versions;

DROP TABLE IF EXISTS knowledge_cards;

DROP TABLE IF EXISTS textbook_lesson_points;

DROP TABLE IF EXISTS textbook_nodes;

ALTER TABLE knowledge_methods DROP CONSTRAINT IF EXISTS knowledge_methods_status;

ALTER TABLE knowledge_methods DROP COLUMN IF EXISTS updated_at;

ALTER TABLE knowledge_methods DROP COLUMN IF EXISTS current_version;

ALTER TABLE knowledge_methods DROP COLUMN IF EXISTS status;

ALTER TABLE knowledge_points DROP CONSTRAINT IF EXISTS knowledge_points_status;

ALTER TABLE knowledge_points DROP COLUMN IF EXISTS updated_at;

ALTER TABLE knowledge_points DROP COLUMN IF EXISTS merged_into_id;

ALTER TABLE knowledge_points DROP COLUMN IF EXISTS current_version;

ALTER TABLE knowledge_points DROP COLUMN IF EXISTS status;

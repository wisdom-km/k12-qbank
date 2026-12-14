-- Maintainable knowledge core. Existing V028 rows keep the column defaults.
-- This file does not rewrite those rows. The runner holds the migration lock.

ALTER TABLE knowledge_points ADD COLUMN status text NOT NULL DEFAULT 'approved';

ALTER TABLE knowledge_points ADD COLUMN current_version integer NOT NULL DEFAULT 1;

ALTER TABLE knowledge_points ADD COLUMN merged_into_id text NOT NULL DEFAULT '';

ALTER TABLE knowledge_points ADD COLUMN updated_at timestamptz NULL;

ALTER TABLE knowledge_points ADD CONSTRAINT knowledge_points_status CHECK (
    status IN ('draft', 'approved', 'retired')
);

ALTER TABLE knowledge_methods ADD COLUMN status text NOT NULL DEFAULT 'approved';

ALTER TABLE knowledge_methods ADD COLUMN current_version integer NOT NULL DEFAULT 1;

ALTER TABLE knowledge_methods ADD COLUMN updated_at timestamptz NULL;

ALTER TABLE knowledge_methods ADD CONSTRAINT knowledge_methods_status CHECK (
    status IN ('draft', 'approved', 'retired')
);

CREATE TABLE textbook_nodes (
    node_id text PRIMARY KEY,
    subject_id text NOT NULL,
    edition text NOT NULL DEFAULT '',
    volume text NOT NULL DEFAULT '',
    parent_id text NOT NULL DEFAULT '',
    node_type text NOT NULL,
    title text NOT NULL,
    sort_order integer NOT NULL DEFAULT 0,
    status text NOT NULL DEFAULT 'approved',
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL,
    CONSTRAINT textbook_nodes_type CHECK (
        node_type IN ('edition', 'volume', 'chapter', 'section', 'lesson')
    ),
    CONSTRAINT textbook_nodes_status CHECK (status IN ('draft', 'approved', 'retired'))
);

CREATE TABLE textbook_lesson_points (
    node_id text NOT NULL,
    point_id text NOT NULL,
    sort_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (node_id, point_id)
);

CREATE TABLE knowledge_cards (
    card_id text PRIMARY KEY,
    card_type text NOT NULL,
    subject_id text NOT NULL,
    title text NOT NULL,
    scope text NOT NULL DEFAULT 'org_standard',
    owner_user_id text NOT NULL DEFAULT '',
    point_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    method_id text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'draft',
    active_version_no integer NOT NULL DEFAULT 0,
    latest_version_no integer NOT NULL DEFAULT 1,
    origin text NOT NULL DEFAULT 'manual',
    source_ref text NOT NULL DEFAULT '',
    created_by text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL,
    CONSTRAINT knowledge_cards_type CHECK (
        card_type IN ('concept', 'formula', 'method', 'confusion', 'example')
    ),
    CONSTRAINT knowledge_cards_scope CHECK (scope IN ('org_standard', 'teacher_private')),
    CONSTRAINT knowledge_cards_status CHECK (
        status IN ('draft', 'pending_review', 'approved', 'retired')
    ),
    CONSTRAINT knowledge_cards_origin CHECK (origin IN ('manual', 'import', 'ocr', 'ai_draft'))
);

CREATE TABLE knowledge_card_versions (
    card_id text NOT NULL,
    version_no integer NOT NULL,
    title text NOT NULL,
    sections_json jsonb NOT NULL,
    asset_file_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    source_book text NOT NULL DEFAULT '',
    source_page text NOT NULL DEFAULT '',
    ocr_crop_file_id text NOT NULL DEFAULT '',
    confidence double precision NULL,
    uncertainty_reason text NOT NULL DEFAULT '',
    is_major_revision boolean NOT NULL DEFAULT FALSE,
    review_status text NOT NULL DEFAULT 'draft',
    created_by text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL,
    approved_by text NOT NULL DEFAULT '',
    approved_at timestamptz NULL,
    PRIMARY KEY (card_id, version_no),
    CONSTRAINT knowledge_card_versions_review CHECK (
        review_status IN ('draft', 'pending_review', 'approved', 'rejected')
    )
);

CREATE TABLE knowledge_pack_apply (
    actor_user_id text NOT NULL,
    operation_key text NOT NULL,
    preview_token text NOT NULL,
    summary_json text NOT NULL,
    applied_at timestamptz NOT NULL,
    PRIMARY KEY (actor_user_id, operation_key)
);

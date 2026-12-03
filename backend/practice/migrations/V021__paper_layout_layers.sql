-- L2 paper layout layers. No foreign keys and no backfill.
-- paper_layout_template is reserved for L3. L2 does not write it.
-- The runner holds pg_advisory_xact_lock. This file does not.

CREATE TABLE paper_layout_template (
    template_id text PRIMARY KEY,
    name text NOT NULL,
    params jsonb NOT NULL,
    is_default boolean NOT NULL DEFAULT false,
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX paper_layout_template_one_default
    ON paper_layout_template ((1)) WHERE is_default;

CREATE TABLE question_layout_override (
    question_version_id text PRIMARY KEY,
    answer_space text NULL CHECK (
        answer_space IS NULL
        OR answer_space IN ('letter', 'blanks', 'small', 'medium', 'large', 'full')
    ),
    option_cols text NULL CHECK (
        option_cols IS NULL OR option_cols IN ('auto', '4', '2', '1')
    ),
    blank_widths jsonb NULL,
    box_height double precision NULL CHECK (box_height IS NULL OR box_height > 0),
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

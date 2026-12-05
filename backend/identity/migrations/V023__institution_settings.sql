-- One row of institution branding. Logo bytes stay in this row.
-- The runner holds pg_advisory_xact_lock. This file does not.
-- id is fixed at 1. Down drops the table.

CREATE TABLE IF NOT EXISTS institution_settings (
    id smallint PRIMARY KEY,
    org_name text NOT NULL DEFAULT '番茄教育',
    org_slogan text NOT NULL DEFAULT '专注精准教学与学情成长',
    logo_bytes bytea NULL,
    logo_mime text NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by text NULL,
    CONSTRAINT institution_settings_one_row CHECK (id = 1),
    CONSTRAINT institution_settings_logo_mime_check CHECK (
        logo_mime IS NULL OR logo_mime IN ('image/png', 'image/jpeg', 'image/webp')
    )
);

INSERT INTO institution_settings (id)
SELECT 1
WHERE NOT EXISTS (SELECT 1 FROM institution_settings WHERE id = 1);

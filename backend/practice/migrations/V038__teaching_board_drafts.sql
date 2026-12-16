-- Board draft for one session. No foreign key. Session rows stay untouched.
-- Strokes are ink only. This table does not store student records or private notes.

CREATE TABLE teaching_board_drafts (
    session_id text PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('draft', 'kept', 'added_to_plan', 'cleared')),
    strokes_json jsonb NOT NULL DEFAULT '[]'::jsonb,
    board_note text NOT NULL DEFAULT '',
    target_plan_id text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL
);

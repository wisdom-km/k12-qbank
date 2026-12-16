-- Presentation control state for one session. No foreign key. Session rows stay untouched.
-- The public projection is rebuilt on read. This table stores only the teacher's control flags.

CREATE TABLE teaching_presentation_states (
    session_id text PRIMARY KEY,
    state_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    updated_at timestamptz NOT NULL
);

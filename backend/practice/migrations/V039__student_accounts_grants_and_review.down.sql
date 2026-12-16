-- Drop the student portal tables. Restore the role check only when no student login remains.

DROP TABLE IF EXISTS student_review_events;
DROP TABLE IF EXISTS student_review_cards;
DROP TABLE IF EXISTS student_portal_grants;
DROP TABLE IF EXISTS student_account_links;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM users WHERE role = 'student') THEN
        ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
        ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ('admin', 'teacher'));
    END IF;
END $$;

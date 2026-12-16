-- Teaching plans, small courses, sessions, and classroom practice.
-- No foreign keys. Existing roster and score rows are not rewritten.

CREATE TABLE teaching_plans (
    plan_id text PRIMARY KEY,
    subject_id text NOT NULL,
    title text NOT NULL,
    plan_kind text NOT NULL DEFAULT 'adhoc',
    scope text NOT NULL DEFAULT 'teacher_private',
    owner_user_id text NOT NULL DEFAULT '',
    path_mode text NOT NULL DEFAULT 'textbook',
    textbook_node_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    point_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    method_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    steps_json jsonb NOT NULL DEFAULT '[]'::jsonb,
    status text NOT NULL DEFAULT 'active',
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL,
    CONSTRAINT teaching_plans_kind CHECK (plan_kind IN ('adhoc', 'template')),
    CONSTRAINT teaching_plans_scope CHECK (scope IN ('org_standard', 'teacher_private')),
    CONSTRAINT teaching_plans_path CHECK (path_mode IN ('textbook', 'logic', 'custom')),
    CONSTRAINT teaching_plans_status CHECK (status IN ('active', 'archived'))
);

CREATE INDEX teaching_plans_subject_scope ON teaching_plans (subject_id, scope);

CREATE TABLE teaching_courses (
    course_id text PRIMARY KEY,
    subject_id text NOT NULL,
    title text NOT NULL,
    teacher_id text NOT NULL,
    student_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    status text NOT NULL DEFAULT 'active',
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL,
    CONSTRAINT teaching_courses_status CHECK (status IN ('active', 'archived'))
);

CREATE INDEX teaching_courses_teacher_subject ON teaching_courses (teacher_id, subject_id);

CREATE TABLE teaching_sessions (
    session_id text PRIMARY KEY,
    course_id text NOT NULL,
    subject_id text NOT NULL,
    teacher_id text NOT NULL,
    source_plan_id text NOT NULL DEFAULT '',
    title text NOT NULL,
    scheduled_on text NOT NULL,
    duration_minutes integer NOT NULL DEFAULT 60,
    status text NOT NULL DEFAULT 'planned',
    planned_steps_json jsonb NOT NULL DEFAULT '[]'::jsonb,
    taught_step_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    homework_paper_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    summary text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL,
    CONSTRAINT teaching_sessions_status CHECK (
        status IN ('planned', 'in_progress', 'completed', 'cancelled')
    )
);

CREATE INDEX teaching_sessions_course ON teaching_sessions (course_id, subject_id);

CREATE TABLE teaching_attendance (
    session_id text NOT NULL,
    student_id text NOT NULL,
    attendance_status text NOT NULL DEFAULT 'planned',
    observation_note text NOT NULL DEFAULT '',
    updated_by text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (session_id, student_id),
    CONSTRAINT teaching_attendance_status CHECK (
        attendance_status IN ('planned', 'present', 'absent', 'late')
    )
);

CREATE TABLE classroom_activities (
    activity_id text PRIMARY KEY,
    session_id text NOT NULL,
    subject_id text NOT NULL,
    title text NOT NULL,
    delivery_mode text NOT NULL,
    question_version_id text NOT NULL,
    target_student_ids text[] NOT NULL DEFAULT ARRAY[]::text[],
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT classroom_activities_mode CHECK (
        delivery_mode IN ('common', 'group', 'individual', 'personalized')
    )
);

CREATE INDEX classroom_activities_session ON classroom_activities (session_id);

CREATE TABLE classroom_responses (
    response_id text PRIMARY KEY,
    activity_id text NOT NULL,
    session_id text NOT NULL,
    student_id text NOT NULL,
    participation_kind text NOT NULL,
    evidence_file_id text NOT NULL DEFAULT '',
    verdict text NOT NULL DEFAULT '',
    teacher_note text NOT NULL DEFAULT '',
    confirmed_by text NOT NULL DEFAULT '',
    confirmed_at timestamptz NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT classroom_responses_kind CHECK (
        participation_kind IN ('answered', 'observed_oral', 'watched')
    ),
    CONSTRAINT classroom_responses_verdict CHECK (
        verdict IN ('', 'correct', 'partial', 'incorrect', 'blank')
    ),
    CONSTRAINT classroom_responses_student UNIQUE (activity_id, student_id)
);

CREATE INDEX classroom_responses_session ON classroom_responses (session_id);

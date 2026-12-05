-- Optional exam scores and one teacher review per student and subject.
-- The runner holds pg_advisory_xact_lock. This file does not.

CREATE TABLE IF NOT EXISTS student_exam_scores (
    score_id text PRIMARY KEY,
    student_id text NOT NULL,
    subject_id text NOT NULL,
    source text NOT NULL,
    title text NOT NULL,
    score numeric(5,1) NOT NULL,
    max_score numeric(5,1) NOT NULL DEFAULT 100.0,
    taken_on text NOT NULL,
    recorded_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT student_exam_scores_source_known CHECK (source IN ('institution', 'school')),
    CONSTRAINT student_exam_scores_title_len CHECK (char_length(title) BETWEEN 1 AND 40),
    CONSTRAINT student_exam_scores_span CHECK (score >= 0 AND max_score > 0 AND score <= max_score AND max_score <= 300),
    CONSTRAINT student_exam_scores_day CHECK (taken_on ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
);

CREATE TABLE IF NOT EXISTS student_report_reviews (
    student_id text NOT NULL,
    subject_id text NOT NULL,
    teacher_rating smallint NULL,
    ability_scores jsonb NOT NULL DEFAULT '{}'::jsonb,
    strengths text NOT NULL DEFAULT '',
    weaknesses text NOT NULL DEFAULT '',
    suggestions text NOT NULL DEFAULT '',
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id, subject_id),
    CONSTRAINT student_report_reviews_rating CHECK (teacher_rating IS NULL OR teacher_rating BETWEEN 0 AND 100),
    CONSTRAINT student_report_reviews_text CHECK (
        char_length(strengths) <= 500
        AND char_length(weaknesses) <= 500
        AND char_length(suggestions) <= 500
    )
);

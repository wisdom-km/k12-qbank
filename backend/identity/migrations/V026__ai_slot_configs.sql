-- Institution AI slots. The key is ciphertext only. The runner holds the lock.
-- Down drops this table. Four built-in rows can be extended by later inserts.

CREATE TABLE IF NOT EXISTS ai_slot_configs (
    slot_key text PRIMARY KEY,
    enabled boolean NOT NULL DEFAULT false,
    provider text NOT NULL DEFAULT 'openai_compatible',
    base_url text NOT NULL DEFAULT '',
    model_name text NOT NULL DEFAULT '',
    key_mode text NOT NULL DEFAULT 'inherit_primary',
    api_key_ciphertext bytea NULL,
    api_key_nonce bytea NULL,
    api_key_hint text NOT NULL DEFAULT '',
    timeout_sec integer NOT NULL DEFAULT 30,
    confidence_threshold numeric(4,2) NULL,
    updated_by text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL,
    CONSTRAINT ai_slot_configs_provider_known CHECK (
        provider IN ('volcengine', 'openai_compatible', 'dashscope', 'deepseek', 'custom')
    ),
    CONSTRAINT ai_slot_configs_key_mode_known CHECK (
        key_mode IN ('inherit_primary', 'independent')
    ),
    CONSTRAINT ai_slot_configs_vision_independent CHECK (
        slot_key <> 'vision_grading' OR key_mode = 'independent'
    ),
    CONSTRAINT ai_slot_configs_timeout_range CHECK (timeout_sec >= 1 AND timeout_sec <= 120),
    CONSTRAINT ai_slot_configs_threshold_range CHECK (
        confidence_threshold IS NULL
        OR (confidence_threshold >= 0.10 AND confidence_threshold <= 0.99)
    ),
    CONSTRAINT ai_slot_configs_threshold_vision_only CHECK (
        slot_key = 'vision_grading' OR confidence_threshold IS NULL
    ),
    CONSTRAINT ai_slot_configs_key_pair CHECK (
        (api_key_ciphertext IS NULL AND api_key_nonce IS NULL)
        OR (api_key_ciphertext IS NOT NULL AND api_key_nonce IS NOT NULL)
    )
);

INSERT INTO ai_slot_configs (slot_key, key_mode, updated_at)
VALUES
    ('vision_grading', 'independent', now()),
    ('text_analysis', 'inherit_primary', now()),
    ('question_import', 'inherit_primary', now()),
    ('tutor_chat', 'inherit_primary', now())
ON CONFLICT (slot_key) DO NOTHING;

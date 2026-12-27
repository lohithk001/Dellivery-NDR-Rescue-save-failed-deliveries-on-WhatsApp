-- Initial PostgreSQL schema for Dellivery Rescue OS
-- Mirrors backend/app/db/models.py (SQLAlchemy 2.0)

CREATE TABLE IF NOT EXISTS brand_configs (
    id VARCHAR(64) PRIMARY KEY,
    brand_name VARCHAR(120) NOT NULL UNIQUE,
    tone VARCHAR(40) NOT NULL DEFAULT 'warm_concise',
    allowed_languages JSONB NOT NULL DEFAULT '["en","hi","hinglish","ta"]',
    allowed_actions JSONB NOT NULL DEFAULT '["reattempt","address_update","prepaid","rto"]',
    reminder_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    max_reminders INTEGER NOT NULL DEFAULT 1,
    escalation_policy VARCHAR(64) NOT NULL DEFAULT 'hand_to_ops_after_reminder',
    support_contact VARCHAR(120) NOT NULL DEFAULT 'Dellivery Ops Desk',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS shipments (
    id VARCHAR(64) PRIMARY KEY,
    awb VARCHAR(120) NOT NULL UNIQUE,
    ndr_id VARCHAR(120) NOT NULL UNIQUE,
    tms_tenant_hash VARCHAR(32),
    brand VARCHAR(120) NOT NULL DEFAULT 'Unknown',
    reason_code VARCHAR(64) NOT NULL,
    courier_remark TEXT NOT NULL DEFAULT '',
    attempt_no INTEGER NOT NULL DEFAULT 1,
    attempted_at TIMESTAMPTZ,
    payment_mode VARCHAR(32) NOT NULL DEFAULT 'COD',
    cod_amount INTEGER NOT NULL DEFAULT 0,
    customer_name VARCHAR(160) NOT NULL DEFAULT 'Customer',
    customer_phone VARCHAR(32) NOT NULL DEFAULT '',
    phone_hash VARCHAR(64) NOT NULL DEFAULT '',
    preferred_language VARCHAR(16),
    address_line1 TEXT NOT NULL DEFAULT '',
    address_landmark TEXT NOT NULL DEFAULT '',
    address_city VARCHAR(120) NOT NULL DEFAULT '',
    address_pincode VARCHAR(16) NOT NULL DEFAULT '',
    items_json JSONB NOT NULL DEFAULT '[]',
    status VARCHAR(48) NOT NULL DEFAULT 'OPEN',
    outcome VARCHAR(48),
    opted_out BOOLEAN NOT NULL DEFAULT FALSE,
    is_eval BOOLEAN NOT NULL DEFAULT FALSE,
    first_contacted_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_shipments_reason_code ON shipments (reason_code);
CREATE INDEX IF NOT EXISTS ix_shipments_status ON shipments (status);
CREATE INDEX IF NOT EXISTS ix_shipments_outcome ON shipments (outcome);
CREATE INDEX IF NOT EXISTS ix_shipments_phone_hash ON shipments (phone_hash);

CREATE TABLE IF NOT EXISTS conversations (
    id VARCHAR(64) PRIMARY KEY,
    shipment_id VARCHAR(64) NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    awb VARCHAR(120) NOT NULL,
    tms_tenant_hash VARCHAR(32),
    language VARCHAR(16) NOT NULL DEFAULT 'en',
    state VARCHAR(48) NOT NULL DEFAULT 'AWAITING_ACTION',
    owner VARCHAR(16) NOT NULL DEFAULT 'BOT',
    assigned_operator VARCHAR(120),
    pending_action JSONB,
    collected_data JSONB NOT NULL DEFAULT '{}',
    outcome VARCHAR(48),
    reminder_count INTEGER NOT NULL DEFAULT 0,
    reminder_sent_at TIMESTAMPTZ,
    opted_out BOOLEAN NOT NULL DEFAULT FALSE,
    is_eval BOOLEAN NOT NULL DEFAULT FALSE,
    eval_key_enc TEXT,
    last_customer_message_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_conversations_awb ON conversations (awb);
CREATE INDEX IF NOT EXISTS ix_conversations_state ON conversations (state);
CREATE INDEX IF NOT EXISTS ix_conversations_owner ON conversations (owner);

CREATE TABLE IF NOT EXISTS messages (
    id VARCHAR(64) PRIMARY KEY,
    conversation_id VARCHAR(64) NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender VARCHAR(16) NOT NULL,
    text TEXT NOT NULL,
    language VARCHAR(16) NOT NULL DEFAULT 'en',
    is_reminder BOOLEAN NOT NULL DEFAULT FALSE,
    operator_name VARCHAR(120),
    llm_model VARCHAR(64),
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_inr DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    metadata_json JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages (conversation_id);

CREATE TABLE IF NOT EXISTS timeline_events (
    id VARCHAR(64) PRIMARY KEY,
    shipment_id VARCHAR(64) NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    awb VARCHAR(120) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    actor VARCHAR(48) NOT NULL DEFAULT 'SYSTEM',
    execution_status VARCHAR(24) NOT NULL DEFAULT 'OK',
    correlation_id VARCHAR(64),
    metadata_json JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_timeline_events_shipment_id ON timeline_events (shipment_id);
CREATE INDEX IF NOT EXISTS ix_timeline_events_awb ON timeline_events (awb);

CREATE TABLE IF NOT EXISTS tms_operations (
    id VARCHAR(64) PRIMARY KEY,
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    shipment_id VARCHAR(64) NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    awb VARCHAR(120) NOT NULL,
    operation_type VARCHAR(32) NOT NULL,
    request_payload JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_http_status INTEGER,
    last_error TEXT,
    response_json JSONB,
    reconciled BOOLEAN NOT NULL DEFAULT FALSE,
    correlation_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_tms_operations_awb_type ON tms_operations (awb, operation_type);
CREATE INDEX IF NOT EXISTS ix_tms_operations_status ON tms_operations (status);

CREATE TABLE IF NOT EXISTS opt_outs (
    id VARCHAR(64) PRIMARY KEY,
    awb VARCHAR(120) NOT NULL,
    phone_hash VARCHAR(64) NOT NULL,
    reason VARCHAR(64) NOT NULL DEFAULT 'CUSTOMER_STOP',
    tms_synced BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_opt_outs_phone_hash ON opt_outs (phone_hash);

CREATE TABLE IF NOT EXISTS tms_request_logs (
    id VARCHAR(64) PRIMARY KEY,
    method VARCHAR(16) NOT NULL,
    path_pattern VARCHAR(120) NOT NULL,
    status_code INTEGER,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 1,
    correlation_id VARCHAR(64),
    error_summary VARCHAR(240),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS poller_cursors (
    id VARCHAR(64) PRIMARY KEY,
    last_page INTEGER NOT NULL DEFAULT 1,
    last_polled_at TIMESTAMPTZ,
    last_status VARCHAR(32) NOT NULL DEFAULT 'IDLE',
    last_error TEXT,
    events_ingested INTEGER NOT NULL DEFAULT 0
);

-- PulseGuard database schema

CREATE TABLE IF NOT EXISTS schema_versions (
    id SERIAL PRIMARY KEY,
    dataset VARCHAR(50) NOT NULL,
    version VARCHAR(20) NOT NULL,
    active_since TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset, version)
);

CREATE TABLE IF NOT EXISTS ingestion_logs (
    id SERIAL PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    record_count INTEGER DEFAULT 0,
    success BOOLEAN NOT NULL,
    validation_errors JSONB DEFAULT '[]'::jsonb,
    schema_version VARCHAR(20),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_ingestion_logs_source ON ingestion_logs (source, started_at DESC);

CREATE TABLE IF NOT EXISTS transit_positions (
    id SERIAL PRIMARY KEY,
    vehicle_id VARCHAR(100) NOT NULL,
    route_id VARCHAR(50),
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    position_timestamp TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_transit_positions_dedup ON transit_positions (vehicle_id, position_timestamp);
CREATE INDEX idx_transit_positions_ts ON transit_positions (position_timestamp DESC);

CREATE TABLE IF NOT EXISTS weather_observations (
    id SERIAL PRIMARY KEY,
    location VARCHAR(100),
    temperature DOUBLE PRECISION,
    humidity DOUBLE PRECISION,
    conditions TEXT,
    observed_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_weather_dedup ON weather_observations (location, observed_at);
CREATE INDEX idx_weather_observed_at ON weather_observations (observed_at DESC);

CREATE TABLE IF NOT EXISTS city_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(100) NOT NULL,
    category TEXT,
    description TEXT,
    status TEXT,
    created_date TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_city_events_event_id ON city_events (event_id);
CREATE INDEX idx_city_events_created ON city_events (created_date DESC);

CREATE TABLE IF NOT EXISTS sla_evaluations (
    id SERIAL PRIMARY KEY,
    dataset VARCHAR(50) NOT NULL,
    sla_type VARCHAR(50) NOT NULL,
    threshold DOUBLE PRECISION NOT NULL,
    observed_value DOUBLE PRECISION NOT NULL,
    passed BOOLEAN NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX idx_sla_evaluations_dataset ON sla_evaluations (dataset, sla_type, evaluated_at DESC);

CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    breach_evaluation_id INTEGER REFERENCES sla_evaluations (id),
    dataset VARCHAR(50) NOT NULL,
    category VARCHAR(50) NOT NULL,
    summary TEXT NOT NULL,
    suggested_action TEXT NOT NULL,
    confidence DOUBLE PRECISION,
    prompt_context TEXT,
    raw_model_output TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_incidents_dataset ON incidents (dataset, created_at DESC);

CREATE TABLE IF NOT EXISTS triage_logs (
    id SERIAL PRIMARY KEY,
    breach_evaluation_id INTEGER REFERENCES sla_evaluations (id),
    dataset VARCHAR(50) NOT NULL,
    prompt_context TEXT,
    raw_model_output TEXT,
    parsed_incident JSONB,
    success BOOLEAN NOT NULL,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed schema versions
INSERT INTO schema_versions (dataset, version) VALUES
    ('transit', '1.0.0'),
    ('weather', '1.0.0'),
    ('events', '1.0.0')
ON CONFLICT DO NOTHING;

-- 001_tb_catena_passports.sql
-- Таблицы Catena-X цифровых паспортов узлов и компонентов

CREATE TABLE IF NOT EXISTS tb_catena_part_passports (
    id VARCHAR(64) PRIMARY KEY,
    catena_id VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    category VARCHAR(64) NOT NULL, -- engine, hydraulics, chassis, axle, hitch, etc.
    condition VARCHAR(32) NOT NULL DEFAULT 'USED', -- NEW, REMAN, USED, SCRAP
    reman_status VARCHAR(32) NOT NULL DEFAULT 'NEEDS_INSPECTION', -- READY, NEEDS_INSPECTION, UNDER_REPAIR, DISCARD
    condition_percent NUMERIC(5,2) NOT NULL DEFAULT 80.0,
    reman_time_hours NUMERIC(6,2) NOT NULL DEFAULT 0.0,
    distance_km NUMERIC(6,2) NOT NULL DEFAULT 0.0,
    location VARCHAR(255) NOT NULL DEFAULT 'Двор',
    transfer_terms VARCHAR(32) NOT NULL DEFAULT 'дар', -- дар, бартер, выкуп, пай
    interfaces JSONB NOT NULL DEFAULT '{}'::jsonb,
    photos JSONB NOT NULL DEFAULT '[]'::jsonb,
    owner_node_id VARCHAR(64) NOT NULL,
    allocated_to_plan VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tb_passports_category ON tb_catena_part_passports(category);
CREATE INDEX IF NOT EXISTS idx_tb_passports_reman ON tb_catena_part_passports(reman_status);
CREATE INDEX IF NOT EXISTS idx_tb_passports_location ON tb_catena_part_passports(location);

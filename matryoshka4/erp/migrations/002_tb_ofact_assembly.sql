-- 002_tb_ofact_assembly.sql
-- Таблицы сборочных планов и рецептов техники по стандарту GVCS/OFacT

CREATE TABLE IF NOT EXISTS tb_ofact_plans (
    plan_id VARCHAR(64) PRIMARY KEY,
    target_model VARCHAR(128) NOT NULL, -- e.g. GVCS-LIFETRAC-V1
    status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', -- DRAFT, ALLOCATED, IN_PROGRESS, COMPLETED
    total_score NUMERIC(8,2) NOT NULL DEFAULT 0.0,
    total_reman_hours NUMERIC(8,2) NOT NULL DEFAULT 0.0,
    deficit_slots JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tb_ofact_allocations (
    allocation_id VARCHAR(64) PRIMARY KEY,
    plan_id VARCHAR(64) NOT NULL REFERENCES tb_ofact_plans(plan_id) ON DELETE CASCADE,
    slot_id VARCHAR(64) NOT NULL,
    passport_id VARCHAR(64) NOT NULL REFERENCES tb_catena_part_passports(id),
    compatibility_type VARCHAR(32) NOT NULL DEFAULT 'DIRECT',
    adapter_desc TEXT,
    ofact_score NUMERIC(6,2) NOT NULL,
    allocated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tb_allocations_plan ON tb_ofact_allocations(plan_id);

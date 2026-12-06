-- 003_tb_cooperation_lets.sql
-- Таблицы безденежной кооперации: Timebank, LETS (сумма=0), общий парк техники

CREATE TABLE IF NOT EXISTS tb_coop_members (
    member_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    node_id VARCHAR(64) NOT NULL,
    lets_balance NUMERIC(12,2) NOT NULL DEFAULT 0.0,
    timebank_hours NUMERIC(10,2) NOT NULL DEFAULT 0.0,
    karma_points NUMERIC(10,2) NOT NULL DEFAULT 0.0,
    shares_count INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tb_coop_lets_log (
    tx_id VARCHAR(64) PRIMARY KEY,
    sender_id VARCHAR(64) NOT NULL REFERENCES tb_coop_members(member_id),
    recv_id VARCHAR(64) NOT NULL REFERENCES tb_coop_members(member_id),
    amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tb_coop_tractor_fleet (
    tractor_id VARCHAR(64) PRIMARY KEY,
    model VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'AVAILABLE', -- AVAILABLE, IN_USE, MAINTENANCE
    total_hours_worked NUMERIC(10,2) NOT NULL DEFAULT 0.0,
    location VARCHAR(255) NOT NULL DEFAULT 'Цех-Главный'
);

CREATE TABLE IF NOT EXISTS tb_coop_reservations (
    reservation_id VARCHAR(64) PRIMARY KEY,
    member_id VARCHAR(64) NOT NULL REFERENCES tb_coop_members(member_id),
    tractor_id VARCHAR(64) NOT NULL REFERENCES tb_coop_tractor_fleet(tractor_id),
    hours_booked NUMERIC(6,2) NOT NULL,
    repair_fund_deducted NUMERIC(6,2) NOT NULL, -- 0.2 ч / 1.0 ч
    status VARCHAR(32) NOT NULL DEFAULT 'CONFIRMED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tb_coop_nodes (
    node_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL, -- цех, склад, двор, штаб
    public_key TEXT NOT NULL,
    address VARCHAR(255),
    version VARCHAR(32) NOT NULL DEFAULT '4.0',
    trust_level VARCHAR(32) NOT NULL DEFAULT 'INVITED',
    last_contact TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

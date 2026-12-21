-- =====================================================================
-- Project Tracking and MIS Automation System - database schema
-- PostgreSQL 14+
-- One live source of truth for contractor progress, approvals and open
-- issues across the 3 HT line diversions.
-- Run:  psql "$DATABASE_URL" -f sql/01_schema.sql
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS mis;
SET search_path TO mis;

-- ---------------------------------------------------------------------
-- Master (reference) tables
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS utility (
    utility_code   VARCHAR(10) PRIMARY KEY,          -- OPTCL, PGCIL, OGPTL
    utility_name   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contractor (
    contractor_id  SERIAL PRIMARY KEY,
    contractor_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS line (
    line_code      VARCHAR(5) PRIMARY KEY,            -- L1, L2, L3
    line_name      TEXT NOT NULL,
    voltage_kv     SMALLINT NOT NULL CHECK (voltage_kv > 0),
    length_km      NUMERIC(6,2) NOT NULL CHECK (length_km > 0),
    utility_code   VARCHAR(10) NOT NULL REFERENCES utility(utility_code),
    contractor_id  INT NOT NULL REFERENCES contractor(contractor_id)
);

CREATE TABLE IF NOT EXISTS activity (
    activity_code  VARCHAR(5) PRIMARY KEY,            -- FDN, ERC, STR
    activity_name  TEXT NOT NULL,
    unit           VARCHAR(10) NOT NULL,              -- Nos, Km
    sequence_no    SMALLINT NOT NULL
);

-- ---------------------------------------------------------------------
-- Plan: what has to be built, by when (from Baseline_Plan.xlsx)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS baseline_plan (
    line_code      VARCHAR(5)  NOT NULL REFERENCES line(line_code),
    activity_code  VARCHAR(5)  NOT NULL REFERENCES activity(activity_code),
    scope_qty      NUMERIC(10,2) NOT NULL CHECK (scope_qty > 0),
    planned_start  DATE NOT NULL,
    planned_finish DATE NOT NULL,
    weightage      NUMERIC(4,3) NOT NULL CHECK (weightage BETWEEN 0 AND 1),
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (line_code, activity_code),
    CHECK (planned_finish >= planned_start)
);

-- ---------------------------------------------------------------------
-- Facts
-- ---------------------------------------------------------------------
-- Contractor progress: one row per line x activity x day (from the 3 contractor DPRs)
CREATE TABLE IF NOT EXISTS daily_progress (
    line_code      VARCHAR(5)  NOT NULL REFERENCES line(line_code),
    activity_code  VARCHAR(5)  NOT NULL REFERENCES activity(activity_code),
    work_date      DATE NOT NULL,
    qty_done       NUMERIC(10,2) NOT NULL CHECK (qty_done >= 0),
    remarks        TEXT,
    source_file    TEXT NOT NULL,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (line_code, activity_code, work_date)
);

-- Hindrance (no-work) days reported by contractors
CREATE TABLE IF NOT EXISTS hindrance_log (
    line_code      VARCHAR(5)  NOT NULL REFERENCES line(line_code),
    work_date      DATE NOT NULL,
    reason         TEXT NOT NULL,
    source_file    TEXT NOT NULL,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (line_code, work_date)
);

-- Statutory / utility approvals (from Approvals_Tracker.xlsx)
CREATE TABLE IF NOT EXISTS approval (
    approval_id    VARCHAR(12) PRIMARY KEY,           -- APR-001 ...
    line_code      VARCHAR(5)  NOT NULL REFERENCES line(line_code),
    approval_type  TEXT NOT NULL,
    authority      TEXT NOT NULL,
    submitted_on   DATE NOT NULL,
    status         VARCHAR(15) NOT NULL
                   CHECK (status IN ('Pending','Under Review','Query Raised','Approved','Rejected')),
    approved_on    DATE,
    responsible    TEXT,
    remarks        TEXT,
    source_file    TEXT NOT NULL,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (approved_on IS NULL OR approved_on >= submitted_on)
);

-- Site issues (from Open_Issues_Log.xlsx)
CREATE TABLE IF NOT EXISTS issue (
    issue_id       VARCHAR(12) PRIMARY KEY,           -- ISS-001 ...
    line_code      VARCHAR(5)  NOT NULL REFERENCES line(line_code),
    raised_on      DATE NOT NULL,
    category       VARCHAR(20) NOT NULL,
    description    TEXT NOT NULL,
    owner          TEXT,
    status         VARCHAR(12) NOT NULL CHECK (status IN ('Open','In Progress','Closed')),
    closed_on      DATE,
    impact         VARCHAR(8)  CHECK (impact IN ('High','Medium','Low')),
    source_file    TEXT NOT NULL,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (closed_on IS NULL OR closed_on >= raised_on)
);

-- ---------------------------------------------------------------------
-- ETL audit trail
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS etl_run (
    run_id         SERIAL PRIMARY KEY,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    status         VARCHAR(10) NOT NULL DEFAULT 'RUNNING',  -- RUNNING / SUCCESS / FAILED
    message        TEXT
);

CREATE TABLE IF NOT EXISTS etl_file_log (
    run_id         INT NOT NULL REFERENCES etl_run(run_id),
    source_file    TEXT NOT NULL,
    rows_read      INT NOT NULL,
    rows_loaded    INT NOT NULL,
    rows_rejected  INT NOT NULL,
    PRIMARY KEY (run_id, source_file)
);

CREATE TABLE IF NOT EXISTS etl_reject (
    run_id         INT NOT NULL REFERENCES etl_run(run_id),
    source_file    TEXT NOT NULL,
    source_row     TEXT,
    reason         TEXT NOT NULL,
    raw_record     JSONB
);

CREATE INDEX IF NOT EXISTS ix_progress_date ON daily_progress(work_date);
CREATE INDEX IF NOT EXISTS ix_approval_open ON approval(status) WHERE status <> 'Approved';
CREATE INDEX IF NOT EXISTS ix_issue_open    ON issue(status)    WHERE status <> 'Closed';

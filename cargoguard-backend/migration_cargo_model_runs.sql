-- ============================================================
-- Model 2 (general cargo items) results
-- ============================================================
-- Adds ONE new table. Nothing existing is changed or removed.
--
--   cargo_model_runs   one row per scan: which Model 2 ran, the classes it
--                      knows, the invoice categories they map to, and its
--                      detections (JSON). Model 1 detections stay in the
--                      `detections` table; risk score and verdict are not
--                      affected by this table.
--
-- Safe to run more than once (IF NOT EXISTS everywhere).
-- Run it ONCE in the Supabase SQL editor before setting CARGO_MODEL_PATH.
-- Without it the backend still works; Model 2 results are just not saved.
-- ============================================================

CREATE TABLE IF NOT EXISTS cargo_model_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id UUID NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    model_name TEXT NOT NULL,
    class_names JSONB NOT NULL DEFAULT '[]',
    categories JSONB NOT NULL DEFAULT '[]',
    detections JSONB NOT NULL DEFAULT '[]',
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_cargo_model_runs_scan UNIQUE (scan_id),
    CONSTRAINT ck_cargo_model_runs_status CHECK (status IN ('completed', 'failed'))
);

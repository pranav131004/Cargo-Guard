-- ============================================================
-- Shipment lifecycle stages for X-ray scans (Step 1)
-- ============================================================
-- Adds to the scans table:
--   inspection_stage  BASELINE_INSPECTION | DESTINATION_INSPECTION | NULL
--   container_id      container that carried the shipment (NULL if none)
--
-- Additive only: no table, column or row is removed or changed.
-- Existing scans get NULL in both columns and keep working as before.
-- Safe to run more than once (every step checks first).
--
-- Run it ONCE in the Supabase SQL editor BEFORE starting the backend from
-- this branch (create_all never adds columns to existing tables, and the
-- backend will fail to read scans until these columns exist).
-- Needs the containers table (migration_container_management.sql).
-- ============================================================

ALTER TABLE scans ADD COLUMN IF NOT EXISTS inspection_stage TEXT;
ALTER TABLE scans ADD COLUMN IF NOT EXISTS container_id UUID;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_scans_inspection_stage'
    ) THEN
        ALTER TABLE scans
            ADD CONSTRAINT ck_scans_inspection_stage CHECK (
                inspection_stage IS NULL
                OR inspection_stage IN ('BASELINE_INSPECTION', 'DESTINATION_INSPECTION')
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_scans_container_id'
    ) THEN
        ALTER TABLE scans
            ADD CONSTRAINT fk_scans_container_id
            FOREIGN KEY (container_id) REFERENCES containers(id) ON DELETE SET NULL;
    END IF;
END $$;

-- Finding a shipment's first baseline scan quickly
CREATE INDEX IF NOT EXISTS idx_scans_shipment_stage
    ON scans (shipment_id, inspection_stage, uploaded_at);

CREATE INDEX IF NOT EXISTS idx_scans_container_id
    ON scans (container_id);

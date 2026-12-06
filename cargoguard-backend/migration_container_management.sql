
-- =====================================================
-- CARGOGUARD
-- Container Management Database Migration
-- Version 1
-- =====================================================

BEGIN;

-- 1. CONTAINERS
-- Stores physical and simulated container information.

CREATE TABLE IF NOT EXISTS containers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    container_number TEXT NOT NULL UNIQUE,
    container_type TEXT DEFAULT 'standard',
    seal_number TEXT,

    status TEXT NOT NULL DEFAULT 'registered',

    monitoring_mode TEXT NOT NULL DEFAULT 'simulated'
        CHECK (monitoring_mode IN ('real', 'simulated')),

    current_latitude NUMERIC,
    current_longitude NUMERIC,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- 2. CONTAINER-SHIPMENT ASSIGNMENTS
-- Maintains shipment assignment history.

CREATE TABLE IF NOT EXISTS container_shipments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    container_id UUID NOT NULL
        REFERENCES containers(id),

    shipment_id UUID NOT NULL
        REFERENCES shipments(id),

    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    released_at TIMESTAMPTZ,

    assignment_status TEXT NOT NULL DEFAULT 'active'
        CHECK (assignment_status IN ('active', 'completed'))
);

-- A container cannot have two active assignments.

CREATE UNIQUE INDEX IF NOT EXISTS
    uq_container_active_assignment
ON container_shipments(container_id)
WHERE released_at IS NULL;

CREATE INDEX IF NOT EXISTS
    idx_container_shipments_shipment
ON container_shipments(shipment_id);


-- 3. IOT DEVICES
-- Stores registered ESP32 devices.

CREATE TABLE IF NOT EXISTS iot_devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    device_id TEXT NOT NULL UNIQUE,

    container_id UUID
        REFERENCES containers(id),

    device_type TEXT NOT NULL DEFAULT 'ESP32',

    connection_status TEXT NOT NULL DEFAULT 'offline',

    last_seen_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS
    idx_iot_devices_container
ON iot_devices(container_id);


-- 4. EXTEND EXISTING SENSOR READINGS
-- Existing readings are preserved.

ALTER TABLE sensor_readings
    ADD COLUMN IF NOT EXISTS container_id UUID;

ALTER TABLE sensor_readings
    ADD COLUMN IF NOT EXISTS iot_device_id UUID;

ALTER TABLE sensor_readings
    ADD COLUMN IF NOT EXISTS data_source TEXT NOT NULL DEFAULT 'legacy';

ALTER TABLE sensor_readings
    ADD COLUMN IF NOT EXISTS data_quality TEXT NOT NULL DEFAULT 'unverified';


-- Add foreign keys only if they do not already exist.

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_sensor_readings_container'
    ) THEN
        ALTER TABLE sensor_readings
        ADD CONSTRAINT fk_sensor_readings_container
        FOREIGN KEY (container_id)
        REFERENCES containers(id);
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_sensor_readings_iot_device'
    ) THEN
        ALTER TABLE sensor_readings
        ADD CONSTRAINT fk_sensor_readings_iot_device
        FOREIGN KEY (iot_device_id)
        REFERENCES iot_devices(id);
    END IF;

END $$;

CREATE INDEX IF NOT EXISTS
    idx_sensor_readings_container
ON sensor_readings(container_id, recorded_at DESC);


-- 5. DIGITAL TWIN STATES
-- Stores the latest virtual container state.

CREATE TABLE IF NOT EXISTS digital_twin_states (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    container_id UUID NOT NULL UNIQUE
        REFERENCES containers(id),

    shipment_id UUID
        REFERENCES shipments(id),

    physical_status TEXT DEFAULT 'unknown',

    cargo_layout JSONB NOT NULL DEFAULT '{}'::jsonb,

    inspection_status TEXT DEFAULT 'pending',

    latest_scan_id UUID
        REFERENCES scans(id),

    risk_level TEXT DEFAULT 'unknown',

    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS
    idx_digital_twin_shipment
ON digital_twin_states(shipment_id);


COMMIT;

-- =====================================================
-- END OF CARGOGUARD MIGRATION
-- =====================================================

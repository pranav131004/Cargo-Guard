-- ============================================================
-- Sensor event history (Step 2b)
-- ============================================================
-- Adds two NEW tables. Nothing existing is changed or removed.
--
--   sensor_events                  one row per detected event (door opening,
--                                  limit broken, data gap, long stop), linked
--                                  to shipment + container, with GPS, severity
--                                  and a copy of the supporting readings
--   sensor_event_acknowledgements  officer acknowledgements / AUTHORISED
--                                  door openings (append-only history)
--
-- event_key is UNIQUE, so processing the same readings twice can never
-- store the same event twice.
--
-- Safe to run more than once (IF NOT EXISTS everywhere).
-- Run it ONCE in the Supabase SQL editor BEFORE starting the backend from
-- this branch. Needs: shipments, containers, officers tables.
-- ============================================================

CREATE TABLE IF NOT EXISTS sensor_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_key TEXT NOT NULL,
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    container_id UUID REFERENCES containers(id) ON DELETE SET NULL,
    anchor_reading_id UUID NOT NULL,          -- reading that started the event
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,                   -- ALERT | REVIEW
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    latitude NUMERIC,
    longitude NUMERIC,
    peak_value NUMERIC,
    message TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}',
    reading_ids JSONB NOT NULL DEFAULT '[]',  -- ids of all supporting readings
    readings JSONB NOT NULL DEFAULT '[]',     -- copy of their values (evidence)
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_sensor_events_event_key UNIQUE (event_key),
    CONSTRAINT ck_sensor_events_type CHECK (event_type IN (
        'DOOR_OPEN', 'HIGH_VIBRATION', 'HIGH_TILT', 'TEMPERATURE_ALERT',
        'HUMIDITY_ALERT', 'DATA_GAP', 'LONG_STOP'
    )),
    CONSTRAINT ck_sensor_events_severity CHECK (severity IN ('ALERT', 'REVIEW'))
);

CREATE INDEX IF NOT EXISTS idx_sensor_events_shipment
    ON sensor_events (shipment_id, started_at);
CREATE INDEX IF NOT EXISTS idx_sensor_events_container
    ON sensor_events (container_id, started_at);

CREATE TABLE IF NOT EXISTS sensor_event_acknowledgements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id UUID NOT NULL REFERENCES sensor_events(id) ON DELETE CASCADE,
    officer_id UUID NOT NULL REFERENCES officers(id),
    action TEXT NOT NULL,                     -- ACKNOWLEDGED | AUTHORISED
    remarks TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_sensor_event_ack_action CHECK (action IN ('ACKNOWLEDGED', 'AUTHORISED')),
    CONSTRAINT ck_sensor_event_ack_authorised_remarks CHECK (
        action <> 'AUTHORISED' OR length(trim(coalesce(remarks, ''))) >= 3
    )
);

CREATE INDEX IF NOT EXISTS idx_sensor_event_ack_event
    ON sensor_event_acknowledgements (event_id, created_at);

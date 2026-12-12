-- OPTIONAL performance migration: index sensor readings by shipment.
--
-- Why: sensor_readings only has idx_sensor_readings_container
-- (container_id, recorded_at). Queries by shipment (event detection, the
-- reading counts on the dashboard and reports, GET /shipments/{id}/sensor-readings)
-- scan the whole table, which grows by one row per second per ESP32.
--
-- Safe: adds an index only. No table, column or row is changed or deleted.
-- Run it once in the Supabase SQL editor. On a large table it can take a
-- few seconds; CONCURRENTLY keeps the table writable meanwhile (run this
-- statement on its own, not inside a transaction block).
--
-- Undo (only if ever needed):
--   DROP INDEX CONCURRENTLY IF EXISTS idx_sensor_readings_shipment;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_sensor_readings_shipment
    ON sensor_readings (shipment_id, recorded_at);

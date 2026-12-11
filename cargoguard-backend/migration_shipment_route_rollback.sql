-- ============================================================
-- ROLLBACK for migration_shipment_route.sql
-- ============================================================
-- Removes the optional planned-route columns and their constraint from
-- shipments. WARNING: deletes any planned routes entered. No other
-- shipment column is touched. Safe to run again (IF EXISTS everywhere).
-- ============================================================

ALTER TABLE shipments DROP CONSTRAINT IF EXISTS ck_shipments_route;
ALTER TABLE shipments DROP COLUMN IF EXISTS route_corridor_km;
ALTER TABLE shipments DROP COLUMN IF EXISTS route_destination_lon;
ALTER TABLE shipments DROP COLUMN IF EXISTS route_destination_lat;
ALTER TABLE shipments DROP COLUMN IF EXISTS route_origin_lon;
ALTER TABLE shipments DROP COLUMN IF EXISTS route_origin_lat;

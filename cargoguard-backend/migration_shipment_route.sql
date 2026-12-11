-- ============================================================
-- OPTIONAL planned route for GPS route-deviation checks  (FOR REVIEW)
-- ============================================================
-- Why: route deviation cannot be checked without a planned route, and
-- shipments only store origin/destination COUNTRY names. This adds an
-- optional origin point, destination point and allowed corridor width.
--
-- Adds 5 NULLABLE columns to the existing shipments table. Nothing is
-- removed and no route is invented for existing shipments: every existing
-- shipment keeps NULL here, which means "route monitoring unavailable".
--
--   route_origin_lat / route_origin_lon            decimal degrees
--   route_destination_lat / route_destination_lon  decimal degrees
--   route_corridor_km   allowed distance (km) from the straight
--                       origin->destination line before a deviation
--                       is considered
--
-- A route is either fully set (all 5 values) or not set (all NULL).
--
-- STATUS: prepared in Phase 2 for review only. The Phase 2 backend does
-- NOT read these columns, so it works whether or not this has been run.
-- The route-deviation rule that uses them is Phase 4.
-- Safe to run again (IF NOT EXISTS / constraint guarded).
-- Rollback: migration_shipment_route_rollback.sql
-- ============================================================

ALTER TABLE shipments ADD COLUMN IF NOT EXISTS route_origin_lat NUMERIC;
ALTER TABLE shipments ADD COLUMN IF NOT EXISTS route_origin_lon NUMERIC;
ALTER TABLE shipments ADD COLUMN IF NOT EXISTS route_destination_lat NUMERIC;
ALTER TABLE shipments ADD COLUMN IF NOT EXISTS route_destination_lon NUMERIC;
ALTER TABLE shipments ADD COLUMN IF NOT EXISTS route_corridor_km NUMERIC;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_shipments_route'
    ) THEN
        ALTER TABLE shipments ADD CONSTRAINT ck_shipments_route CHECK (
            (
                route_origin_lat IS NULL AND route_origin_lon IS NULL
                AND route_destination_lat IS NULL AND route_destination_lon IS NULL
                AND route_corridor_km IS NULL
            )
            OR (
                route_origin_lat BETWEEN -90 AND 90
                AND route_origin_lon BETWEEN -180 AND 180
                AND route_destination_lat BETWEEN -90 AND 90
                AND route_destination_lon BETWEEN -180 AND 180
                AND route_corridor_km > 0
            )
        );
    END IF;
END $$;

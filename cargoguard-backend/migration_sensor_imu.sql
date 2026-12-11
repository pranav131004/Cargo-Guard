-- ============================================================
-- Raw MPU6050 values and GPS validity on sensor readings
-- ============================================================
-- Adds 7 NULLABLE columns to the existing sensor_readings table.
-- No new table, nothing removed, existing rows stay valid (NULL in the
-- new columns = "not sent", e.g. readings from older devices).
--
--   accel_x, accel_y, accel_z   accelerometer, m/s^2 (Arduino "ax/ay/az")
--   gyro_x,  gyro_y,  gyro_z    gyroscope, degrees/second ("gx/gy/gz")
--   gps_valid                   true = GPS fix used, false = no fix
--                               (latitude/longitude are then NULL),
--                               NULL = device did not report it
--
-- vibration_level and tilt (existing columns) are now calculated by the
-- backend from accel_x/y/z when a device sends raw values.
--
-- Run ONCE in the Supabase SQL editor BEFORE starting the backend from
-- this branch: the backend reads these columns, and create_all never
-- adds columns to an existing table.
-- Safe to run again: IF NOT EXISTS everywhere.
-- Rollback: migration_sensor_imu_rollback.sql
-- ============================================================

ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS accel_x NUMERIC;
ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS accel_y NUMERIC;
ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS accel_z NUMERIC;
ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS gyro_x NUMERIC;
ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS gyro_y NUMERIC;
ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS gyro_z NUMERIC;
ALTER TABLE sensor_readings ADD COLUMN IF NOT EXISTS gps_valid BOOLEAN;

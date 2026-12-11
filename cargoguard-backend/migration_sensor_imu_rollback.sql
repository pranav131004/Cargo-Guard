-- ============================================================
-- ROLLBACK for migration_sensor_imu.sql
-- ============================================================
-- Removes the 7 columns added by migration_sensor_imu.sql.
--
-- WARNING: this DELETES the stored raw accelerometer / gyroscope values
-- and GPS-validity flags. vibration_level, tilt, latitude, longitude and
-- every other existing column are NOT touched.
--
-- Only run it if you also switch the backend back to a commit from
-- before migration_sensor_imu.sql (the newer backend reads these columns).
-- Consider exporting the data first, e.g.:
--   SELECT id, accel_x, accel_y, accel_z, gyro_x, gyro_y, gyro_z, gps_valid
--   FROM sensor_readings WHERE accel_x IS NOT NULL OR gps_valid IS NOT NULL;
-- Safe to run again: IF EXISTS everywhere.
-- ============================================================

ALTER TABLE sensor_readings DROP COLUMN IF EXISTS gps_valid;
ALTER TABLE sensor_readings DROP COLUMN IF EXISTS gyro_z;
ALTER TABLE sensor_readings DROP COLUMN IF EXISTS gyro_y;
ALTER TABLE sensor_readings DROP COLUMN IF EXISTS gyro_x;
ALTER TABLE sensor_readings DROP COLUMN IF EXISTS accel_z;
ALTER TABLE sensor_readings DROP COLUMN IF EXISTS accel_y;
ALTER TABLE sensor_readings DROP COLUMN IF EXISTS accel_x;

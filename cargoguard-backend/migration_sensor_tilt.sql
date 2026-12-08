-- Adds the ESP32 tilt value to sensor readings.
-- Run this ONCE in the Supabase SQL editor before starting the backend
-- from this branch (create_all never adds columns to existing tables).
-- Safe to run again: it does nothing if the column already exists.

ALTER TABLE sensor_readings
    ADD COLUMN IF NOT EXISTS tilt NUMERIC;

-- Adds the shipment_invoices table (invoice vs X-ray comparison, Phase 1).
-- Safe to run more than once. The backend also creates this table on
-- start-up (SQLAlchemy create_all), so running this by hand is optional.
-- Run in the Supabase SQL editor, or: psql "$DATABASE_URL" -f migration_shipment_invoices.sql

CREATE TABLE IF NOT EXISTS shipment_invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shipment_id UUID NOT NULL UNIQUE REFERENCES shipments(id) ON DELETE CASCADE,
    invoice_number TEXT,
    invoice_date TEXT,
    items JSONB NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

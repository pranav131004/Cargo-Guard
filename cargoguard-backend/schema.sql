-- ============================================================
-- CargoGuard Database Schema (PostgreSQL / Supabase)
-- ============================================================

-- Officers (system users)
CREATE TABLE officers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,           -- not used if Supabase Auth handles login
    role TEXT NOT NULL DEFAULT 'officer',  -- officer | admin
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Shipments (declared cargo/document info)
CREATE TABLE shipments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shipment_ref TEXT UNIQUE NOT NULL,        -- e.g. container/BOL number
    importer_name TEXT,
    exporter_name TEXT,
    origin_country TEXT,
    destination_country TEXT,
    declared_contents TEXT,                   -- free text from invoice/manifest
    declared_category TEXT,                   -- e.g. "electronics", "textiles"
    declared_weight_kg NUMERIC,
    declared_value NUMERIC,
    document_path TEXT,                       -- uploaded invoice/manifest file
    created_by UUID REFERENCES officers(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- X-ray scans linked to a shipment
CREATE TABLE scans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    image_path TEXT NOT NULL,
    uploaded_by UUID REFERENCES officers(id),
    status TEXT NOT NULL DEFAULT 'processing',  -- processing | completed | failed
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at TIMESTAMPTZ,
    -- Lifecycle stage (see migration_inspection_stages.sql). NULL = no stage.
    inspection_stage TEXT
        CONSTRAINT ck_scans_inspection_stage CHECK (
            inspection_stage IS NULL
            OR inspection_stage IN ('BASELINE_INSPECTION', 'DESTINATION_INSPECTION')
        ),
    -- Container that carried the shipment (containers table comes from
    -- migration_container_management.sql, so the foreign key is added there
    -- by migration_inspection_stages.sql).
    container_id UUID
);

-- AI detection results (one row per detected object)
CREATE TABLE detections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id UUID NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    item_label TEXT NOT NULL,          -- e.g. "firearm", "narcotics_package"
    confidence NUMERIC NOT NULL,       -- 0.0 - 1.0
    bbox_x NUMERIC NOT NULL,           -- normalized bounding box (0-1)
    bbox_y NUMERIC NOT NULL,
    bbox_width NUMERIC NOT NULL,
    bbox_height NUMERIC NOT NULL,
    is_prohibited BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Risk assessment result per shipment/scan
CREATE TABLE risk_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    scan_id UUID REFERENCES scans(id) ON DELETE CASCADE,
    risk_level TEXT NOT NULL,          -- low | medium | high | critical
    risk_score NUMERIC NOT NULL,       -- 0-100
    reasons JSONB NOT NULL DEFAULT '[]',        -- ["Undeclared item detected", ...]
    inconsistencies JSONB NOT NULL DEFAULT '[]', -- mismatches vs declared docs
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- SSIM comparison of a scan with a reference scan (supporting evidence only)
CREATE TABLE IF NOT EXISTS scan_comparisons (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id UUID NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    reference_scan_id UUID REFERENCES scans(id) ON DELETE SET NULL,
    reference_source TEXT NOT NULL,          -- uploaded | previous_scan | baseline_scan
    status TEXT NOT NULL,                    -- success | failed
    ssim_score NUMERIC,
    similarity_percentage NUMERIC,
    changed_region_count INTEGER,
    difference_regions JSONB NOT NULL DEFAULT '[]',
    was_resized BOOLEAN,
    highlighted_image_path TEXT,
    difference_map_path TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Shipment invoice (one per shipment; manual entry or OCR + Mistral)
CREATE TABLE IF NOT EXISTS shipment_invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shipment_id UUID NOT NULL UNIQUE REFERENCES shipments(id) ON DELETE CASCADE,
    invoice_number TEXT,
    invoice_date TEXT,
    items JSONB NOT NULL DEFAULT '[]',     -- [{"name"|"description", "quantity", "weight", "unit"}]
    source TEXT NOT NULL DEFAULT 'manual', -- manual | ocr
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Officer's final inspection decision (audit trail)
CREATE TABLE inspection_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    shipment_id UUID NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    officer_id UUID REFERENCES officers(id),
    decision TEXT NOT NULL,            -- cleared | flagged | seized | rejected
    notes TEXT,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Helpful indexes
CREATE INDEX idx_scans_shipment_id ON scans(shipment_id);
CREATE INDEX idx_detections_scan_id ON detections(scan_id);
CREATE INDEX idx_risk_shipment_id ON risk_assessments(shipment_id);
CREATE INDEX idx_history_shipment_id ON inspection_history(shipment_id);

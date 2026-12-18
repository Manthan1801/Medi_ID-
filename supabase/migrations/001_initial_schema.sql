-- =============================================================================
-- MEDI-ID Migration 001: Initial Relational Schema
-- Compatible with PostgreSQL 16 and Supabase PostgreSQL
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Canonical status enums
DO $$ BEGIN
    CREATE TYPE user_role_enum AS ENUM ('owner', 'pharmacist', 'regulator', 'platform_admin');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE batch_status_enum AS ENUM (
        'draft', 'processing', 'needs_review', 'verified',
        'rejected', 'expired', 'quarantined', 'recalled'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE movement_type_enum AS ENUM (
        'purchase', 'adjustment', 'transfer', 'dispense',
        'return', 'quarantine', 'expiry'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE ocr_job_status_enum AS ENUM (
        'processing', 'needs_review', 'confirmed', 'rejected', 'failed'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE schedule_code_enum AS ENUM ('OTC', 'H', 'H1', 'X', 'UNVERIFIED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE compliance_status_enum AS ENUM ('Compliant', 'Pending', 'Needs review', 'Exception');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE medi_id_status_enum AS ENUM ('active', 'revoked');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- 1. Organizations (Multi-tenant boundary)
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    licence_number TEXT NOT NULL,
    address TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT '',
    phone TEXT,
    email TEXT,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_sandbox BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. User Profiles (linked to Supabase auth.users or local auth)
CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT, -- NULL when managed exclusively by Supabase Auth
    full_name TEXT NOT NULL,
    phone TEXT,
    mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Organization Memberships
CREATE TABLE IF NOT EXISTS organization_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role user_role_enum NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, organization_id)
);

-- 4. Canonical Medicines Catalogue (product-level, separate from batch)
CREATE TABLE IF NOT EXISTS medicines (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_name TEXT NOT NULL,
    brand_name TEXT NOT NULL,
    generic_name TEXT,
    composition TEXT,
    strength_value NUMERIC(12, 3),
    strength_unit TEXT,
    dosage_form TEXT,
    manufacturer_name TEXT NOT NULL DEFAULT '',
    product_code TEXT,
    leaflet_summary TEXT,
    storage_instructions TEXT,
    warnings TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_medicines_brand ON medicines (LOWER(brand_name));
CREATE INDEX IF NOT EXISTS idx_medicines_generic ON medicines (LOWER(generic_name));

-- 5. OCR Jobs
CREATE TABLE IF NOT EXISTS ocr_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    uploader_id UUID NOT NULL REFERENCES profiles(id),
    file_path TEXT NOT NULL,
    device_used TEXT NOT NULL DEFAULT 'cpu',
    model_name TEXT NOT NULL DEFAULT 'paddleocr',
    model_version TEXT NOT NULL DEFAULT 'pp-ocrv4-pretrained',
    status ocr_job_status_enum NOT NULL DEFAULT 'processing',
    quality_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    validation_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    barcode_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    processing_ms INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_ocr_jobs_tenant ON ocr_jobs (tenant_id, created_at DESC);

-- 6. Medicine Batches (tenant-specific stock lots)
CREATE TABLE IF NOT EXISTS medicine_batches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    medicine_id UUID NOT NULL REFERENCES medicines(id),
    batch_number TEXT NOT NULL,
    manufacturer_name TEXT NOT NULL DEFAULT '',
    mfg_raw TEXT NOT NULL DEFAULT '',
    mfg_date DATE,
    exp_raw TEXT NOT NULL DEFAULT '',
    exp_date DATE NOT NULL,
    mrp NUMERIC(12, 2) NOT NULL DEFAULT 0,
    pack_size TEXT NOT NULL DEFAULT '10 tablets',
    supplier_name TEXT,
    schedule_code schedule_code_enum NOT NULL DEFAULT 'UNVERIFIED',
    schedule_rule_id UUID,
    status batch_status_enum NOT NULL DEFAULT 'needs_review',
    on_hand_qty INTEGER NOT NULL DEFAULT 0 CHECK (on_hand_qty >= 0),
    image_evidence_path TEXT,
    ocr_job_id UUID REFERENCES ocr_jobs(id),
    created_by UUID NOT NULL REFERENCES profiles(id),
    verified_by UUID REFERENCES profiles(id),
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, medicine_id, manufacturer_name, batch_number)
);

CREATE INDEX IF NOT EXISTS idx_batches_tenant_fefo
    ON medicine_batches (tenant_id, medicine_id, exp_date ASC)
    WHERE status = 'verified' AND on_hand_qty > 0;

-- 7. Batch Field Evidence (OCR provenance per field)
CREATE TABLE IF NOT EXISTS batch_field_evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    batch_id UUID NOT NULL REFERENCES medicine_batches(id) ON DELETE CASCADE,
    field_name TEXT NOT NULL,
    raw_text TEXT,
    normalized_value TEXT,
    confidence NUMERIC(5, 4),
    source_type TEXT NOT NULL DEFAULT 'ocr', -- ocr | barcode | manual | catalogue
    bounding_box JSONB,
    model_version TEXT,
    corrected_by UUID REFERENCES profiles(id),
    corrected_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Append-Only Inventory Movements Ledger
CREATE TABLE IF NOT EXISTS inventory_movements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    batch_id UUID NOT NULL REFERENCES medicine_batches(id),
    movement_type movement_type_enum NOT NULL,
    quantity_delta INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    reference_type TEXT, -- ocr_confirm | invoice | manual_adjustment | quarantine
    reference_id UUID,
    actor_id UUID NOT NULL REFERENCES profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_movements_batch ON inventory_movements (batch_id, created_at DESC);

-- 9. Versioned Schedule Rules Master (deterministic legal lookup)
CREATE TABLE IF NOT EXISTS schedule_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ingredient_or_product TEXT NOT NULL,
    normalized_key TEXT NOT NULL,
    schedule_code schedule_code_enum NOT NULL,
    jurisdiction TEXT NOT NULL DEFAULT 'IN',
    legal_citation TEXT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    requires_h1_register BOOLEAN NOT NULL DEFAULT FALSE,
    retention_years INTEGER NOT NULL DEFAULT 0,
    verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_schedule_rules_key ON schedule_rules (normalized_key, effective_from);

-- 10. Prescriptions (private restricted storage)
CREATE TABLE IF NOT EXISTS prescriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    patient_name TEXT NOT NULL,
    patient_phone TEXT,
    prescriber_name TEXT NOT NULL,
    prescriber_reg_no TEXT,
    prescriber_address TEXT NOT NULL DEFAULT '',
    file_path TEXT NOT NULL,
    file_mime TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'pending', -- pending | verified | rejected
    reviewed_by UUID REFERENCES profiles(id),
    reviewed_at TIMESTAMPTZ,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Invoices
CREATE TABLE IF NOT EXISTS invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    invoice_number TEXT NOT NULL,
    patient_name TEXT NOT NULL,
    patient_phone TEXT,
    subtotal NUMERIC(12, 2) NOT NULL DEFAULT 0,
    discount NUMERIC(12, 2) NOT NULL DEFAULT 0,
    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
    dispensed_by UUID NOT NULL REFERENCES profiles(id),
    prescription_id UUID REFERENCES prescriptions(id),
    dispensed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, invoice_number)
);

-- 12. Invoice Items
CREATE TABLE IF NOT EXISTS invoice_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    invoice_id UUID NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    medicine_id UUID NOT NULL REFERENCES medicines(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(12, 2) NOT NULL DEFAULT 0,
    line_total NUMERIC(12, 2) NOT NULL DEFAULT 0,
    schedule_code schedule_code_enum NOT NULL DEFAULT 'UNVERIFIED'
);

-- 13. Batch Allocations (exact invoice_item -> medicine_batch mapping)
CREATE TABLE IF NOT EXISTS batch_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    invoice_item_id UUID NOT NULL REFERENCES invoice_items(id) ON DELETE CASCADE,
    batch_id UUID NOT NULL REFERENCES medicine_batches(id),
    allocated_qty INTEGER NOT NULL CHECK (allocated_qty > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. MEDI-ID Public QR Records (hashed opaque token)
CREATE TABLE IF NOT EXISTS medi_id_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    medi_id_code TEXT UNIQUE NOT NULL,
    invoice_id UUID NOT NULL REFERENCES invoices(id),
    token_hash TEXT UNIQUE NOT NULL,
    status medi_id_status_enum NOT NULL DEFAULT 'active',
    revoked_at TIMESTAMPTZ,
    revoked_by UUID REFERENCES profiles(id),
    revocation_reason TEXT,
    scan_count INTEGER NOT NULL DEFAULT 0,
    last_scanned_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Schedule H1 Dispensing Register (Drugs Rules Rule 65(3)(h), 3-year retention)
CREATE TABLE IF NOT EXISTS h1_dispensing_register (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    invoice_id UUID NOT NULL REFERENCES invoices(id),
    invoice_item_id UUID NOT NULL REFERENCES invoice_items(id),
    batch_id UUID NOT NULL REFERENCES medicine_batches(id),
    prescription_id UUID REFERENCES prescriptions(id),
    dispensed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    prescriber_name TEXT NOT NULL,
    prescriber_address TEXT NOT NULL,
    prescriber_reg_no TEXT,
    patient_name TEXT NOT NULL,
    drug_name TEXT NOT NULL,
    quantity_supplied INTEGER NOT NULL CHECK (quantity_supplied > 0),
    compliance_status compliance_status_enum NOT NULL DEFAULT 'Pending',
    exception_reason TEXT,
    retention_until DATE NOT NULL,
    created_by UUID NOT NULL REFERENCES profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. Scoped Regulatory Grants
CREATE TABLE IF NOT EXISTS regulatory_grants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    regulator_user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    issuing_authority TEXT NOT NULL,
    scope_type TEXT NOT NULL DEFAULT 'h1_register',
    valid_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_until TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    approved_by UUID REFERENCES profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. Regulatory Report Snapshots
CREATE TABLE IF NOT EXISTS regulatory_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_code TEXT UNIQUE NOT NULL,
    tenant_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    generated_by UUID NOT NULL REFERENCES profiles(id),
    date_from DATE NOT NULL,
    date_to DATE NOT NULL,
    filters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    record_count INTEGER NOT NULL DEFAULT 0,
    exception_count INTEGER NOT NULL DEFAULT 0,
    sha256_digest TEXT NOT NULL,
    snapshot_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. Append-Only Audit Events
CREATE TABLE IF NOT EXISTS audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES organizations(id),
    actor_id UUID REFERENCES profiles(id),
    actor_role TEXT,
    action TEXT NOT NULL,
    object_type TEXT NOT NULL,
    object_id TEXT,
    reason TEXT,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_events_tenant ON audit_events (tenant_id, created_at DESC);

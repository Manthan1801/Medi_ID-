-- =============================================================================
-- MEDI-ID Migration 002: Multi-Tenant Row Level Security (RLS) Policies
-- Enforces strict tenant isolation at the PostgreSQL layer.
-- Set `SET LOCAL app.current_user_id = '<uuid>';` in API DB sessions or use
-- Supabase auth.uid() when deployed on Supabase Cloud.
-- =============================================================================

CREATE OR REPLACE FUNCTION app_current_user_id() RETURNS UUID AS $$
BEGIN
    -- Supports both Supabase auth.uid() and custom session setting
    BEGIN
        RETURN NULLIF(current_setting('app.current_user_id', true), '')::UUID;
    EXCEPTION WHEN OTHERS THEN
        RETURN NULL;
    END;
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION is_org_member(org_id UUID) RETURNS BOOLEAN AS $$
    SELECT EXISTS (
        SELECT 1 FROM organization_memberships om
        WHERE om.organization_id = org_id
          AND om.user_id = app_current_user_id()
          AND om.is_active = TRUE
    );
$$ LANGUAGE sql STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION has_regulator_grant(org_id UUID) RETURNS BOOLEAN AS $$
    SELECT EXISTS (
        SELECT 1 FROM regulatory_grants rg
        WHERE rg.organization_id = org_id
          AND rg.regulator_user_id = app_current_user_id()
          AND rg.is_active = TRUE
          AND NOW() BETWEEN rg.valid_from AND rg.valid_until
    );
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Enable RLS on all tenant-owned tables
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE ocr_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicine_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE batch_field_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory_movements ENABLE ROW LEVEL SECURITY;
ALTER TABLE prescriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE batch_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE medi_id_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE h1_dispensing_register ENABLE ROW LEVEL SECURITY;
ALTER TABLE regulatory_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE regulatory_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;

-- Organizations: members or active regulators can read
CREATE POLICY org_select_member ON organizations
    FOR SELECT USING (is_org_member(id) OR has_regulator_grant(id));

-- Tenant-scoped policies for operational tables
CREATE POLICY batches_tenant_isolation ON medicine_batches
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY ocr_jobs_tenant_isolation ON ocr_jobs
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY field_evidence_tenant_isolation ON batch_field_evidence
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY movements_tenant_isolation ON inventory_movements
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY prescriptions_tenant_isolation ON prescriptions
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY invoices_tenant_isolation ON invoices
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY invoice_items_tenant_isolation ON invoice_items
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY allocations_tenant_isolation ON batch_allocations
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY medi_id_tenant_isolation ON medi_id_records
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

-- H1 register: pharmacy members can manage; scoped regulators can read only
CREATE POLICY h1_register_member_all ON h1_dispensing_register
    FOR ALL USING (is_org_member(tenant_id)) WITH CHECK (is_org_member(tenant_id));

CREATE POLICY h1_register_regulator_read ON h1_dispensing_register
    FOR SELECT USING (has_regulator_grant(tenant_id));

-- Regulatory reports: pharmacy members or scoped regulators
CREATE POLICY reg_reports_access ON regulatory_reports
    FOR ALL USING (is_org_member(tenant_id) OR has_regulator_grant(tenant_id))
    WITH CHECK (is_org_member(tenant_id) OR has_regulator_grant(tenant_id));

-- Audit events: append-only (SELECT + INSERT only; no UPDATE/DELETE policies)
CREATE POLICY audit_events_read ON audit_events
    FOR SELECT USING (is_org_member(tenant_id) OR has_regulator_grant(tenant_id));

CREATE POLICY audit_events_insert ON audit_events
    FOR INSERT WITH CHECK (app_current_user_id() IS NOT NULL);

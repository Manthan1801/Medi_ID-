from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    licence_number: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    email: Mapped[Optional[str]] = mapped_column(String(200))
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (UniqueConstraint("user_id", "organization_id", name="uq_membership_user_org"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # owner | pharmacist | regulator | platform_admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    organization: Mapped["Organization"] = relationship("Organization", lazy="joined")


class Medicine(Base):
    __tablename__ = "medicines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    canonical_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    generic_name: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    composition: Mapped[Optional[str]] = mapped_column(Text)
    strength_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3))
    strength_unit: Mapped[Optional[str]] = mapped_column(String(40))
    dosage_form: Mapped[Optional[str]] = mapped_column(String(80))
    manufacturer_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    product_code: Mapped[Optional[str]] = mapped_column(String(120))
    leaflet_summary: Mapped[Optional[str]] = mapped_column(Text)
    storage_instructions: Mapped[Optional[str]] = mapped_column(Text)
    warnings: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class OcrJob(Base):
    __tablename__ = "ocr_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    uploader_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id"), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    device_used: Mapped[str] = mapped_column(String(32), default="cpu", nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), default="paddleocr", nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), default="pp-ocr-pretrained", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="processing", nullable=False)
    quality_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    extracted_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    validation_json: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    barcode_json: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    processing_ms: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class MedicineBatch(Base):
    __tablename__ = "medicine_batches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "medicine_id", "manufacturer_name", "batch_number", name="uq_tenant_med_maker_batch"),
        CheckConstraint("on_hand_qty >= 0", name="ck_batch_qty_non_negative"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    medicine_id: Mapped[str] = mapped_column(String(36), ForeignKey("medicines.id"), nullable=False, index=True)
    batch_number: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    mfg_raw: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    mfg_date: Mapped[Optional[date]] = mapped_column(Date)
    exp_raw: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    exp_date: Mapped[date] = mapped_column(Date, nullable=False)
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    pack_size: Mapped[str] = mapped_column(String(80), default="10 tablets", nullable=False)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(200))
    schedule_code: Mapped[str] = mapped_column(String(20), default="UNVERIFIED", nullable=False)
    schedule_rule_id: Mapped[Optional[str]] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    on_hand_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    image_evidence_path: Mapped[Optional[str]] = mapped_column(Text)
    ocr_job_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("ocr_jobs.id"))
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id"), nullable=False)
    verified_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("profiles.id"))
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    medicine: Mapped["Medicine"] = relationship("Medicine", lazy="joined")


class BatchFieldEvidence(Base):
    __tablename__ = "batch_field_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("medicine_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    normalized_value: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    source_type: Mapped[str] = mapped_column(String(32), default="ocr", nullable=False)
    bounding_box: Mapped[Optional[Any]] = mapped_column(JSON)
    model_version: Mapped[Optional[str]] = mapped_column(String(100))
    corrected_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("profiles.id"))
    corrected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("medicine_batches.id"), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(50))
    reference_id: Mapped[Optional[str]] = mapped_column(String(36))
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class ScheduleRule(Base):
    __tablename__ = "schedule_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ingredient_or_product: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_key: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    schedule_code: Mapped[str] = mapped_column(String(20), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(16), default="IN", nullable=False)
    legal_citation: Mapped[str] = mapped_column(Text, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[Optional[date]] = mapped_column(Date)
    requires_h1_register: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_years: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_name: Mapped[str] = mapped_column(String(200), nullable=False)
    patient_phone: Mapped[Optional[str]] = mapped_column(String(40))
    patient_email: Mapped[Optional[str]] = mapped_column(String(255))
    prescriber_name: Mapped[str] = mapped_column(String(200), nullable=False)
    prescriber_reg_no: Mapped[Optional[str]] = mapped_column(String(100))
    prescriber_address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_mime: Mapped[str] = mapped_column(String(80), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("profiles.id"))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    review_notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("tenant_id", "invoice_number", name="uq_tenant_invoice_no"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_number: Mapped[str] = mapped_column(String(80), nullable=False)
    patient_name: Mapped[str] = mapped_column(String(200), nullable=False)
    patient_phone: Mapped[Optional[str]] = mapped_column(String(40))
    patient_email: Mapped[Optional[str]] = mapped_column(String(255))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    dispensed_by: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id"), nullable=False)
    prescription_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prescriptions.id"))
    dispensed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    items: Mapped[list["InvoiceItem"]] = relationship("InvoiceItem", back_populates="invoice", lazy="selectin")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    medicine_id: Mapped[str] = mapped_column(String(36), ForeignKey("medicines.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    schedule_code: Mapped[str] = mapped_column(String(20), default="UNVERIFIED", nullable=False)

    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="items")
    medicine: Mapped["Medicine"] = relationship("Medicine", lazy="joined")
    allocations: Mapped[list["BatchAllocation"]] = relationship("BatchAllocation", back_populates="invoice_item", lazy="selectin")


class BatchAllocation(Base):
    __tablename__ = "batch_allocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    invoice_item_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoice_items.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("medicine_batches.id"), nullable=False)
    allocated_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    invoice_item: Mapped["InvoiceItem"] = relationship("InvoiceItem", back_populates="allocations")
    batch: Mapped["MedicineBatch"] = relationship("MedicineBatch", lazy="joined")


class MediIdRecord(Base):
    __tablename__ = "medi_id_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    medi_id_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("profiles.id"))
    revocation_reason: Mapped[Optional[str]] = mapped_column(Text)
    scan_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_scanned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    invoice: Mapped["Invoice"] = relationship("Invoice", lazy="joined")


class H1DispensingRegister(Base):
    __tablename__ = "h1_dispensing_register"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    invoice_item_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoice_items.id"), nullable=False)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("medicine_batches.id"), nullable=False)
    prescription_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("prescriptions.id"))
    dispensed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    prescriber_name: Mapped[str] = mapped_column(String(200), nullable=False)
    prescriber_address: Mapped[str] = mapped_column(Text, nullable=False)
    prescriber_reg_no: Mapped[Optional[str]] = mapped_column(String(100))
    patient_name: Mapped[str] = mapped_column(String(200), nullable=False)
    drug_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity_supplied: Mapped[int] = mapped_column(Integer, nullable=False)
    compliance_status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False)
    exception_reason: Mapped[Optional[str]] = mapped_column(Text)
    retention_until: Mapped[date] = mapped_column(Date, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class RegulatoryGrant(Base):
    __tablename__ = "regulatory_grants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    regulator_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    issuing_authority: Mapped[str] = mapped_column(String(200), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(64), default="h1_register", nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approved_by: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("profiles.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class RegulatoryReport(Base):
    __tablename__ = "regulatory_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    report_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    generated_by: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id"), nullable=False)
    date_from: Mapped[date] = mapped_column(Date, nullable=False)
    date_to: Mapped[date] = mapped_column(Date, nullable=False)
    filters_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    exception_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256_digest: Mapped[str] = mapped_column(String(128), nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("organizations.id"))
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("profiles.id"))
    actor_role: Mapped[Optional[str]] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    object_type: Mapped[str] = mapped_column(String(80), nullable=False)
    object_id: Mapped[Optional[str]] = mapped_column(String(80))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

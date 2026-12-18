from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field


# --- Auth & Onboarding ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class RegisterPharmacyRequest(BaseModel):
    pharmacy_name: str = Field(min_length=2, max_length=200)
    licence_number: str = Field(min_length=3, max_length=120)
    address: str = Field(min_length=4)
    city: str = ""
    state: str = ""
    phone: Optional[str] = None
    owner_name: str = Field(min_length=2, max_length=200)
    owner_email: EmailStr
    password: str = Field(min_length=8)


class UserMembershipOut(BaseModel):
    organization_id: str
    organization_name: str
    licence_number: str
    role: str
    is_sandbox: bool


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    full_name: str
    role: str
    organization_id: Optional[str] = None
    organization_name: Optional[str] = None
    memberships: List[UserMembershipOut] = []


# --- OCR & Stock Intake ---
class OcrFieldOut(BaseModel):
    raw_text: Optional[str] = None
    value: Optional[Any] = None
    confidence: float = 0.0
    source: str = "ocr"  # ocr | barcode | manual | catalogue
    status: str = "unresolved"  # candidate | unresolved | verified
    bounding_box: Optional[List[List[int]]] = None
    crop_data_url: Optional[str] = None


class OcrJobResponse(BaseModel):
    job_id: str
    status: str  # processing | needs_review | confirmed | rejected | failed
    device_used: str
    model: Dict[str, str]
    quality: Dict[str, Any]
    barcodes: List[Dict[str, Any]] = []
    fields: Dict[str, OcrFieldOut]
    schedule_preview: Dict[str, Any]
    validation_issues: List[str]
    requires_pharmacist_confirmation: bool = True
    can_commit: bool = False
    processing_ms: Optional[int] = None


class ConfirmOcrBatchRequest(BaseModel):
    brand_name: str = Field(min_length=1, max_length=255)
    generic_name: Optional[str] = None
    composition: Optional[str] = None
    strength_value: Optional[Decimal] = None
    strength_unit: Optional[str] = None
    dosage_form: Optional[str] = "Tablet"
    manufacturer_name: str = ""
    batch_number: str = Field(min_length=1, max_length=120)
    mfg_raw: str = ""
    exp_raw: str = Field(min_length=3, max_length=64)
    mrp: Decimal = Field(ge=0)
    pack_size: str = "10 tablets"
    quantity: int = Field(gt=0)
    supplier_name: Optional[str] = None
    schedule_override: Optional[str] = None  # Only used when schedule is UNVERIFIED and pharmacist confirms
    quarantine_if_expired: bool = False


class CreateBatchRequest(BaseModel):
    brand_name: str = Field(min_length=1, max_length=255)
    generic_name: Optional[str] = None
    composition: Optional[str] = None
    strength_value: Optional[Decimal] = None
    strength_unit: Optional[str] = None
    dosage_form: Optional[str] = "Tablet"
    manufacturer_name: str = ""
    batch_number: str = Field(min_length=1, max_length=120)
    mfg_raw: str = ""
    exp_raw: str = Field(min_length=3, max_length=64)
    mrp: Decimal = Field(ge=0)
    pack_size: str = "10 tablets"
    quantity: int = Field(gt=0)
    supplier_name: Optional[str] = None
    schedule_override: Optional[str] = None


class BatchOut(BaseModel):
    id: str
    medicine_id: str
    brand_name: str
    generic_name: Optional[str] = None
    composition: Optional[str] = None
    manufacturer_name: str
    batch_number: str
    mfg_raw: str
    mfg_date: Optional[date] = None
    exp_raw: str
    exp_date: date
    mrp: float
    pack_size: str
    schedule_code: str
    status: str
    on_hand_qty: int
    is_expired: bool
    is_near_expiry: bool
    ocr_job_id: Optional[str] = None
    created_at: datetime


# --- Dispensing & Billing ---
class DispenseBatchAllocationIn(BaseModel):
    batch_id: str
    allocated_qty: int = Field(gt=0)


class DispenseItemIn(BaseModel):
    medicine_id: str
    quantity: int = Field(gt=0)
    # Optional explicit batch allocations; if omitted, FEFO auto-allocates eligible batches
    allocations: Optional[List[DispenseBatchAllocationIn]] = None


class H1PrescriptionDetailsIn(BaseModel):
    prescription_id: Optional[str] = None
    prescriber_name: str = Field(min_length=2)
    prescriber_address: str = Field(min_length=3)
    prescriber_reg_no: Optional[str] = None


class CreateDispensingRequest(BaseModel):
    patient_name: str = Field(min_length=2, max_length=200)
    patient_phone: Optional[str] = None
    patient_email: Optional[str] = None
    discount: Decimal = Field(default=Decimal("0.00"), ge=0)
    items: List[DispenseItemIn] = Field(min_length=1)
    h1_details: Optional[H1PrescriptionDetailsIn] = None


class DispensingResponse(BaseModel):
    invoice_id: str
    invoice_number: str
    medi_id_id: str
    medi_id_code: str
    qr_token: str
    qr_url: str
    patient_phone: Optional[str] = None
    patient_email: Optional[str] = None
    email_sent: bool = False
    delivery_note: Optional[str] = None
    subtotal: float
    discount: float
    total_amount: float
    dispensed_at: datetime
    h1_register_created: bool
    allocations: List[Dict[str, Any]]


# --- Public Patient QR View (ZERO PII) ---
class PublicMedicineItemOut(BaseModel):
    brand_name: str
    generic_name: Optional[str] = None
    composition: Optional[str] = None
    dosage_form: Optional[str] = None
    manufacturer_name: str
    batch_number: str
    mfg_raw: str
    exp_raw: str
    exp_date: date
    pack_size: str
    quantity_dispensed: int
    schedule_code: str
    verification_status: str
    pack_image_url: Optional[str] = None
    leaflet_summary: Optional[str] = None
    storage_instructions: Optional[str] = None
    warnings: Optional[str] = None
    prescription_required_notice: Optional[str] = None
    side_effects_advisory: Optional[str] = None


class PublicMediIdResponse(BaseModel):
    medi_id_code: str
    status: str
    dispensed_at: datetime
    pharmacy_name: str
    pharmacy_city: str
    pharmacy_phone: Optional[str] = None
    medicines: List[PublicMedicineItemOut]
    traceability_notice: str


class RevokeQrRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


# --- Regulatory & Reports ---
class CreateReportRequest(BaseModel):
    organization_id: Optional[str] = None
    date_from: date
    date_to: date
    medicine_filter: Optional[str] = None
    status_filter: Optional[str] = None

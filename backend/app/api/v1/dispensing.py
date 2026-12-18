from __future__ import annotations

import asyncio
import logging
import secrets
import smtplib
from email.message import EmailMessage
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import AuthContext, record_audit_event, require_roles
from app.core.security import generate_opaque_qr_token
from app.core.storage import ALLOWED_PRESCRIPTION_MIMES, save_private_upload
from app.models.db_models import (
    BatchAllocation,
    H1DispensingRegister,
    InventoryMovement,
    Invoice,
    InvoiceItem,
    MediIdRecord,
    Medicine,
    MedicineBatch,
    Prescription,
)
from app.models.schemas import CreateDispensingRequest, DispensingResponse
from app.rules.fefo_engine import suggest_fefo_allocations
from app.rules.schedule_engine import resolve_schedule_for_medicine

router = APIRouter(tags=["Dispensing & Prescriptions"])
settings = get_settings()
logger = logging.getLogger(__name__)


def _resolve_public_base_url(request: Request) -> str:
    configured = settings.public_app_url.strip().rstrip("/")
    if configured and not configured.startswith(("http://localhost", "http://127.0.0.1")):
        return configured
    origin = request.headers.get("origin", "").strip().rstrip("/")
    if origin:
        return origin
    fwd_host = request.headers.get("x-forwarded-host", "").strip()
    if fwd_host:
        proto = request.headers.get("x-forwarded-proto", "https").split(",")[0].strip()
        return f"{proto}://{fwd_host.split(',')[0].strip()}"
    base = str(request.base_url).rstrip("/")
    if base and not base.startswith(("http://localhost:8000", "http://127.0.0.1:8000")):
        return base
    return configured or "http://localhost:5173"


def _send_bill_link_email_sync(
    to_email: str,
    *,
    patient_name: str,
    invoice_number: str,
    medi_id_code: str,
    qr_url: str,
) -> bool:
    if not settings.smtp_host or not to_email:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = f"Your MEDI-ID Digital Medicine Record ({medi_id_code})"
        msg["From"] = settings.smtp_from or settings.smtp_user or "no-reply@medi-id.local"
        msg["To"] = to_email
        msg.set_content(
            f"Hello {patient_name},\n\n"
            f"Your pharmacy bill ({invoice_number}) has been issued with a verified MEDI-ID Digital Medicine Record.\n\n"
            f"You can view your medicine details, batch numbers, expiry dates, and safety advisories anytime here "
            f"(same page as scanning the bill QR code):\n{qr_url}\n\n"
            f"MEDI-ID Reference: {medi_id_code}\n"
            f"— MEDI-ID Traceability Platform\n"
        )
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=8) as server:
            server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("Failed to send MEDI-ID email to %s: %s", to_email, exc)
        return False


@router.post("/prescriptions/upload", status_code=status.HTTP_201_CREATED)
async def upload_prescription(
    file: UploadFile = File(...),
    patient_name: str = Form(...),
    patient_phone: str = Form(default=""),
    prescriber_name: str = Form(...),
    prescriber_reg_no: str = Form(default=""),
    prescriber_address: str = Form(...),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    """Store prescription file privately. Status starts as 'pending' (never auto-approved on file selection)."""
    rel_path, mime, _raw = await save_private_upload(
        file,
        bucket="prescriptions",
        tenant_id=ctx.organization_id or "default",
        allowed_mimes=ALLOWED_PRESCRIPTION_MIMES,
    )
    pres = Prescription(
        tenant_id=ctx.organization_id,
        patient_name=patient_name.strip(),
        patient_phone=patient_phone.strip() or None,
        prescriber_name=prescriber_name.strip(),
        prescriber_reg_no=prescriber_reg_no.strip() or None,
        prescriber_address=prescriber_address.strip(),
        file_path=rel_path,
        file_mime=mime,
        verification_status="pending",
    )
    db.add(pres)
    await db.flush()

    await record_audit_event(
        db,
        action="prescription_uploaded",
        object_type="prescription",
        object_id=pres.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
    )
    await db.commit()
    return {
        "prescription_id": pres.id,
        "verification_status": pres.verification_status,
        "file_mime": pres.file_mime,
        "prescriber_name": pres.prescriber_name,
        "message": "Prescription stored privately. Pharmacist verification is required before completing Schedule H1 dispensing.",
    }


@router.post("/prescriptions/{prescription_id}/verify")
async def verify_prescription(
    prescription_id: str,
    decision: str = Form(default="verified"),  # verified | rejected
    notes: str = Form(default=""),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    if decision not in ("verified", "rejected"):
        raise HTTPException(status_code=422, detail={"error": {"code": "INVALID_DECISION", "message": "Decision must be 'verified' or 'rejected'.", "retryable": True}})

    res = await db.execute(
        select(Prescription).where(
            Prescription.id == prescription_id,
            Prescription.tenant_id == ctx.organization_id,
        )
    )
    pres = res.scalar_one_or_none()
    if not pres:
        raise HTTPException(status_code=404, detail={"error": {"code": "PRESCRIPTION_NOT_FOUND", "message": "Prescription not found.", "retryable": False}})

    pres.verification_status = decision
    pres.reviewed_by = ctx.user_id
    pres.reviewed_at = datetime.now(timezone.utc)
    pres.review_notes = notes.strip() or None

    await record_audit_event(
        db,
        action=f"prescription_{decision}",
        object_type="prescription",
        object_id=pres.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        reason=notes.strip() or None,
    )
    await db.commit()
    return {
        "prescription_id": pres.id,
        "verification_status": pres.verification_status,
        "reviewed_at": pres.reviewed_at.isoformat(),
    }


@router.post("/dispensing", response_model=DispensingResponse, status_code=status.HTTP_201_CREATED)
async def create_dispensing(
    payload: CreateDispensingRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    """Atomic dispensing transaction:
    1. Validate eligible non-expired batches & allocate exact quantities (FEFO or pharmacist-confirmed).
    2. Enforce effective-date Schedule H1 rule master & prescription/register requirements.
    3. Deduct stock non-negatively, write invoice, invoice_items, batch_allocations,
       append-only inventory_movements, h1_dispensing_register, and hashed opaque MEDI-ID QR token.
    """
    today = date.today()
    now = datetime.now(timezone.utc)

    # Resolve all line items & schedules first
    resolved_lines: List[Dict[str, Any]] = []
    requires_h1 = False
    subtotal = Decimal("0.00")

    for item_in in payload.items:
        med_res = await db.execute(select(Medicine).where(Medicine.id == item_in.medicine_id))
        medicine = med_res.scalar_one_or_none()
        if not medicine:
            raise HTTPException(status_code=404, detail={"error": {"code": "MEDICINE_NOT_FOUND", "message": f"Medicine {item_in.medicine_id} not found.", "retryable": False}})

        # Fetch all tenant batches for this medicine (with FOR UPDATE on PostgreSQL)
        b_stmt = select(MedicineBatch).where(
            MedicineBatch.tenant_id == ctx.organization_id,
            MedicineBatch.medicine_id == medicine.id,
        )
        if not settings.database_url.startswith("sqlite"):
            b_stmt = b_stmt.with_for_update()
        batches = (await db.execute(b_stmt)).scalars().all()
        batch_map = {b.id: b for b in batches}

        # Determine exact batch allocations
        line_allocs: List[tuple[MedicineBatch, int]] = []
        if item_in.allocations:
            total_alloc = sum(a.allocated_qty for a in item_in.allocations)
            if total_alloc != item_in.quantity:
                raise HTTPException(
                    status_code=422,
                    detail={"error": {"code": "ALLOCATION_MISMATCH", "message": "Allocated batch quantities must equal requested line quantity.", "retryable": True}},
                )
            for a in item_in.allocations:
                b = batch_map.get(a.batch_id)
                if not b or b.status != "verified" or b.exp_date < today:
                    raise HTTPException(
                        status_code=422,
                        detail={"error": {"code": "INELIGIBLE_BATCH", "message": "Selected batch is expired, quarantined, or unavailable.", "retryable": False}},
                    )
                if b.on_hand_qty < a.allocated_qty:
                    raise HTTPException(
                        status_code=409,
                        detail={"error": {"code": "INSUFFICIENT_STOCK", "message": f"Insufficient stock in batch {b.batch_number}.", "retryable": False}},
                    )
                line_allocs.append((b, a.allocated_qty))
        else:
            suggestions, shortfall = suggest_fefo_allocations(batches, item_in.quantity, as_of_date=today)
            if shortfall > 0:
                raise HTTPException(
                    status_code=409,
                    detail={"error": {"code": "INSUFFICIENT_STOCK", "message": f"Insufficient non-expired stock for {medicine.brand_name} (shortfall: {shortfall}).", "retryable": False}},
                )
            for s in suggestions:
                line_allocs.append((batch_map[s.batch_id], s.suggested_qty))

        # Check effective-date schedule rule master
        sched = await resolve_schedule_for_medicine(
            db,
            medicine_name=medicine.brand_name,
            generic_name=medicine.generic_name,
            composition=medicine.composition,
            as_of_date=today,
        )
        effective_schedule = sched.schedule_code if sched.verified else line_allocs[0][0].schedule_code
        if effective_schedule == "H1" or sched.requires_h1_register:
            requires_h1 = True

        unit_price = line_allocs[0][0].mrp
        line_total = unit_price * item_in.quantity
        subtotal += line_total

        resolved_lines.append({
            "medicine": medicine,
            "quantity": item_in.quantity,
            "unit_price": unit_price,
            "line_total": line_total,
            "schedule_code": effective_schedule,
            "requires_h1": effective_schedule == "H1" or sched.requires_h1_register,
            "allocations": line_allocs,
        })

    # Enforce Schedule H1 compliance requirements before committing
    verified_prescription: Prescription | None = None
    if requires_h1:
        if not payload.h1_details:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": {
                        "code": "H1_COMPLIANCE_REQUIRED",
                        "message": "Schedule H1 medicine detected. Prescriber details and verified prescription are required before dispensing.",
                        "retryable": True,
                    }
                },
            )
        if payload.h1_details.prescription_id:
            pres_res = await db.execute(
                select(Prescription).where(
                    Prescription.id == payload.h1_details.prescription_id,
                    Prescription.tenant_id == ctx.organization_id,
                )
            )
            verified_prescription = pres_res.scalar_one_or_none()
            if not verified_prescription or verified_prescription.verification_status != "verified":
                raise HTTPException(
                    status_code=422,
                    detail={
                        "error": {
                            "code": "PRESCRIPTION_NOT_VERIFIED",
                            "message": "Prescription must be explicitly verified by a pharmacist before completing Schedule H1 dispensing.",
                            "retryable": True,
                        }
                    },
                )

    total_amount = max(Decimal("0.00"), subtotal - payload.discount)
    invoice_number = f"INV-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    medi_id_code = f"MID-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
    raw_token, token_hash = generate_opaque_qr_token()

    invoice = Invoice(
        tenant_id=ctx.organization_id,
        invoice_number=invoice_number,
        patient_name=payload.patient_name.strip(),
        patient_phone=payload.patient_phone.strip() if payload.patient_phone else None,
        patient_email=payload.patient_email.strip() if payload.patient_email else None,
        subtotal=subtotal,
        discount=payload.discount,
        total_amount=total_amount,
        dispensed_by=ctx.user_id,
        prescription_id=verified_prescription.id if verified_prescription else None,
        dispensed_at=now,
    )
    db.add(invoice)
    await db.flush()

    alloc_summaries: List[Dict[str, Any]] = []
    h1_created = False

    for line in resolved_lines:
        inv_item = InvoiceItem(
            tenant_id=ctx.organization_id,
            invoice_id=invoice.id,
            medicine_id=line["medicine"].id,
            quantity=line["quantity"],
            unit_price=line["unit_price"],
            line_total=line["line_total"],
            schedule_code=line["schedule_code"],
        )
        db.add(inv_item)
        await db.flush()

        for batch, alloc_qty in line["allocations"]:
            batch.on_hand_qty -= alloc_qty
            db.add(
                BatchAllocation(
                    tenant_id=ctx.organization_id,
                    invoice_item_id=inv_item.id,
                    batch_id=batch.id,
                    allocated_qty=alloc_qty,
                )
            )
            db.add(
                InventoryMovement(
                    tenant_id=ctx.organization_id,
                    batch_id=batch.id,
                    movement_type="dispense",
                    quantity_delta=-alloc_qty,
                    reason=f"Dispensed on invoice {invoice_number}",
                    reference_type="invoice",
                    reference_id=invoice.id,
                    actor_id=ctx.user_id,
                )
            )
            alloc_summaries.append({
                "medicine": line["medicine"].brand_name,
                "batch_id": batch.id,
                "batch_number": batch.batch_number,
                "exp_date": batch.exp_date.isoformat(),
                "allocated_qty": alloc_qty,
                "schedule_code": line["schedule_code"],
            })

            if line["requires_h1"] and payload.h1_details:
                # Drugs Rules Rule 65(3)(h): 3-year retention
                compliance_status = "Compliant" if verified_prescription else "Needs review"
                exception_reason = None if verified_prescription else "Prescription document not attached/verified"
                db.add(
                    H1DispensingRegister(
                        tenant_id=ctx.organization_id,
                        invoice_id=invoice.id,
                        invoice_item_id=inv_item.id,
                        batch_id=batch.id,
                        prescription_id=verified_prescription.id if verified_prescription else None,
                        dispensed_at=now,
                        prescriber_name=payload.h1_details.prescriber_name.strip(),
                        prescriber_address=payload.h1_details.prescriber_address.strip(),
                        prescriber_reg_no=payload.h1_details.prescriber_reg_no,
                        patient_name=payload.patient_name.strip(),
                        drug_name=line["medicine"].brand_name,
                        quantity_supplied=alloc_qty,
                        compliance_status=compliance_status,
                        exception_reason=exception_reason,
                        retention_until=today + timedelta(days=365 * 3),
                        created_by=ctx.user_id,
                    )
                )
                h1_created = True

    medi_record = MediIdRecord(
        tenant_id=ctx.organization_id,
        medi_id_code=medi_id_code,
        invoice_id=invoice.id,
        token_hash=token_hash,
        status="active",
    )
    db.add(medi_record)
    await db.flush()

    await record_audit_event(
        db,
        action="dispensing_completed",
        object_type="invoice",
        object_id=invoice.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        metadata={
            "invoice_number": invoice_number,
            "medi_id_code": medi_id_code,
            "h1_register_created": h1_created,
            "allocation_count": len(alloc_summaries),
        },
    )
    await db.commit()

    qr_url = f"{_resolve_public_base_url(request)}/m/{raw_token}"
    clean_email = payload.patient_email.strip() if payload.patient_email else None
    clean_phone = payload.patient_phone.strip() if payload.patient_phone else None
    email_sent = False
    delivery_note = None
    if clean_email:
        if settings.smtp_host:
            email_sent = await asyncio.to_thread(
                _send_bill_link_email_sync,
                clean_email,
                patient_name=payload.patient_name.strip(),
                invoice_number=invoice.invoice_number,
                medi_id_code=medi_id_code,
                qr_url=qr_url,
            )
            delivery_note = (
                f"Digital bill link emailed to {clean_email}."
                if email_sent
                else f"SMTP delivery failed; use the Email/SMS buttons below to share the link with {clean_email}."
            )
        else:
            delivery_note = "Use the Email, SMS, or WhatsApp buttons below to send the direct bill link to the patient."

    return DispensingResponse(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        medi_id_id=medi_record.id,
        medi_id_code=medi_id_code,
        qr_token=raw_token,
        qr_url=qr_url,
        patient_phone=clean_phone,
        patient_email=clean_email,
        email_sent=email_sent,
        delivery_note=delivery_note,
        subtotal=float(subtotal),
        discount=float(payload.discount),
        total_amount=float(total_amount),
        dispensed_at=now,
        h1_register_created=h1_created,
        allocations=alloc_summaries,
    )

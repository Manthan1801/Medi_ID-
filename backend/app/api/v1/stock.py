from __future__ import annotations

import asyncio
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AuthContext, record_audit_event, require_roles
from app.core.storage import ALLOWED_IMAGE_MIMES, save_private_upload
from app.models.db_models import (
    BatchFieldEvidence,
    InventoryMovement,
    Medicine,
    MedicineBatch,
    OcrJob,
)
from app.models.schemas import BatchOut, ConfirmOcrBatchRequest, OcrFieldOut, OcrJobResponse
from app.rules.date_parser import check_date_validation, parse_pack_date
from app.rules.schedule_engine import resolve_schedule_for_medicine

# Allow in-process import of ai-service modules for local/single-host deployment
AI_SERVICE_DIR = str(Path(__file__).resolve().parents[4] / "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

from pipeline import run_medicine_ocr_pipeline  # noqa: E402
from runtime.device_manager import get_worker_pool  # noqa: E402

router = APIRouter(prefix="/stock", tags=["OCR Stock Intake"])


def _format_ocr_response(job: OcrJob, schedule_preview: Dict[str, Any]) -> OcrJobResponse:
    fields_out: Dict[str, OcrFieldOut] = {}
    for key, val in (job.extracted_json or {}).items():
        if isinstance(val, dict):
            fields_out[key] = OcrFieldOut(**val)

    critical_unresolved = any(
        issue in (job.validation_json or [])
        for issue in ("medicine_name_unresolved", "batch_number_unresolved", "expiry_date_unresolved", "expiry_date_in_past")
    )
    return OcrJobResponse(
        job_id=job.id,
        status=job.status,
        device_used=job.device_used,
        model={"name": job.model_name, "version": job.model_version, "device": job.device_used},
        quality=job.quality_json or {},
        barcodes=job.barcode_json or [],
        fields=fields_out,
        schedule_preview=schedule_preview,
        validation_issues=list(job.validation_json or []),
        requires_pharmacist_confirmation=True,
        can_commit=not critical_unresolved,
        processing_ms=job.processing_ms,
    )


@router.post("/scan", response_model=OcrJobResponse, status_code=status.HTTP_201_CREATED)
async def scan_medicine_pack(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    rel_path, _mime, raw_bytes = await save_private_upload(
        file,
        bucket="ocr_uploads",
        tenant_id=ctx.organization_id or "default",
        allowed_mimes=ALLOWED_IMAGE_MIMES,
    )

    # Offload CPU/GPU OCR inference to bounded worker pool so FastAPI event loop stays responsive
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        get_worker_pool(),
        lambda: run_medicine_ocr_pipeline(raw_bytes, date_parser_fn=parse_pack_date),
    )

    fields = result.get("fields", {})
    med_name = (fields.get("medicine_name") or {}).get("value") or (fields.get("medicine_name") or {}).get("raw_text")
    gen_name = (fields.get("generic_name") or {}).get("value") or (fields.get("generic_name") or {}).get("raw_text")

    sched = await resolve_schedule_for_medicine(db, medicine_name=med_name, generic_name=gen_name)
    validation_issues = list(result.get("validation_issues", []))
    if not sched.verified:
        validation_issues.append("schedule_not_verified")

    model_info = result.get("model", {})
    job = OcrJob(
        tenant_id=ctx.organization_id,
        uploader_id=ctx.user_id,
        file_path=rel_path,
        device_used=result.get("device_used", "cpu"),
        model_name=model_info.get("name", "paddleocr"),
        model_version=model_info.get("version", "pretrained"),
        status=result.get("status", "needs_review"),
        quality_json=result.get("quality", {}),
        extracted_json=fields,
        validation_json=sorted(set(validation_issues)),
        barcode_json=result.get("barcodes", []),
        processing_ms=result.get("processing_ms"),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.flush()

    await record_audit_event(
        db,
        action="ocr_stock_scan",
        object_type="ocr_job",
        object_id=job.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        metadata={
            "device": job.device_used,
            "model_version": job.model_version,
            "validation_issues": job.validation_json,
        },
    )
    await db.commit()

    schedule_preview = {
        "schedule_code": sched.schedule_code,
        "verified": sched.verified,
        "requires_h1_register": sched.requires_h1_register,
        "legal_citation": sched.legal_citation,
        "message": sched.message,
    }
    return _format_ocr_response(job, schedule_preview)


@router.get("/scan/{job_id}", response_model=OcrJobResponse)
async def get_ocr_job(
    job_id: str,
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(OcrJob).where(OcrJob.id == job_id, OcrJob.tenant_id == ctx.organization_id)
    )
    job = res.scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "OCR_JOB_NOT_FOUND", "message": "OCR job not found.", "retryable": False}},
        )

    med_name = ((job.extracted_json or {}).get("medicine_name") or {}).get("value")
    sched = await resolve_schedule_for_medicine(db, medicine_name=med_name)
    schedule_preview = {
        "schedule_code": sched.schedule_code,
        "verified": sched.verified,
        "requires_h1_register": sched.requires_h1_register,
        "legal_citation": sched.legal_citation,
        "message": sched.message,
    }
    return _format_ocr_response(job, schedule_preview)


@router.post("/scan/{job_id}/confirm", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
async def confirm_ocr_batch(
    job_id: str,
    payload: ConfirmOcrBatchRequest,
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(OcrJob).where(OcrJob.id == job_id, OcrJob.tenant_id == ctx.organization_id)
    )
    job = res.scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "OCR_JOB_NOT_FOUND", "message": "OCR job not found.", "retryable": False}},
        )
    if job.status == "confirmed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": {"code": "OCR_JOB_ALREADY_CONFIRMED", "message": "This OCR scan has already been committed to inventory.", "retryable": False}},
        )

    parsed_exp = parse_pack_date(payload.exp_raw, is_expiry=True)
    parsed_mfg = parse_pack_date(payload.mfg_raw, is_expiry=False) if payload.mfg_raw else None

    if parsed_exp.resolved_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": {"code": "INVALID_EXPIRY_DATE", "message": "Expiry date could not be parsed. Use formats like JAN/2028 or 2028-01.", "field": "exp_raw", "retryable": True}},
        )

    date_issues = check_date_validation(
        parsed_mfg.resolved_date if parsed_mfg else None,
        parsed_exp.resolved_date,
    )
    if "date_conflict_mfg_after_exp" in date_issues:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": {"code": "DATE_CONFLICT", "message": "Manufacturing date cannot be after expiry date.", "field": "mfg_raw", "retryable": True}},
        )

    is_expired = "expiry_date_in_past" in date_issues
    if is_expired and not payload.quarantine_if_expired:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": {
                    "code": "EXPIRED_STOCK_BLOCKED",
                    "message": "This batch appears expired. It cannot be added as saleable stock. Mark quarantine_if_expired=true to log as quarantined.",
                    "field": "exp_raw",
                    "retryable": True,
                }
            },
        )

    # Deterministic schedule lookup (never AI-only)
    sched = await resolve_schedule_for_medicine(
        db,
        medicine_name=payload.brand_name,
        generic_name=payload.generic_name,
        composition=payload.composition,
    )
    final_schedule = sched.schedule_code
    if not sched.verified:
        if payload.schedule_override in ("OTC", "H", "H1", "X"):
            final_schedule = payload.schedule_override
        else:
            final_schedule = "UNVERIFIED"

    # Find or create canonical Medicine product
    med_res = await db.execute(
        select(Medicine).where(
            Medicine.brand_name == payload.brand_name.strip(),
            Medicine.manufacturer_name == payload.manufacturer_name.strip(),
        )
    )
    medicine = med_res.scalar_one_or_none()
    if not medicine:
        medicine = Medicine(
            canonical_name=payload.brand_name.strip(),
            brand_name=payload.brand_name.strip(),
            generic_name=payload.generic_name,
            composition=payload.composition,
            strength_value=payload.strength_value,
            strength_unit=payload.strength_unit,
            dosage_form=payload.dosage_form,
            manufacturer_name=payload.manufacturer_name.strip(),
        )
        db.add(medicine)
        await db.flush()

    # Check composite uniqueness (tenant + medicine + manufacturer + batch_number)
    dup_res = await db.execute(
        select(MedicineBatch).where(
            MedicineBatch.tenant_id == ctx.organization_id,
            MedicineBatch.medicine_id == medicine.id,
            MedicineBatch.manufacturer_name == payload.manufacturer_name.strip(),
            MedicineBatch.batch_number == payload.batch_number.strip(),
        )
    )
    if dup_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "DUPLICATE_BATCH",
                    "message": f"Batch '{payload.batch_number}' for '{payload.brand_name}' already exists in inventory.",
                    "field": "batch_number",
                    "retryable": False,
                }
            },
        )

    batch_status = "quarantined" if is_expired else "verified"
    batch = MedicineBatch(
        tenant_id=ctx.organization_id,
        medicine_id=medicine.id,
        batch_number=payload.batch_number.strip(),
        manufacturer_name=payload.manufacturer_name.strip(),
        mfg_raw=payload.mfg_raw.strip(),
        mfg_date=parsed_mfg.resolved_date if parsed_mfg else None,
        exp_raw=payload.exp_raw.strip(),
        exp_date=parsed_exp.resolved_date,
        mrp=payload.mrp,
        pack_size=payload.pack_size.strip(),
        supplier_name=payload.supplier_name,
        schedule_code=final_schedule,
        schedule_rule_id=sched.rule_id,
        status=batch_status,
        on_hand_qty=payload.quantity,
        image_evidence_path=job.file_path,
        ocr_job_id=job.id,
        created_by=ctx.user_id,
        verified_by=ctx.user_id,
        verified_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    await db.flush()

    # Record field-level OCR provenance & human corrections
    confirmed_values = {
        "medicine_name": payload.brand_name.strip(),
        "batch_number": payload.batch_number.strip(),
        "manufacturing_date": payload.mfg_raw.strip(),
        "expiry_date": payload.exp_raw.strip(),
        "mrp": str(payload.mrp),
        "pack_size": payload.pack_size.strip(),
    }
    for fname, confirmed_val in confirmed_values.items():
        ocr_f = (job.extracted_json or {}).get(fname) or {}
        was_corrected = str(ocr_f.get("value") or "") != str(confirmed_val)
        db.add(
            BatchFieldEvidence(
                tenant_id=ctx.organization_id,
                batch_id=batch.id,
                field_name=fname,
                raw_text=ocr_f.get("raw_text"),
                normalized_value=confirmed_val,
                confidence=Decimal(str(ocr_f.get("confidence", 0.0))),
                source_type="manual" if (not ocr_f.get("raw_text")) else "ocr",
                bounding_box=ocr_f.get("bounding_box"),
                model_version=job.model_version,
                corrected_by=ctx.user_id if was_corrected else None,
                corrected_at=datetime.now(timezone.utc) if was_corrected else None,
            )
        )

    # Append-only stock movement ledger entry
    db.add(
        InventoryMovement(
            tenant_id=ctx.organization_id,
            batch_id=batch.id,
            movement_type="quarantine" if is_expired else "purchase",
            quantity_delta=payload.quantity,
            reason="Expired stock quarantined at OCR intake" if is_expired else "Pharmacist-confirmed OCR stock receipt",
            reference_type="ocr_confirm",
            reference_id=job.id,
            actor_id=ctx.user_id,
        )
    )

    job.status = "confirmed"
    await record_audit_event(
        db,
        action="batch_created_from_ocr",
        object_type="medicine_batch",
        object_id=batch.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        metadata={"ocr_job_id": job.id, "batch_number": batch.batch_number, "status": batch.status},
    )
    await db.commit()

    today = date.today()
    return BatchOut(
        id=batch.id,
        medicine_id=medicine.id,
        brand_name=medicine.brand_name,
        generic_name=medicine.generic_name,
        composition=medicine.composition,
        manufacturer_name=batch.manufacturer_name,
        batch_number=batch.batch_number,
        mfg_raw=batch.mfg_raw,
        mfg_date=batch.mfg_date,
        exp_raw=batch.exp_raw,
        exp_date=batch.exp_date,
        mrp=float(batch.mrp),
        pack_size=batch.pack_size,
        schedule_code=batch.schedule_code,
        status=batch.status,
        on_hand_qty=batch.on_hand_qty,
        is_expired=batch.exp_date < today,
        is_near_expiry=0 <= (batch.exp_date - today).days <= 90,
        ocr_job_id=batch.ocr_job_id,
        created_at=batch.created_at,
    )

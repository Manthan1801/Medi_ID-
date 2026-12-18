from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AuthContext, record_audit_event, require_roles
from app.models.db_models import (
    H1DispensingRegister,
    InventoryMovement,
    Invoice,
    MediIdRecord,
    Medicine,
    MedicineBatch,
    OcrJob,
)
from app.models.schemas import BatchOut, CreateBatchRequest
from app.rules.date_parser import check_date_validation, parse_pack_date
from app.rules.fefo_engine import suggest_fefo_allocations
from app.rules.schedule_engine import resolve_schedule_for_medicine

router = APIRouter(tags=["Inventory & Dashboard"])


def _to_batch_out(b: MedicineBatch) -> BatchOut:
    today = date.today()
    return BatchOut(
        id=b.id,
        medicine_id=b.medicine_id,
        brand_name=b.medicine.brand_name if b.medicine else "",
        generic_name=b.medicine.generic_name if b.medicine else None,
        composition=b.medicine.composition if b.medicine else None,
        manufacturer_name=b.manufacturer_name,
        batch_number=b.batch_number,
        mfg_raw=b.mfg_raw,
        mfg_date=b.mfg_date,
        exp_raw=b.exp_raw,
        exp_date=b.exp_date,
        mrp=float(b.mrp),
        pack_size=b.pack_size,
        schedule_code=b.schedule_code,
        status=b.status,
        on_hand_qty=b.on_hand_qty,
        is_expired=b.exp_date < today,
        is_near_expiry=0 <= (b.exp_date - today).days <= 90,
        ocr_job_id=b.ocr_job_id,
        created_at=b.created_at,
    )


@router.get("/inventory", response_model=List[BatchOut])
async def list_inventory(
    q: Optional[str] = Query(default=None),
    schedule: Optional[str] = Query(default=None),
    batch_status: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(MedicineBatch)
        .where(MedicineBatch.tenant_id == ctx.organization_id)
        .order_by(MedicineBatch.exp_date.asc(), MedicineBatch.created_at.desc())
    )
    if schedule and schedule != "ALL":
        stmt = stmt.where(MedicineBatch.schedule_code == schedule)
    if batch_status and batch_status != "ALL":
        stmt = stmt.where(MedicineBatch.status == batch_status)

    res = await db.execute(stmt)
    batches = res.scalars().all()
    if q:
        ql = q.strip().lower()
        batches = [
            b for b in batches
            if ql in (b.medicine.brand_name or "").lower()
            or ql in (b.medicine.generic_name or "").lower()
            or ql in b.batch_number.lower()
            or ql in b.manufacturer_name.lower()
        ]
    return [_to_batch_out(b) for b in batches]


@router.post("/batches", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
async def create_manual_batch(
    payload: CreateBatchRequest,
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    parsed_exp = parse_pack_date(payload.exp_raw, is_expiry=True)
    parsed_mfg = parse_pack_date(payload.mfg_raw, is_expiry=False) if payload.mfg_raw else None
    if parsed_exp.resolved_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": {"code": "INVALID_EXPIRY_DATE", "message": "Invalid expiry date format.", "field": "exp_raw", "retryable": True}},
        )

    issues = check_date_validation(parsed_mfg.resolved_date if parsed_mfg else None, parsed_exp.resolved_date)
    if "expiry_date_in_past" in issues:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": {"code": "EXPIRED_STOCK_BLOCKED", "message": "Expired stock cannot be added as saleable inventory.", "field": "exp_raw", "retryable": False}},
        )
    if "date_conflict_mfg_after_exp" in issues:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": {"code": "DATE_CONFLICT", "message": "Manufacturing date cannot be after expiry date.", "field": "mfg_raw", "retryable": True}},
        )

    sched = await resolve_schedule_for_medicine(
        db,
        medicine_name=payload.brand_name,
        generic_name=payload.generic_name,
        composition=payload.composition,
    )
    final_schedule = sched.schedule_code if sched.verified else (payload.schedule_override or "UNVERIFIED")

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
            detail={"error": {"code": "DUPLICATE_BATCH", "message": "This batch already exists for this medicine.", "field": "batch_number", "retryable": False}},
        )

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
        status="verified",
        on_hand_qty=payload.quantity,
        created_by=ctx.user_id,
        verified_by=ctx.user_id,
        verified_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    await db.flush()

    db.add(
        InventoryMovement(
            tenant_id=ctx.organization_id,
            batch_id=batch.id,
            movement_type="purchase",
            quantity_delta=payload.quantity,
            reason="Manual stock receipt",
            reference_type="manual_receipt",
            actor_id=ctx.user_id,
        )
    )
    await record_audit_event(
        db,
        action="batch_created_manual",
        object_type="medicine_batch",
        object_id=batch.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
    )
    await db.commit()
    await db.refresh(batch)
    return _to_batch_out(batch)


@router.post("/batches/{batch_id}/quarantine", response_model=BatchOut)
async def quarantine_batch(
    batch_id: str,
    reason: str = Query(min_length=3),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(MedicineBatch).where(
            MedicineBatch.id == batch_id,
            MedicineBatch.tenant_id == ctx.organization_id,
        )
    )
    batch = res.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail={"error": {"code": "BATCH_NOT_FOUND", "message": "Batch not found.", "retryable": False}})

    old_status = batch.status
    batch.status = "quarantined"
    db.add(
        InventoryMovement(
            tenant_id=ctx.organization_id,
            batch_id=batch.id,
            movement_type="quarantine",
            quantity_delta=0,
            reason=reason,
            reference_type="quarantine",
            actor_id=ctx.user_id,
        )
    )
    await record_audit_event(
        db,
        action="batch_quarantined",
        object_type="medicine_batch",
        object_id=batch.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        reason=reason,
        metadata={"old_status": old_status, "new_status": "quarantined"},
    )
    await db.commit()
    return _to_batch_out(batch)


@router.get("/inventory/fefo/{medicine_id}")
async def get_fefo_suggestion(
    medicine_id: str,
    qty: int = Query(default=1, gt=0),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(MedicineBatch).where(
            MedicineBatch.tenant_id == ctx.organization_id,
            MedicineBatch.medicine_id == medicine_id,
        )
    )
    batches = res.scalars().all()
    suggestions, shortfall = suggest_fefo_allocations(batches, qty)
    return {
        "medicine_id": medicine_id,
        "requested_qty": qty,
        "shortfall": shortfall,
        "suggestions": [
            {
                "batch_id": s.batch_id,
                "batch_number": s.batch_number,
                "exp_date": s.exp_date.isoformat(),
                "available_qty": s.available_qty,
                "suggested_qty": s.suggested_qty,
            }
            for s in suggestions
        ],
    }


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    today = date.today()
    batches_res = await db.execute(
        select(MedicineBatch).where(MedicineBatch.tenant_id == ctx.organization_id)
    )
    batches = batches_res.scalars().all()

    total_stock_units = sum(b.on_hand_qty for b in batches if b.status == "verified" and b.exp_date >= today)
    stock_value = sum(float(b.mrp) * b.on_hand_qty for b in batches if b.status == "verified" and b.exp_date >= today)
    near_expiry = sum(1 for b in batches if b.status == "verified" and 0 <= (b.exp_date - today).days <= 90 and b.on_hand_qty > 0)
    expired_or_quarantined = sum(1 for b in batches if b.status in ("quarantined", "expired", "recalled") or b.exp_date < today)
    low_stock = sum(1 for b in batches if b.status == "verified" and b.on_hand_qty < 25)

    inv_count = (await db.execute(select(func.count(Invoice.id)).where(Invoice.tenant_id == ctx.organization_id))).scalar() or 0
    qr_count = (await db.execute(select(func.count(MediIdRecord.id)).where(MediIdRecord.tenant_id == ctx.organization_id, MediIdRecord.status == "active"))).scalar() or 0
    h1_count = (await db.execute(select(func.count(H1DispensingRegister.id)).where(H1DispensingRegister.tenant_id == ctx.organization_id))).scalar() or 0
    ocr_pending = (await db.execute(select(func.count(OcrJob.id)).where(OcrJob.tenant_id == ctx.organization_id, OcrJob.status == "needs_review"))).scalar() or 0

    recent_inv_res = await db.execute(
        select(Invoice)
        .where(Invoice.tenant_id == ctx.organization_id)
        .order_by(Invoice.dispensed_at.desc())
        .limit(8)
    )
    recent_invoices = [
        {
            "id": inv.id,
            "invoice_number": inv.invoice_number,
            "patient_name": inv.patient_name,
            "total_amount": float(inv.total_amount),
            "item_count": len(inv.items),
            "medicines": [it.medicine.brand_name for it in inv.items if it.medicine],
            "has_h1": any(it.schedule_code == "H1" for it in inv.items),
            "dispensed_at": inv.dispensed_at.isoformat(),
        }
        for inv in recent_inv_res.scalars().all()
    ]

    return {
        "kpis": {
            "total_saleable_units": total_stock_units,
            "stock_value_inr": round(stock_value, 2),
            "total_invoices": inv_count,
            "active_medi_id_qrs": qr_count,
            "h1_register_entries": h1_count,
            "near_expiry_batches": near_expiry,
            "expired_or_quarantined": expired_or_quarantined,
            "low_stock_batches": low_stock,
            "ocr_review_queue": ocr_pending,
        },
        "recent_invoices": recent_invoices,
    }

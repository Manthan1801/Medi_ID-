from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AuthContext, record_audit_event, require_roles
from app.core.security import sha256_digest
from app.models.db_models import (
    AuditEvent,
    H1DispensingRegister,
    Invoice,
    MedicineBatch,
    Organization,
    RegulatoryGrant,
    RegulatoryReport,
)
from app.models.schemas import CreateReportRequest

router = APIRouter(prefix="/regulatory", tags=["Schedule H1 & Regulatory Compliance"])


async def _resolve_permitted_org_id(
    db: AsyncSession,
    ctx: AuthContext,
    requested_org_id: Optional[str],
) -> str:
    """Enforce tenant isolation for pharmacy users AND active scoped grants for regulators."""
    if ctx.role in ("owner", "pharmacist"):
        if requested_org_id and requested_org_id != ctx.organization_id:
            raise HTTPException(status_code=403, detail={"error": {"code": "TENANT_ACCESS_DENIED", "message": "Cross-tenant access denied.", "retryable": False}})
        return ctx.organization_id or ""

    # Regulator: must have an active, non-expired grant for the target pharmacy
    now = datetime.now(timezone.utc)
    stmt = select(RegulatoryGrant).where(
        RegulatoryGrant.regulator_user_id == ctx.user_id,
        RegulatoryGrant.is_active == True,
    )
    if requested_org_id:
        stmt = stmt.where(RegulatoryGrant.organization_id == requested_org_id)

    grants = (await db.execute(stmt)).scalars().all()
    active_grant = None
    for g in grants:
        vf = g.valid_from if g.valid_from.tzinfo else g.valid_from.replace(tzinfo=timezone.utc)
        vu = g.valid_until if g.valid_until.tzinfo else g.valid_until.replace(tzinfo=timezone.utc)
        if vf <= now <= vu:
            active_grant = g
            break

    if not active_grant:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "REGULATOR_SCOPE_DENIED", "message": "No active regulatory grant covers this pharmacy or period.", "retryable": False}},
        )
    return active_grant.organization_id


@router.get("/grants")
async def list_regulator_grants(
    ctx: AuthContext = Depends(require_roles("regulator", "owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    if ctx.role == "regulator":
        stmt = select(RegulatoryGrant).where(RegulatoryGrant.regulator_user_id == ctx.user_id)
    else:
        stmt = select(RegulatoryGrant).where(RegulatoryGrant.organization_id == ctx.organization_id)
    grants = (await db.execute(stmt)).scalars().all()
    out = []
    for g in grants:
        org = (await db.execute(select(Organization).where(Organization.id == g.organization_id))).scalar_one_or_none()
        out.append({
            "id": g.id,
            "organization_id": g.organization_id,
            "organization_name": org.name if org else "",
            "licence_number": org.licence_number if org else "",
            "issuing_authority": g.issuing_authority,
            "scope_type": g.scope_type,
            "valid_from": g.valid_from.isoformat(),
            "valid_until": g.valid_until.isoformat(),
            "is_active": g.is_active,
        })
    return out


@router.get("/h1-register")
async def get_h1_register(
    organization_id: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    status_filter: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist", "regulator")),
    db: AsyncSession = Depends(get_db),
):
    target_org_id = await _resolve_permitted_org_id(db, ctx, organization_id)

    stmt = (
        select(H1DispensingRegister)
        .where(H1DispensingRegister.tenant_id == target_org_id)
        .order_by(H1DispensingRegister.dispensed_at.desc())
    )
    entries = (await db.execute(stmt)).scalars().all()

    filtered = []
    for e in entries:
        d = e.dispensed_at.date()
        if date_from and d < date_from:
            continue
        if date_to and d > date_to:
            continue
        if status_filter and status_filter != "All" and e.compliance_status != status_filter:
            continue

        batch = (await db.execute(select(MedicineBatch).where(MedicineBatch.id == e.batch_id))).scalar_one_or_none()
        inv = (await db.execute(select(Invoice).where(Invoice.id == e.invoice_id))).scalar_one_or_none()
        # Privacy-minimised patient reference for regulators; full patient name for authorized pharmacy staff
        patient_display = e.patient_name if ctx.role in ("owner", "pharmacist") else f"PAT-{e.invoice_id[:8].upper()}"

        filtered.append({
            "id": e.id,
            "invoice_number": inv.invoice_number if inv else "",
            "dispensed_at": e.dispensed_at.isoformat(),
            "drug_name": e.drug_name,
            "batch_number": batch.batch_number if batch else "",
            "quantity_supplied": e.quantity_supplied,
            "patient_ref": patient_display,
            "prescriber_name": e.prescriber_name,
            "prescriber_reg_no": e.prescriber_reg_no,
            "prescriber_address": e.prescriber_address,
            "has_prescription": bool(e.prescription_id),
            "compliance_status": e.compliance_status,
            "exception_reason": e.exception_reason,
            "retention_until": e.retention_until.isoformat(),
        })

    await record_audit_event(
        db,
        action="viewed_h1_register",
        object_type="h1_dispensing_register",
        tenant_id=target_org_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        metadata={"record_count": len(filtered)},
    )
    await db.commit()
    return filtered


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def create_compliance_report(
    payload: CreateReportRequest,
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist", "regulator")),
    db: AsyncSession = Depends(get_db),
):
    target_org_id = await _resolve_permitted_org_id(db, ctx, payload.organization_id)
    org = (await db.execute(select(Organization).where(Organization.id == target_org_id))).scalar_one()

    stmt = (
        select(H1DispensingRegister)
        .where(H1DispensingRegister.tenant_id == target_org_id)
        .order_by(H1DispensingRegister.dispensed_at.desc())
    )
    entries = (await db.execute(stmt)).scalars().all()

    rows: List[Dict[str, Any]] = []
    for e in entries:
        d = e.dispensed_at.date()
        if d < payload.date_from or d > payload.date_to:
            continue
        if payload.medicine_filter and payload.medicine_filter != "All" and e.drug_name != payload.medicine_filter:
            continue
        if payload.status_filter and payload.status_filter != "All" and e.compliance_status != payload.status_filter:
            continue

        batch = (await db.execute(select(MedicineBatch).where(MedicineBatch.id == e.batch_id))).scalar_one_or_none()
        inv = (await db.execute(select(Invoice).where(Invoice.id == e.invoice_id))).scalar_one_or_none()
        patient_display = e.patient_name if ctx.role in ("owner", "pharmacist") else f"PAT-{e.invoice_id[:8].upper()}"
        rows.append({
            "register_id": e.id,
            "invoice_number": inv.invoice_number if inv else "",
            "dispensed_at": e.dispensed_at.isoformat(),
            "drug_name": e.drug_name,
            "batch_number": batch.batch_number if batch else "",
            "quantity_supplied": e.quantity_supplied,
            "patient_ref": patient_display,
            "patient_reg_no": f"PAT-{e.invoice_id[:8].upper()}",
            "prescriber_name": e.prescriber_name,
            "prescriber_address": e.prescriber_address,
            "prescriber_reg_no": e.prescriber_reg_no or "",
            "compliance_status": e.compliance_status,
            "exception_reason": e.exception_reason,
            "retention_until": e.retention_until.isoformat(),
        })

    # Unified exception taxonomy: EVERY non-Compliant status (Needs review / Pending / Exception) is counted!
    compliant_rows = [r for r in rows if r["compliance_status"] == "Compliant"]
    exception_rows = [r for r in rows if r["compliance_status"] in ("Needs review", "Pending", "Exception")]

    report_code = f"H1-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
    snapshot = {
        "report_code": report_code,
        "pharmacy": {
            "name": org.name,
            "licence_number": org.licence_number,
            "address": f"{org.address}, {org.city}, {org.state}",
        },
        "period": {"from": payload.date_from.isoformat(), "to": payload.date_to.isoformat()},
        "generated_by": ctx.full_name,
        "generated_role": ctx.role,
        "summary": {
            "total_records": len(rows),
            "compliant_records": len(compliant_rows),
            "exception_records": len(exception_rows),
            "total_units": sum(r["quantity_supplied"] for r in rows),
        },
        "rows": rows,
        "exceptions": exception_rows,
    }
    canonical_json = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
    digest = sha256_digest(canonical_json)

    rep = RegulatoryReport(
        report_code=report_code,
        tenant_id=target_org_id,
        generated_by=ctx.user_id,
        date_from=payload.date_from,
        date_to=payload.date_to,
        filters_json={"medicine": payload.medicine_filter, "status": payload.status_filter},
        record_count=len(rows),
        exception_count=len(exception_rows),
        sha256_digest=digest,
        snapshot_json=snapshot,
    )
    db.add(rep)
    await db.flush()

    await record_audit_event(
        db,
        action="generated_compliance_report",
        object_type="regulatory_report",
        object_id=rep.id,
        tenant_id=target_org_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        metadata={"report_code": report_code, "sha256_digest": digest, "record_count": len(rows)},
    )
    await db.commit()

    return {
        "id": rep.id,
        "report_code": rep.report_code,
        "sha256_digest": rep.sha256_digest,
        "record_count": rep.record_count,
        "exception_count": rep.exception_count,
        "created_at": rep.created_at.isoformat(),
        "snapshot": snapshot,
    }


@router.get("/reports")
async def list_reports(
    organization_id: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist", "regulator")),
    db: AsyncSession = Depends(get_db),
):
    target_org_id = await _resolve_permitted_org_id(db, ctx, organization_id)
    res = await db.execute(
        select(RegulatoryReport)
        .where(RegulatoryReport.tenant_id == target_org_id)
        .order_by(RegulatoryReport.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "report_code": r.report_code,
            "date_from": r.date_from.isoformat(),
            "date_to": r.date_to.isoformat(),
            "record_count": r.record_count,
            "exception_count": r.exception_count,
            "sha256_digest": r.sha256_digest,
            "created_at": r.created_at.isoformat(),
            "snapshot": r.snapshot_json,
        }
        for r in res.scalars().all()
    ]


@router.get("/audit-log")
async def list_audit_log(
    organization_id: Optional[str] = Query(default=None),
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist", "regulator")),
    db: AsyncSession = Depends(get_db),
):
    target_org_id = await _resolve_permitted_org_id(db, ctx, organization_id)
    res = await db.execute(
        select(AuditEvent)
        .where(AuditEvent.tenant_id == target_org_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(50)
    )
    return [
        {
            "id": e.id,
            "action": e.action,
            "object_type": e.object_type,
            "object_id": e.object_id,
            "actor_role": e.actor_role,
            "reason": e.reason,
            "metadata": e.metadata_json,
            "created_at": e.created_at.isoformat(),
        }
        for e in res.scalars().all()
    ]

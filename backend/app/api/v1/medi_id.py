from __future__ import annotations

import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import AuthContext, record_audit_event, require_roles
from app.core.security import hash_qr_token
from app.models.db_models import Invoice, MediIdRecord, Organization
from app.models.schemas import PublicMediIdResponse, PublicMedicineItemOut, RevokeQrRequest

router = APIRouter(prefix="/medi-id", tags=["MEDI-ID Public QR & Records"])
settings = get_settings()


def _resolve_safe_pack_image(rel_path: str | None) -> Path | None:
    """Resolve an OCR medicine-pack image safely. Strictly restricted to ocr_uploads (never prescriptions)."""
    if not rel_path:
        return None
    ocr_root = (settings.storage_root / "ocr_uploads").resolve()
    candidate = (settings.storage_root / rel_path).resolve()
    try:
        candidate.relative_to(ocr_root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _build_h1_safety_advisories(schedule_code: str, brand_name: str, generic_name: str | None) -> tuple[str | None, str | None]:
    if schedule_code != "H1":
        return None, None
    prescription_notice = (
        "Schedule H1 Prescription-Only Medicine: Dispensed against a registered medical practitioner's "
        "prescription under Drugs Rules Rule 65(3)(h). Take strictly in the dose and duration prescribed — "
        "do not self-medicate, share, or stop abruptly without medical advice."
    )
    key = f"{brand_name} {generic_name or ''}".lower()
    if any(w in key for w in ("pregabalin", "gabapentin", "alprazolam", "clonazepam", "zolpidem", "tramadol", "diazepam")):
        side_effects = (
            "Side-Effects Advisory: This Schedule H1 medicine may cause drowsiness, dizziness, blurred vision, "
            "fatigue, or dependence if misused. Avoid driving, operating machinery, or consuming alcohol until "
            "you know how it affects you. Contact your doctor or pharmacist immediately if severe side effects occur."
        )
    elif any(w in key for w in ("cefixime", "ceftriaxone", "azithromycin", "levofloxacin", "moxifloxacin", "meropenem", "linezolid", "amikacin")):
        side_effects = (
            "Side-Effects & Resistance Advisory: This Schedule H1 antimicrobial may cause nausea, stomach upset, "
            "diarrhoea, or allergic skin rashes. Complete the full prescribed course to prevent antibiotic resistance, "
            "and seek immediate medical help if you notice rash, swelling, or breathing difficulty."
        )
    else:
        side_effects = (
            "Side-Effects Advisory: Schedule H1 medicines are strictly monitored because they can cause significant "
            "side effects (such as drowsiness, dizziness, nausea, allergic reactions, or drug interactions) if taken "
            "improperly. Consult your prescribing doctor or pharmacist immediately if you notice any adverse symptoms."
        )
    return prescription_notice, side_effects

# Lightweight in-memory rate limiter for anonymous QR lookups (60 req/min per IP)
_rate_buckets: Dict[str, List[float]] = defaultdict(list)


def _enforce_qr_rate_limit(client_ip: str, limit: int = 60, window_sec: int = 60) -> None:
    now = time.time()
    hits = [t for t in _rate_buckets[client_ip] if now - t < window_sec]
    if len(hits) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": {"code": "RATE_LIMITED", "message": "Too many QR lookup requests. Please wait a moment.", "retryable": True}},
        )
    hits.append(now)
    _rate_buckets[client_ip] = hits


@router.get("", response_model=List[Dict[str, Any]])
async def list_tenant_medi_id_records(
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(MediIdRecord)
        .where(MediIdRecord.tenant_id == ctx.organization_id)
        .order_by(MediIdRecord.created_at.desc())
    )
    records = res.scalars().all()
    out: List[Dict[str, Any]] = []
    for rec in records:
        inv = rec.invoice
        medicines = []
        has_h1 = False
        if inv:
            for it in inv.items:
                if it.schedule_code == "H1":
                    has_h1 = True
                for alloc in it.allocations:
                    medicines.append({
                        "brand_name": it.medicine.brand_name if it.medicine else "",
                        "batch_number": alloc.batch.batch_number if alloc.batch else "",
                        "exp_raw": alloc.batch.exp_raw if alloc.batch else "",
                        "qty": alloc.allocated_qty,
                        "schedule_code": it.schedule_code,
                    })
        out.append({
            "id": rec.id,
            "medi_id_code": rec.medi_id_code,
            "invoice_number": inv.invoice_number if inv else "",
            "patient_name": inv.patient_name if inv else "",
            "dispensed_at": (inv.dispensed_at if inv else rec.created_at).isoformat(),
            "status": rec.status,
            "scan_count": rec.scan_count,
            "has_h1": has_h1,
            "medicines": medicines,
        })
    return out


@router.get("/{token}", response_model=PublicMediIdResponse)
async def lookup_public_medi_id(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Anonymous, rate-limited public patient QR lookup.
    Strictly returns ONLY approved medicine/batch/pharmacy traceability facts.
    NEVER returns patient name, phone, prescription, prices, or staff IDs.
    """
    client_ip = request.client.host if request.client else "unknown"
    _enforce_qr_rate_limit(client_ip)

    token_hash = hash_qr_token(token.strip())
    res = await db.execute(select(MediIdRecord).where(MediIdRecord.token_hash == token_hash))
    rec = res.scalar_one_or_none()

    # Generic 404 for unknown OR revoked tokens (prevents enumeration)
    if not rec or rec.status != "active":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "RECORD_NOT_AVAILABLE",
                    "message": "This MEDI-ID link is invalid, expired, or has been revoked.",
                    "retryable": False,
                }
            },
        )

    org = (await db.execute(select(Organization).where(Organization.id == rec.tenant_id))).scalar_one()
    inv: Invoice = rec.invoice

    medicines_out: List[PublicMedicineItemOut] = []
    clean_token = token.strip()
    for item in inv.items:
        med = item.medicine
        for alloc in item.allocations:
            b = alloc.batch
            pack_img = _resolve_safe_pack_image(b.image_evidence_path)
            presc_notice, side_effects = _build_h1_safety_advisories(
                item.schedule_code, med.brand_name, med.generic_name
            )
            medicines_out.append(
                PublicMedicineItemOut(
                    brand_name=med.brand_name,
                    generic_name=med.generic_name,
                    composition=med.composition,
                    dosage_form=med.dosage_form,
                    manufacturer_name=b.manufacturer_name,
                    batch_number=b.batch_number,
                    mfg_raw=b.mfg_raw,
                    exp_raw=b.exp_raw,
                    exp_date=b.exp_date,
                    pack_size=b.pack_size,
                    quantity_dispensed=alloc.allocated_qty,
                    schedule_code=item.schedule_code,
                    verification_status="Verified Dispensing Record",
                    pack_image_url=f"/api/v1/medi-id/{clean_token}/batch/{b.id}/image" if pack_img else None,
                    leaflet_summary=med.leaflet_summary,
                    storage_instructions=med.storage_instructions,
                    warnings=med.warnings,
                    prescription_required_notice=presc_notice,
                    side_effects_advisory=side_effects,
                )
            )

    rec.scan_count += 1
    rec.last_scanned_at = datetime.now(timezone.utc)
    await db.commit()

    return PublicMediIdResponse(
        medi_id_code=rec.medi_id_code,
        status=rec.status,
        dispensed_at=inv.dispensed_at,
        pharmacy_name=org.name,
        pharmacy_city=f"{org.city}, {org.state}".strip(", "),
        pharmacy_phone=org.phone,
        medicines=medicines_out,
        traceability_notice=(
            "This digital record confirms the exact medicine batch recorded as dispensed by the pharmacy. "
            "It is a dispensing traceability record and NOT a visual identification test for an unlabelled loose tablet. "
            "Personal patient details and prescriptions are protected and never shown here."
        ),
    )


@router.get("/{token}/batch/{batch_id}/image")
async def get_public_medicine_pack_image(
    token: str,
    batch_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Serve the scanned medicine packaging photo for a batch linked to an active MEDI-ID token.
    Strictly scoped to ocr_uploads — never exposes prescriptions or unrelated files.
    """
    client_ip = request.client.host if request.client else "unknown"
    _enforce_qr_rate_limit(client_ip)

    token_hash = hash_qr_token(token.strip())
    res = await db.execute(select(MediIdRecord).where(MediIdRecord.token_hash == token_hash))
    rec = res.scalar_one_or_none()
    if not rec or rec.status != "active" or not rec.invoice:
        raise HTTPException(status_code=404, detail="Image unavailable")

    target_path: Path | None = None
    for item in rec.invoice.items:
        for alloc in item.allocations:
            if alloc.batch and alloc.batch.id == batch_id:
                target_path = _resolve_safe_pack_image(alloc.batch.image_evidence_path)
                break
        if target_path:
            break

    if not target_path:
        raise HTTPException(status_code=404, detail="Pack image not available")

    return FileResponse(path=str(target_path), headers={"Cache-Control": "public, max-age=3600"})


@router.post("/{record_id}/revoke")
async def revoke_medi_id(
    record_id: str,
    payload: RevokeQrRequest,
    ctx: AuthContext = Depends(require_roles("owner", "pharmacist")),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(MediIdRecord).where(
            MediIdRecord.id == record_id,
            MediIdRecord.tenant_id == ctx.organization_id,
        )
    )
    rec = res.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail={"error": {"code": "RECORD_NOT_FOUND", "message": "MEDI-ID record not found.", "retryable": False}})

    rec.status = "revoked"
    rec.revoked_at = datetime.now(timezone.utc)
    rec.revoked_by = ctx.user_id
    rec.revocation_reason = payload.reason.strip()

    await record_audit_event(
        db,
        action="medi_id_revoked",
        object_type="medi_id_record",
        object_id=rec.id,
        tenant_id=ctx.organization_id,
        actor_id=ctx.user_id,
        actor_role=ctx.role,
        reason=payload.reason.strip(),
    )
    await db.commit()
    return {"id": rec.id, "medi_id_code": rec.medi_id_code, "status": rec.status}

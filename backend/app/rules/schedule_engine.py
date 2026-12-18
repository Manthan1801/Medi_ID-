from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db_models import ScheduleRule


@dataclass
class ScheduleDecision:
    schedule_code: str          # OTC | H | H1 | X | UNVERIFIED
    rule_id: Optional[str]
    legal_citation: Optional[str]
    requires_h1_register: bool
    retention_years: int
    verified: bool
    message: str


async def resolve_schedule_for_medicine(
    db: AsyncSession,
    *,
    medicine_name: Optional[str] = None,
    generic_name: Optional[str] = None,
    composition: Optional[str] = None,
    as_of_date: Optional[date] = None,
) -> ScheduleDecision:
    """Deterministic, effective-date-aware regulatory schedule lookup.

    Never defaults an unrecognized medicine to OTC; returns UNVERIFIED and requires
    pharmacist review per the non-negotiable rules.
    """
    check_date = as_of_date or date.today()
    candidates: list[str] = []
    for text in (generic_name, medicine_name, composition):
        if not text:
            continue
        norm = text.strip().lower()
        candidates.append(norm)
        # Also test primary token (e.g., "Pregabalin 75 mg" -> "pregabalin")
        first_token = norm.split()[0].strip(",;")
        if first_token and first_token not in candidates:
            candidates.append(first_token)

    if not candidates:
        return ScheduleDecision(
            schedule_code="UNVERIFIED",
            rule_id=None,
            legal_citation=None,
            requires_h1_register=False,
            retention_years=0,
            verified=False,
            message="Schedule classification not verified. Pharmacist review required.",
        )

    stmt = (
        select(ScheduleRule)
        .where(
            and_(
                ScheduleRule.normalized_key.in_(candidates),
                ScheduleRule.effective_from <= check_date,
                or_(ScheduleRule.effective_to.is_(None), ScheduleRule.effective_to >= check_date),
            )
        )
        .order_by(ScheduleRule.requires_h1_register.desc(), ScheduleRule.effective_from.desc())
    )
    result = await db.execute(stmt)
    rule = result.scalars().first()

    if not rule:
        return ScheduleDecision(
            schedule_code="UNVERIFIED",
            rule_id=None,
            legal_citation=None,
            requires_h1_register=False,
            retention_years=0,
            verified=False,
            message="Schedule classification not verified. Pharmacist review required.",
        )

    return ScheduleDecision(
        schedule_code=rule.schedule_code,
        rule_id=rule.id,
        legal_citation=rule.legal_citation,
        requires_h1_register=rule.requires_h1_register,
        retention_years=rule.retention_years,
        verified=True,
        message=f"Matched {rule.schedule_code} ({rule.legal_citation})",
    )

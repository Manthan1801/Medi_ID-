from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.db_models import (
    InventoryMovement,
    Medicine,
    MedicineBatch,
    Organization,
    OrganizationMembership,
    Profile,
    RegulatoryGrant,
    ScheduleRule,
)


async def seed_schedule_rules(db: AsyncSession) -> None:
    existing = await db.execute(select(ScheduleRule).limit(1))
    if existing.scalar_one_or_none():
        return

    rules = [
        ScheduleRule(
            ingredient_or_product="Paracetamol",
            normalized_key="paracetamol",
            schedule_code="OTC",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 (Non-Scheduled OTC)",
            effective_from=date(2000, 1, 1),
            requires_h1_register=False,
            retention_years=0,
        ),
        ScheduleRule(
            ingredient_or_product="Swimol-650",
            normalized_key="swimol-650",
            schedule_code="OTC",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 (Paracetamol 650 mg OTC)",
            effective_from=date(2000, 1, 1),
            requires_h1_register=False,
            retention_years=0,
        ),
        ScheduleRule(
            ingredient_or_product="Pantoprazole",
            normalized_key="pantoprazole",
            schedule_code="H",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 - Schedule H",
            effective_from=date(2000, 1, 1),
            requires_h1_register=False,
            retention_years=0,
        ),
        ScheduleRule(
            ingredient_or_product="Amoxicillin",
            normalized_key="amoxicillin",
            schedule_code="H",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 - Schedule H",
            effective_from=date(2000, 1, 1),
            requires_h1_register=False,
            retention_years=0,
        ),
        ScheduleRule(
            ingredient_or_product="Azithromycin",
            normalized_key="azithromycin",
            schedule_code="H",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 - Schedule H",
            effective_from=date(2000, 1, 1),
            requires_h1_register=False,
            retention_years=0,
        ),
        # Pregabalin prior to 180-day commencement of G.S.R. 377(E) (13 May 2026 + 180 days = 9 Nov 2026)
        ScheduleRule(
            ingredient_or_product="Pregabalin",
            normalized_key="pregabalin",
            schedule_code="H",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 - Pre-H1 Notification Period",
            effective_from=date(2000, 1, 1),
            effective_to=date(2026, 11, 8),
            requires_h1_register=False,
            retention_years=0,
        ),
        ScheduleRule(
            ingredient_or_product="Pregabalin",
            normalized_key="pregabalin",
            schedule_code="H1",
            jurisdiction="IN",
            legal_citation="CDSCO Gazette Notification G.S.R. 377(E), dated 13 May 2026 (effective 9 Nov 2026); Rule 65(3)(h)",
            effective_from=date(2026, 11, 9),
            requires_h1_register=True,
            retention_years=3,
        ),
        ScheduleRule(
            ingredient_or_product="Cefixime",
            normalized_key="cefixime",
            schedule_code="H1",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 - Schedule H1; Rule 65(3)(h)",
            effective_from=date(2014, 3, 1),
            requires_h1_register=True,
            retention_years=3,
        ),
        ScheduleRule(
            ingredient_or_product="Alprazolam",
            normalized_key="alprazolam",
            schedule_code="H1",
            jurisdiction="IN",
            legal_citation="Drugs and Cosmetics Rules, 1945 - Schedule H1; Rule 65(3)(h)",
            effective_from=date(2014, 3, 1),
            requires_h1_register=True,
            retention_years=3,
        ),
    ]
    db.add_all(rules)
    await db.commit()


async def seed_sandbox_data(db: AsyncSession) -> None:
    """Seeds synthetic development sandbox tenants & batches so the app is immediately testable.
    Production mode (MEDI_ID_ENV=production) skips this entirely.
    """
    existing = await db.execute(select(Organization).limit(1))
    if existing.scalar_one_or_none():
        return

    org1 = Organization(
        name="ABC Pharmacy (Sandbox)",
        licence_number="MH-PH-45812",
        address="FC Road, Shivajinagar",
        city="Pune",
        state="Maharashtra",
        phone="+91 20 2553 1024",
        email="desk@abcpharmacy.in",
        is_verified=True,
        is_sandbox=True,
    )
    org2 = Organization(
        name="Apex Medico (Tenant B Sandbox)",
        licence_number="MH-PH-99201",
        address="JM Road, Deccan",
        city="Pune",
        state="Maharashtra",
        phone="+91 20 2553 9900",
        email="desk@apexmedico.in",
        is_verified=True,
        is_sandbox=True,
    )
    db.add_all([org1, org2])
    await db.flush()

    pharma1 = Profile(
        email="pharmacist@abcpharmacy.in",
        password_hash=hash_password("MediId@2026"),
        full_name="Arjun Mehta",
        phone="+91 98765 00001",
    )
    owner1 = Profile(
        email="owner@abcpharmacy.in",
        password_hash=hash_password("MediId@2026"),
        full_name="Dr. Meera Kulkarni",
        phone="+91 98765 00002",
        mfa_enabled=True,
    )
    pharma2 = Profile(
        email="pharmacist@apexmedico.in",
        password_hash=hash_password("MediId@2026"),
        full_name="Rohan Deshmukh",
        phone="+91 98765 00003",
    )
    regulator = Profile(
        email="regulator@cdsco-demo.gov.in",
        password_hash=hash_password("MediId@2026"),
        full_name="Inspector Rajesh Verma",
        phone="+91 20 2600 1122",
        mfa_enabled=True,
    )
    db.add_all([pharma1, owner1, pharma2, regulator])
    await db.flush()

    db.add_all([
        OrganizationMembership(user_id=pharma1.id, organization_id=org1.id, role="pharmacist"),
        OrganizationMembership(user_id=owner1.id, organization_id=org1.id, role="owner"),
        OrganizationMembership(user_id=pharma2.id, organization_id=org2.id, role="pharmacist"),
    ])

    # Scoped regulator grant ONLY for org1 (ABC Pharmacy), NOT org2
    db.add(
        RegulatoryGrant(
            regulator_user_id=regulator.id,
            organization_id=org1.id,
            issuing_authority="Maharashtra FDA (Sandbox Inspection)",
            scope_type="h1_register",
            valid_from=datetime.now(timezone.utc) - timedelta(days=1),
            valid_until=datetime.now(timezone.utc) + timedelta(days=90),
            approved_by=owner1.id,
        )
    )

    # Canonical medicines
    med_para = Medicine(
        canonical_name="Paracetamol 650 mg Tablet",
        brand_name="Swimol-650",
        generic_name="Paracetamol",
        composition="Paracetamol IP 650 mg",
        strength_value=Decimal("650"),
        strength_unit="mg",
        dosage_form="Tablet",
        manufacturer_name="Swisschem Healthcare",
        leaflet_summary="Antipyretic and analgesic used for fever and mild-to-moderate pain relief.",
        storage_instructions="Store in a cool, dry place below 25°C. Protect from direct sunlight.",
        warnings="Do not exceed recommended daily dose of Paracetamol. Consult a physician if symptoms persist.",
    )
    med_preg = Medicine(
        canonical_name="Pregabalin 75 mg Capsule",
        brand_name="Pregabalin 75 mg",
        generic_name="Pregabalin",
        composition="Pregabalin IP 75 mg",
        strength_value=Decimal("75"),
        strength_unit="mg",
        dosage_form="Capsule",
        manufacturer_name="XYZ Pharma Ltd.",
        leaflet_summary="Used for neuropathic pain and seizure management under medical supervision.",
        storage_instructions="Store below 25°C in original blister pack.",
        warnings="Schedule H1 Prescription Drug: Not to be sold by retail without prescription of a Registered Medical Practitioner.",
    )
    med_amox = Medicine(
        canonical_name="Amoxicillin 500 mg Capsule",
        brand_name="Amoxicillin 500 mg",
        generic_name="Amoxicillin",
        composition="Amoxicillin Trihydrate IP eq. to Amoxicillin 500 mg",
        strength_value=Decimal("500"),
        strength_unit="mg",
        dosage_form="Capsule",
        manufacturer_name="Mankind Pharma",
        leaflet_summary="Broad-spectrum beta-lactam antibiotic for bacterial infections.",
        storage_instructions="Store below 25°C away from moisture.",
        warnings="Complete the full prescribed course. Schedule H prescription drug.",
    )
    db.add_all([med_para, med_preg, med_amox])
    await db.flush()

    # Two distinct batches of Pregabalin for FEFO demonstration + Paracetamol + Amoxicillin
    batches = [
        MedicineBatch(
            tenant_id=org1.id,
            medicine_id=med_preg.id,
            batch_number="PG-2026-A1",
            manufacturer_name="XYZ Pharma Ltd.",
            mfg_raw="10/2026",
            mfg_date=date(2026, 10, 1),
            exp_raw="06/2027",
            exp_date=date(2027, 6, 30),
            mrp=Decimal("185.00"),
            pack_size="10 capsules",
            schedule_code="H1",
            status="verified",
            on_hand_qty=40,
            created_by=pharma1.id,
            verified_by=pharma1.id,
            verified_at=datetime.now(timezone.utc),
        ),
        MedicineBatch(
            tenant_id=org1.id,
            medicine_id=med_preg.id,
            batch_number="PG-2026-B2",
            manufacturer_name="XYZ Pharma Ltd.",
            mfg_raw="11/2026",
            mfg_date=date(2026, 11, 1),
            exp_raw="11/2028",
            exp_date=date(2028, 11, 30),
            mrp=Decimal("185.00"),
            pack_size="10 capsules",
            schedule_code="H1",
            status="verified",
            on_hand_qty=120,
            created_by=pharma1.id,
            verified_by=pharma1.id,
            verified_at=datetime.now(timezone.utc),
        ),
        MedicineBatch(
            tenant_id=org1.id,
            medicine_id=med_para.id,
            batch_number="SWM-2601A",
            manufacturer_name="Swisschem Healthcare",
            mfg_raw="08/2026",
            mfg_date=date(2026, 8, 1),
            exp_raw="07/2028",
            exp_date=date(2028, 7, 31),
            mrp=Decimal("20.00"),
            pack_size="10 tablets",
            schedule_code="OTC",
            status="verified",
            on_hand_qty=250,
            created_by=pharma1.id,
            verified_by=pharma1.id,
            verified_at=datetime.now(timezone.utc),
        ),
        MedicineBatch(
            tenant_id=org1.id,
            medicine_id=med_amox.id,
            batch_number="AMX-98420",
            manufacturer_name="Mankind Pharma",
            mfg_raw="05/2026",
            mfg_date=date(2026, 5, 1),
            exp_raw="05/2028",
            exp_date=date(2028, 5, 31),
            mrp=Decimal("118.00"),
            pack_size="10 capsules",
            schedule_code="H",
            status="verified",
            on_hand_qty=160,
            created_by=pharma1.id,
            verified_by=pharma1.id,
            verified_at=datetime.now(timezone.utc),
        ),
    ]
    db.add_all(batches)
    await db.flush()

    for b in batches:
        db.add(
            InventoryMovement(
                tenant_id=org1.id,
                batch_id=b.id,
                movement_type="purchase",
                quantity_delta=b.on_hand_qty,
                reason="Initial sandbox stock receipt",
                reference_type="seed",
                actor_id=pharma1.id,
            )
        )

    await db.commit()

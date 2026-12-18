from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Ensure backend and ai-service are importable
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ai-service"))

# Use an isolated test SQLite database
TEST_DB = ROOT / "medi_id_test.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB.as_posix()}"
os.environ["MEDI_ID_ENV"] = "test"

from app.core.database import AsyncSessionLocal, Base, engine  # noqa: E402
from app.core.seed import seed_sandbox_data, seed_schedule_rules  # noqa: E402
from app.main import app  # noqa: E402
from app.rules.date_parser import check_date_validation, parse_pack_date  # noqa: E402
from app.rules.schedule_engine import resolve_schedule_for_medicine  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True)
async def setup_test_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        await seed_schedule_rules(session)
        await seed_sandbox_data(session)
    yield
    await engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


def test_deterministic_date_parser():
    p_mfg = parse_pack_date("FEB/2022", is_expiry=False)
    assert p_mfg.normalized_str == "2022-02"
    assert p_mfg.resolved_date == date(2022, 2, 1)

    p_exp = parse_pack_date("JAN/2024", is_expiry=True)
    assert p_exp.normalized_str == "2024-01"
    assert p_exp.resolved_date == date(2024, 1, 31)

    issues = check_date_validation(p_mfg.resolved_date, p_exp.resolved_date, reference_date=date(2026, 12, 16))
    assert "expiry_date_in_past" in issues

    conflict = check_date_validation(date(2028, 1, 1), date(2027, 1, 1), reference_date=date(2026, 12, 16))
    assert "date_conflict_mfg_after_exp" in conflict


@pytest.mark.asyncio
async def test_effective_date_schedule_rules():
    async with AsyncSessionLocal() as session:
        # Before G.S.R. 377(E) 180-day commencement (13 May 2026 + 180d = 9 Nov 2026)
        pre = await resolve_schedule_for_medicine(
            session, medicine_name="Pregabalin 75 mg", as_of_date=date(2026, 9, 14)
        )
        assert pre.schedule_code == "H"
        assert pre.requires_h1_register is False

        # After 9 Nov 2026 commencement
        post = await resolve_schedule_for_medicine(
            session, medicine_name="Pregabalin 75 mg", as_of_date=date(2026, 11, 10)
        )
        assert post.schedule_code == "H1"
        assert post.requires_h1_register is True
        assert post.retention_years == 3

        # Unknown drug must NEVER default to OTC
        unk = await resolve_schedule_for_medicine(
            session, medicine_name="UnknownNewMolecule 10 mg", as_of_date=date(2026, 12, 16)
        )
        assert unk.schedule_code == "UNVERIFIED"
        assert unk.verified is False


@pytest.mark.asyncio
async def test_end_to_end_ocr_dispensing_qr_privacy_and_isolation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unauthenticated requests must be rejected
        unauth = await client.get("/api/v1/inventory")
        assert unauth.status_code == 401

        # 2. Sign in as ABC Pharmacy Pharmacist
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "pharmacist@abcpharmacy.in", "password": "MediId@2026"},
        )
        assert login_res.status_code == 200
        pharma_token = login_res.json()["access_token"]
        pharma_headers = {"Authorization": f"Bearer {pharma_token}"}

        # 3. Scan real Swimol-650 fixture image
        fixture_path = ROOT / "ai-service" / "fixtures" / "swimol_650.jpeg"
        with fixture_path.open("rb") as fh:
            scan_res = await client.post(
                "/api/v1/stock/scan",
                files={"file": ("swimol_650.jpeg", fh, "image/jpeg")},
                headers=pharma_headers,
            )
        assert scan_res.status_code == 201
        scan_data = scan_res.json()
        assert scan_data["fields"]["medicine_name"]["value"] == "Swimol-650"
        assert scan_data["fields"]["batch_number"]["value"] == "21K-T1388B"
        assert scan_data["schedule_preview"]["schedule_code"] == "OTC"
        job_id = scan_data["job_id"]

        # 4. Expired batch must be blocked unless quarantined
        expired_confirm = await client.post(
            f"/api/v1/stock/scan/{job_id}/confirm",
            json={
                "brand_name": "Swimol-650",
                "generic_name": "Paracetamol",
                "manufacturer_name": "Swisschem Healthcare",
                "batch_number": "21K-T1388B",
                "mfg_raw": "FEB/2022",
                "exp_raw": "JAN/2024",
                "mrp": 20.0,
                "pack_size": "10 tablets",
                "quantity": 10,
                "quarantine_if_expired": False,
            },
            headers=pharma_headers,
        )
        assert expired_confirm.status_code == 422

        # Confirming with quarantine_if_expired=True stores it cleanly as quarantined (not saleable)
        quarantined_confirm = await client.post(
            f"/api/v1/stock/scan/{job_id}/confirm",
            json={
                "brand_name": "Swimol-650",
                "generic_name": "Paracetamol",
                "manufacturer_name": "Swisschem Healthcare",
                "batch_number": "21K-T1388B",
                "mfg_raw": "FEB/2022",
                "exp_raw": "JAN/2024",
                "mrp": 20.0,
                "pack_size": "10 tablets",
                "quantity": 10,
                "quarantine_if_expired": True,
            },
            headers=pharma_headers,
        )
        assert quarantined_confirm.status_code == 201
        assert quarantined_confirm.json()["status"] == "quarantined"

        # 5. Dispense Schedule H1 Pregabalin across TWO batches (FEFO: 40 from PG-2026-A1 + 10 from PG-2026-B2 = 50)
        inv_res = await client.get("/api/v1/inventory?schedule=H1", headers=pharma_headers)
        assert inv_res.status_code == 200
        preg_med_id = inv_res.json()[0]["medicine_id"]

        # Upload prescription (starts pending) -> verify explicitly -> dispense
        pres_res = await client.post(
            "/api/v1/prescriptions/upload",
            files={"file": ("rx.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image/png")},
            data={
                "patient_name": "Rahul Sharma",
                "patient_phone": "9876543210",
                "prescriber_name": "Dr. Nisha Kulkarni",
                "prescriber_reg_no": "MH-2012-48516",
                "prescriber_address": "Kulkarni Neuro Clinic, Pune",
            },
            headers=pharma_headers,
        )
        assert pres_res.status_code == 201
        pres_id = pres_res.json()["prescription_id"]
        assert pres_res.json()["verification_status"] == "pending"

        verify_res = await client.post(
            f"/api/v1/prescriptions/{pres_id}/verify",
            data={"decision": "verified", "notes": "Checked physical Rx"},
            headers=pharma_headers,
        )
        assert verify_res.status_code == 200

        disp_res = await client.post(
            "/api/v1/dispensing",
            json={
                "patient_name": "Rahul Sharma",
                "patient_phone": "9876543210",
                "items": [{"medicine_id": preg_med_id, "quantity": 50}],
                "h1_details": {
                    "prescription_id": pres_id,
                    "prescriber_name": "Dr. Nisha Kulkarni",
                    "prescriber_address": "Kulkarni Neuro Clinic, Pune",
                    "prescriber_reg_no": "MH-2012-48516",
                },
            },
            headers=pharma_headers,
        )
        assert disp_res.status_code == 201
        disp_data = disp_res.json()
        assert disp_data["h1_register_created"] is True
        assert len(disp_data["allocations"]) == 2  # Split across 2 batches in FEFO order!
        assert disp_data["allocations"][0]["batch_number"] == "PG-2026-A1"
        assert disp_data["allocations"][0]["allocated_qty"] == 40
        assert disp_data["allocations"][1]["batch_number"] == "PG-2026-B2"
        assert disp_data["allocations"][1]["allocated_qty"] == 10

        # 6. Anonymous Public QR Lookup: must return exact batches & ZERO patient PII
        qr_res = await client.get(f"/api/v1/medi-id/{disp_data['qr_token']}")
        assert qr_res.status_code == 200
        qr_body = qr_res.text
        assert "Rahul Sharma" not in qr_body
        assert "9876543210" not in qr_body
        assert "PG-2026-A1" in qr_body
        assert "PG-2026-B2" in qr_body

        # 7. Cross-Tenant Isolation: Tenant B cannot see Tenant A's inventory or OCR jobs
        t2_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "pharmacist@apexmedico.in", "password": "MediId@2026"},
        )
        t2_headers = {"Authorization": f"Bearer {t2_login.json()['access_token']}"}
        t2_inv = await client.get("/api/v1/inventory", headers=t2_headers)
        assert t2_inv.status_code == 200
        assert len(t2_inv.json()) == 0
        t2_ocr = await client.get(f"/api/v1/stock/scan/{job_id}", headers=t2_headers)
        assert t2_ocr.status_code == 404

        # 8. Regulator Scoped Oversight: can read ABC Pharmacy H1 register & SHA-256 report, blocked from Tenant B
        reg_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "regulator@cdsco-demo.gov.in", "password": "MediId@2026"},
        )
        reg_headers = {"Authorization": f"Bearer {reg_login.json()['access_token']}"}
        h1_res = await client.get("/api/v1/regulatory/h1-register", headers=reg_headers)
        assert h1_res.status_code == 200
        assert len(h1_res.json()) == 2
        # Patient name is privacy-minimised for regulator
        assert h1_res.json()[0]["patient_ref"].startswith("PAT-")

        rep_res = await client.post(
            "/api/v1/regulatory/reports",
            json={"date_from": "2026-01-01", "date_to": "2027-12-31"},
            headers=reg_headers,
        )
        assert rep_res.status_code == 201
        assert len(rep_res.json()["sha256_digest"]) == 64

        # Regulator attempting to access Tenant B (no grant) must fail with 403
        t2_org_id = t2_login.json()["organization_id"]
        reg_denied = await client.get(
            f"/api/v1/regulatory/h1-register?organization_id={t2_org_id}",
            headers=reg_headers,
        )
        assert reg_denied.status_code == 403

        # 9. Revoke QR token and verify public link immediately becomes unavailable
        rev_res = await client.post(
            f"/api/v1/medi-id/{disp_data['medi_id_id']}/revoke",
            json={"reason": "Bill misprinted"},
            headers=pharma_headers,
        )
        assert rev_res.status_code == 200
        qr_after_revoke = await client.get(f"/api/v1/medi-id/{disp_data['qr_token']}")
        assert qr_after_revoke.status_code == 404

---
title: MEDI-ID
emoji: 💊
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# MEDI-ID — Digital Medicine Identity & Batch Traceability Platform

> **THE STRIP CAN BE CUT. THE MEDICINE IDENTITY SHOULD NOT BE LOST.**

Complete End-to-End MVP built from the MEDI-ID Detailed Implementation & Website Modernization Report.

## Architecture Overview

- **`frontend/`** — React 19 + TypeScript + Vite + Tailwind CSS v4 (Public Landing, Mobile-first `/m/:token` Patient QR view, Pharmacy Console, and Scoped Regulator Portal).
- **`backend/`** — Python 3.12 + FastAPI + SQLAlchemy 2 Async REST API (`/api/v1/*`) with JWT/RBAC, atomic FEFO dispensing, Schedule H1 register, SHA-256 report snapshots, and append-only audit trail.
- **`ai-service/`** — Adaptive **GPU/CPU** OCR & Vision pipeline (OpenCV quality gate & preprocessing + QR/barcode decoder + PaddleOCR / RapidOCR PP-OCRv4 ONNX + spatial field extractor with cropped visual evidence).
- **`supabase/migrations/`** — Supabase-ready PostgreSQL 16 relational schema, multi-tenant Row Level Security (RLS) policies, and effective-date regulatory schedule master.

---

## Quick Start (Local Development)

### 1. Start the Backend API (port 8000)
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```
*API Docs:* `http://127.0.0.1:8000/docs` | *Health & GPU/CPU telemetry:* `http://127.0.0.1:8000/health`

### 2. Start the Frontend (port 5173)
```powershell
cd frontend
npm run dev
```
*Web App:* `http://localhost:5173`

### 3. Run Automated End-to-End Tests
```powershell
.\.venv\Scripts\pytest.exe backend\tests\test_end_to_end.py -v
```

---

## Adaptive GPU / CPU Configuration

Set `MEDI_ID_DEVICE` in `.env` (`auto` | `gpu` | `cpu`, default `auto`):
- **GPU Parallel Processing:** Install `onnxruntime-gpu` (or `paddlepaddle-gpu` + `paddleocr`) in `.venv`. On startup, `ai-service/runtime/device_manager.py` detects CUDA and initializes parallel GPU workers.
- **CPU-Only Fallback:** Automatically falls back to CPU mode with bounded worker threads when no CUDA GPU is available or when `MEDI_ID_DEVICE=cpu`.

---

## Switching to PostgreSQL / Supabase Cloud

1. **Local PostgreSQL 16 (Docker):** Start Docker Desktop, run `docker compose -f infra/docker-compose.yml up -d`, and set `DATABASE_URL=postgresql+asyncpg://medi_id:medi_id_dev_pass@localhost:5433/medi_id` in `.env`.
2. **Supabase Cloud:** Apply the 3 SQL files in `supabase/migrations/` in order, then set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` in `.env`.

---

## Sandbox Demo Accounts (Password: `MediId@2026`)

| Role | Email | Scope |
|---|---|---|
| Pharmacist | `pharmacist@abcpharmacy.in` | ABC Pharmacy (Sandbox) |
| Pharmacy Owner | `owner@abcpharmacy.in` | ABC Pharmacy (Sandbox) |
| Regulator | `regulator@cdsco-demo.gov.in` | Scoped grant for ABC Pharmacy only |
| Tenant B Pharmacist | `pharmacist@apexmedico.in` | Isolated second pharmacy (cross-tenant test) |

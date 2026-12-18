from __future__ import annotations

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

load_dotenv()

from app.api.v1 import auth, dispensing, inventory, medi_id, regulatory, stock
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.seed import seed_sandbox_data, seed_schedule_rules

AI_SERVICE_DIR = str(Path(__file__).resolve().parents[3] / "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

from ocr.gemini_vision import is_gemini_vision_enabled  # noqa: E402
from ocr.paddle_engine import get_ocr_engine  # noqa: E402
from runtime.device_manager import get_compute_runtime  # noqa: E402

logger = logging.getLogger(__name__)
settings = get_settings()


async def _prewarm_ocr_background() -> None:
    try:
        info = await asyncio.to_thread(get_ocr_engine().warmup)
        logger.info("Pre-warmed OCR engine: %s", info)
    except Exception as exc:
        logger.warning("OCR pre-warm skipped: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Create tables automatically in local dev/SQLite; in Postgres/Supabase, run supabase/migrations/
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if settings.database_url.startswith("sqlite"):
            for tbl in ("invoices", "prescriptions"):
                cols = {row[1] for row in (await conn.execute(text(f"PRAGMA table_info({tbl})"))).fetchall()}
                if "patient_email" not in cols:
                    await conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN patient_email VARCHAR(255)"))

    async with AsyncSessionLocal() as session:
        await seed_schedule_rules(session)
        if settings.medi_id_env != "production":
            await seed_sandbox_data(session)

    if os.getenv("MEDI_ID_PREWARM_OCR", "1").strip() != "0":
        asyncio.create_task(_prewarm_ocr_background())
    yield


app = FastAPI(
    title="MEDI-ID Platform API",
    description="AI-assisted medicine intake, batch-level traceability, Schedule H1 compliance, and patient QR verification.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(stock.router, prefix="/api/v1")
app.include_router(inventory.router, prefix="/api/v1")
app.include_router(dispensing.router, prefix="/api/v1")
app.include_router(medi_id.router, prefix="/api/v1")
app.include_router(regulatory.router, prefix="/api/v1")


@app.get("/health")
async def health():
    rt = get_compute_runtime()
    return {
        "status": "ok",
        "environment": settings.medi_id_env,
        "database_dialect": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
        "compute": {
            "device": rt.device,
            "gpu_name": rt.gpu_name,
            "cuda_available": rt.cuda_available,
            "max_workers": rt.max_workers,
            "ocr_backend": rt.ocr_backend,
            "gemini_vision_enabled": is_gemini_vision_enabled(),
        },
    }


# Serve built React SPA when frontend/dist exists (enables single-URL public deployment & QR scanning)
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file():
            try:
                candidate.relative_to(FRONTEND_DIST.resolve())
                return FileResponse(str(candidate))
            except ValueError:
                pass
        return FileResponse(str(FRONTEND_DIST / "index.html"))

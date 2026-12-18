from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, UploadFile

from ocr.paddle_engine import get_ocr_engine
from pipeline import run_medicine_ocr_pipeline
from runtime.device_manager import get_compute_runtime, get_worker_pool

logger = logging.getLogger(__name__)


async def _prewarm_ocr_background() -> None:
    try:
        info = await asyncio.to_thread(get_ocr_engine().warmup)
        logger.info("Pre-warmed OCR engine: %s", info)
    except Exception as exc:
        logger.warning("OCR pre-warm skipped: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("MEDI_ID_PREWARM_OCR", "1").strip() != "0":
        asyncio.create_task(_prewarm_ocr_background())
    yield


app = FastAPI(title="MEDI-ID AI / OCR Inference Service", version="1.0.0", lifespan=lifespan)


@app.get("/health")
async def health():
    rt = get_compute_runtime()
    return {
        "status": "ok",
        "device": rt.device,
        "gpu_name": rt.gpu_name,
        "cuda_available": rt.cuda_available,
        "max_workers": rt.max_workers,
        "ocr_backend": rt.ocr_backend,
    }


@app.post("/infer")
async def infer(file: UploadFile = File(...)):
    raw = await file.read()
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        get_worker_pool(),
        lambda: run_medicine_ocr_pipeline(raw),
    )
    return result

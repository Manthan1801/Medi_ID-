from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List

import cv2
import numpy as np

from capture.quality_check import assess_image_quality, decode_image_with_exif, preprocess_for_ocr
from extraction.field_extractor import (
    compute_validation_issues,
    extract_medicine_fields,
    merge_orientation_fields,
)
from ocr.barcode_decoder import decode_barcodes_and_qr
from ocr.gemini_vision import extract_with_gemini_vision, is_gemini_vision_enabled
from ocr.paddle_engine import get_ocr_engine
from runtime.device_manager import get_compute_runtime


def _run_single_orientation(
    img_bgr: np.ndarray,
    *,
    angle: int,
    date_parser_fn: Callable | None,
):
    engine = get_ocr_engine()
    lines = engine.recognize(img_bgr)
    fields, _issues = extract_medicine_fields(lines, img_bgr, date_parser_fn=date_parser_fn)
    return angle, lines, fields


def _merge_with_gemini_vision(
    local_fields: Dict[str, Dict[str, Any]],
    vision_fields: Dict[str, Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    """Merge Gemini Vision extraction with local OCR, keeping local cropped evidence thumbnails."""
    merged = dict(local_fields)
    for key, vf in vision_fields.items():
        lf = merged.get(key)
        # Prefer Gemini Vision when it produces a candidate value, while preserving local crop evidence if present
        if vf.get("status") == "candidate" and vf.get("value") is not None:
            combined = dict(vf)
            if lf and lf.get("crop_data_url"):
                combined["crop_data_url"] = lf["crop_data_url"]
                combined["bounding_box"] = lf.get("bounding_box")
            merged[key] = combined
        elif lf is None:
            merged[key] = vf
    return merged


def run_medicine_ocr_pipeline(
    image_bytes: bytes,
    *,
    date_parser_fn: Callable | None = None,
) -> Dict[str, Any]:
    """Execute the hybrid local OCR + optional Gemini Vision pipeline on raw uploaded image bytes.

    1. OpenCV EXIF decode, quality gate, smart resize & contrast enhancement.
    2. Independent QR / 1D barcode decode.
    3. Local multi-orientation OCR (0°, plus 90° CW & 270° CW in parallel when needed) for cropped evidence.
    4. Optional Gemini 4 Hydrogen structured vision fallback when GEMINI_API_KEY is configured,
       dramatically improving shiny foil, dot-matrix, generic name, and manufacturer extraction.
    5. Deterministic date validation (never trusting LLM date math or legal schedule decisions).
    """
    t0 = time.perf_counter()
    rt = get_compute_runtime()

    image_bgr = decode_image_with_exif(image_bytes)
    if image_bgr is None:
        return {
            "status": "failed",
            "device_used": rt.device,
            "model": {"name": rt.ocr_backend, "version": "none", "device": rt.device},
            "quality": {
                "passed": False,
                "issues": ["invalid_image_decode"],
                "guidance": "Image could not be decoded. Upload a valid JPG, PNG, or WEBP.",
            },
            "barcodes": [],
            "fields": {},
            "validation_issues": ["invalid_image_decode"],
            "processing_ms": int((time.perf_counter() - t0) * 1000),
        }

    # Step 2: Quality assessment
    quality = assess_image_quality(image_bgr)
    if not quality.passed:
        return {
            "status": "needs_review",
            "device_used": rt.device,
            "model": {"name": rt.ocr_backend, "version": "quality-gate", "device": rt.device},
            "quality": quality.to_dict(),
            "barcodes": [],
            "fields": {},
            "validation_issues": quality.issues,
            "processing_ms": int((time.perf_counter() - t0) * 1000),
        }

    # Step 3: Preprocessing
    enhanced = preprocess_for_ocr(image_bgr)

    # Step 4: Independent QR / Barcode decoding
    barcodes = decode_barcodes_and_qr(enhanced)
    if not barcodes and max(image_bgr.shape[:2]) <= 1800:
        barcodes = decode_barcodes_and_qr(image_bgr)

    # Step 5 & 6: Local OCR 0° pass + Gemini Vision (concurrent by default, or fallback-only)
    vision_mode = os.getenv("GEMINI_VISION_MODE", "parallel").strip().lower()
    use_vision = is_gemini_vision_enabled() and vision_mode != "off"

    engine = get_ocr_engine()
    vision_res = None

    if use_vision and vision_mode == "parallel":
        # Overlap local 0° OCR (~0.9s) with Gemini Vision network I/O
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_local = pool.submit(_run_single_orientation, enhanced, angle=0, date_parser_fn=date_parser_fn)
            f_vision = pool.submit(extract_with_gemini_vision, enhanced, date_parser_fn=date_parser_fn)
            _, lines_0, fields_0 = f_local.result()
            vision_res = f_vision.result()
    else:
        _, lines_0, fields_0 = _run_single_orientation(enhanced, angle=0, date_parser_fn=date_parser_fn)

    model_info = dict(engine.model_info)

    field_sets: List[Dict[str, Dict[str, Any]]] = [fields_0]
    all_raw_lines = [
        {"angle": 0, "text": l.text, "confidence": round(l.confidence, 4), "box": l.box}
        for l in lines_0
    ]

    key_fields = ("medicine_name", "batch_number", "manufacturing_date", "expiry_date", "mrp")
    missing_any = any((fields_0.get(k) or {}).get("value") is None for k in key_fields)

    # Step 6a: In "fallback" mode, only call Gemini Vision when local 0° OCR missed a critical field
    if use_vision and vision_mode == "fallback" and missing_any:
        vision_res = extract_with_gemini_vision(enhanced, date_parser_fn=date_parser_fn)

    # Step 6b: Run local 90° and 270° CPU passes ONLY if Gemini Vision wasn't enabled or failed/timed out
    if missing_any and not (vision_res and vision_res.get("fields")):
        rot90 = cv2.rotate(enhanced, cv2.ROTATE_90_CLOCKWISE)
        rot270 = cv2.rotate(enhanced, cv2.ROTATE_90_COUNTERCLOCKWISE)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f90 = pool.submit(_run_single_orientation, rot90, angle=90, date_parser_fn=date_parser_fn)
            f270 = pool.submit(_run_single_orientation, rot270, angle=270, date_parser_fn=date_parser_fn)
            for fut in (f90, f270):
                ang, r_lines, r_fields = fut.result()
                field_sets.append(r_fields)
                for l in r_lines:
                    all_raw_lines.append(
                        {"angle": ang, "text": l.text, "confidence": round(l.confidence, 4), "box": l.box}
                    )

    merged_fields = merge_orientation_fields(field_sets)

    if vision_res and vision_res.get("fields"):
        merged_fields = _merge_with_gemini_vision(merged_fields, vision_res["fields"])
        model_info["name"] = f"{model_info['name']}+gemini_vision"
        model_info["version"] = f"{model_info['version']}+{vision_res['model_version']}"

    validation_issues = compute_validation_issues(merged_fields, date_parser_fn=date_parser_fn)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "status": "needs_review",
        "device_used": model_info["device"],
        "model": model_info,
        "quality": quality.to_dict(),
        "barcodes": barcodes,
        "fields": merged_fields,
        "raw_lines": all_raw_lines,
        "validation_issues": validation_issues,
        "processing_ms": elapsed_ms,
    }

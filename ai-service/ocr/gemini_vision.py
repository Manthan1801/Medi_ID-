from __future__ import annotations

import base64
import logging
import os
import threading
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_client_lock = threading.Lock()
_cached_client: Any = None
_cached_api_key: str = ""


class MedicinePackVisionSchema(BaseModel):
    brand_name: Optional[str] = Field(
        default=None,
        description="Printed brand or trade name of the medicine (e.g. 'Ondero 5 mg', 'PAN 40', 'Swimol-650'). Null if unreadable.",
    )
    generic_name: Optional[str] = Field(
        default=None,
        description="Printed generic/active ingredient name (e.g. 'Linagliptin', 'Pantoprazole', 'Paracetamol'). Null if not printed.",
    )
    manufacturer_name: Optional[str] = Field(
        default=None,
        description="Printed manufacturer or marketer name (e.g. 'Lupin Ltd.', 'Sun Pharma'). Null if not visible.",
    )
    batch_number: Optional[str] = Field(
        default=None,
        description="Exact printed Batch No. / B.No. / Lot No. Return null if any character is obscured or unreadable—never guess.",
    )
    manufacturing_date_raw: Optional[str] = Field(
        default=None,
        description="Exact printed MFG date (e.g. '07/2026', 'MAR./2026'). Ignore licence numbers like M/717/2016. Null if not visible.",
    )
    expiry_date_raw: Optional[str] = Field(
        default=None,
        description="Exact printed EXP date (e.g. '06/2028', 'AUG./2027'). Null if not visible.",
    )
    mrp: Optional[float] = Field(
        default=None,
        description="Numeric MRP price per strip/pack (e.g. 297.45, 192.80). Null if not visible.",
    )
    pack_size: Optional[str] = Field(
        default=None,
        description="Printed pack quantity (e.g. '15 Tablets', '10 Capsules'). Null if not visible.",
    )
    schedule_warning: Optional[str] = Field(
        default=None,
        description="Printed schedule warning if visible (e.g. 'SCHEDULE H', 'SCHEDULE H1', 'Rx'). Null if not visible.",
    )
    uncertain_fields: List[str] = Field(
        default_factory=list,
        description="Field names with glare, blur, or dot-matrix ambiguity.",
    )


EXTRACTION_PROMPT = (
    "Extract printed fields from this Indian medicine strip/carton in ANY orientation (0/90/180/270 deg). "
    "Rules: 1) Only extract clearly legible text; never guess obscured characters (return null + list in uncertain_fields). "
    "2) Ignore background clutter and licence numbers (e.g. M/717/2016). Return strict JSON."
)


def is_gemini_vision_enabled() -> bool:
    flag = os.getenv("GEMINI_VISION_ENABLED", "true").strip().lower()
    if flag in {"0", "false", "no", "off"}:
        return False
    mode = os.getenv("GEMINI_VISION_MODE", "parallel").strip().lower()
    if mode == "off":
        return False
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def _get_genai_client(api_key: str):
    """Reuse a singleton google-genai Client per API key to preserve HTTP keep-alive connections."""
    global _cached_client, _cached_api_key
    with _client_lock:
        if _cached_client is not None and _cached_api_key == api_key:
            return _cached_client
        from google import genai  # type: ignore

        _cached_client = genai.Client(api_key=api_key)
        _cached_api_key = api_key
        return _cached_client


def _downscale_for_vision(image_bgr: np.ndarray, max_dim: int = 768) -> np.ndarray:
    h, w = image_bgr.shape[:2]
    largest = max(h, w)
    if largest <= max_dim:
        return image_bgr
    scale = float(max_dim) / float(largest)
    return cv2.resize(image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def extract_with_gemini_vision(
    image_bgr: np.ndarray,
    *,
    date_parser_fn=None,
) -> Optional[Dict[str, Any]]:
    """Run Gemini multimodal structured extraction with a real socket timeout and connection reuse.

    Uses a singleton genai.Client and passes `timeout` (in seconds) directly to
    `interactions.create(...)` so stalled requests abort cleanly without leaking worker threads.
    """
    if not is_gemini_vision_enabled():
        return None

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    primary = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    fallback = os.getenv("GEMINI_VISION_FALLBACK_MODEL", "").strip()
    model_chain: List[str] = [primary]
    if fallback and fallback != primary:
        model_chain.append(fallback)

    try:
        timeout_sec = max(2.0, float(os.getenv("GEMINI_VISION_TIMEOUT_SEC", "8.0") or 8.0))
    except ValueError:
        timeout_sec = 8.0

    try:
        max_dim = max(512, int(os.getenv("GEMINI_VISION_MAX_DIM", "768") or 768))
    except ValueError:
        max_dim = 768

    compact = _downscale_for_vision(image_bgr, max_dim=max_dim)
    ok, buf = cv2.imencode(".jpg", compact, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if not ok:
        return None
    image_b64 = base64.b64encode(buf.tobytes()).decode("utf-8")

    client = _get_genai_client(api_key)

    interaction = None
    used_model = None
    for model_name in model_chain:
        try:
            res = client.interactions.create(
                model=model_name,
                store=False,  # Privacy-first: no server-side retention
                timeout=timeout_sec,
                input=[
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {"type": "image", "data": image_b64, "mime_type": "image/jpeg"},
                ],
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": MedicinePackVisionSchema.model_json_schema(),
                },
            )
            if res and res.output_text:
                interaction = res
                used_model = model_name
                break
        except Exception as exc:
            logger.warning(
                "Gemini Vision model %s failed (%s: %s); falling back.",
                model_name,
                type(exc).__name__,
                str(exc)[:160],
            )
            continue

    if not interaction or not interaction.output_text or not used_model:
        return None

    try:
        parsed = MedicinePackVisionSchema.model_validate_json(interaction.output_text)
    except Exception:
        return None

    uncertain = set(parsed.uncertain_fields or [])

    def _field(raw: Optional[str], val: Any, key: str) -> Dict[str, Any]:
        is_unc = key in uncertain or val is None
        return {
            "raw_text": raw,
            "value": None if is_unc else val,
            "confidence": 0.55 if is_unc and raw else (0.95 if not is_unc else 0.0),
            "source": "gemini_vision",
            "status": "unresolved" if is_unc else "candidate",
            "bounding_box": None,
            "crop_data_url": None,
        }

    mfg_norm = None
    if parsed.manufacturing_date_raw and date_parser_fn:
        pm = date_parser_fn(parsed.manufacturing_date_raw, is_expiry=False)
        if not pm.ambiguous:
            mfg_norm = pm.normalized_str
    exp_norm = None
    if parsed.expiry_date_raw and date_parser_fn:
        pe = date_parser_fn(parsed.expiry_date_raw, is_expiry=True)
        if not pe.ambiguous:
            exp_norm = pe.normalized_str

    return {
        "model_version": used_model,
        "fields": {
            "medicine_name": _field(parsed.brand_name, parsed.brand_name, "brand_name"),
            "generic_name": _field(parsed.generic_name, parsed.generic_name, "generic_name"),
            "manufacturer_name": _field(parsed.manufacturer_name, parsed.manufacturer_name, "manufacturer_name"),
            "batch_number": _field(parsed.batch_number, parsed.batch_number, "batch_number"),
            "manufacturing_date": _field(
                parsed.manufacturing_date_raw,
                mfg_norm or parsed.manufacturing_date_raw,
                "manufacturing_date_raw",
            ),
            "expiry_date": _field(
                parsed.expiry_date_raw,
                exp_norm or parsed.expiry_date_raw,
                "expiry_date_raw",
            ),
            "mrp": _field(
                f"{parsed.mrp:.2f}" if parsed.mrp is not None else None,
                parsed.mrp,
                "mrp",
            ),
            "pack_size": _field(parsed.pack_size, parsed.pack_size, "pack_size"),
            "schedule_warning": _field(parsed.schedule_warning, parsed.schedule_warning, "schedule_warning"),
        },
    }

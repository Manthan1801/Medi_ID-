from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from PIL import Image, ImageOps


@dataclass
class QualityReport:
    passed: bool
    width: int
    height: int
    blur_score: float
    glare_ratio: float
    mean_brightness: float
    issues: List[str]
    guidance: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "width": self.width,
            "height": self.height,
            "blur_score": round(self.blur_score, 2),
            "glare_ratio": round(self.glare_ratio, 4),
            "mean_brightness": round(self.mean_brightness, 2),
            "issues": self.issues,
            "guidance": self.guidance,
        }


def decode_image_with_exif(image_bytes: bytes) -> Optional[np.ndarray]:
    """Decode raw image bytes while honoring smartphone EXIF orientation tags."""
    try:
        pil_img = Image.open(io.BytesIO(image_bytes))
        pil_img = ImageOps.exif_transpose(pil_img)
        if pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")
        rgb = np.array(pil_img)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def assess_image_quality(image_bgr: np.ndarray) -> QualityReport:
    """Step 2 of inference pipeline: check resolution, blur, glare, and exposure."""
    h, w = image_bgr.shape[:2]
    # Measure blur on a normalized <=1200px copy so phone 12MP shots and WhatsApp photos share the same scale
    scale = min(1.0, 1200.0 / float(max(h, w)))
    sample = cv2.resize(image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1.0 else image_bgr
    gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)

    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(np.mean(gray))
    glare_ratio = float(np.mean(gray >= 250))

    issues: List[str] = []
    if w < 180 or h < 180:
        issues.append("low_resolution")
    if blur_score < 20.0:
        issues.append("image_too_blurry")
    if glare_ratio > 0.55 and mean_brightness > 230:
        issues.append("excessive_glare")
    if mean_brightness < 30.0:
        issues.append("too_dark")

    guidance = None
    if issues:
        guidance = (
            "Unable to scan clearly, try again! Please hold the medicine pack flat, "
            "improve lighting, avoid foil glare, and move closer."
        )

    passed = not ("low_resolution" in issues or blur_score < 10.0 or mean_brightness < 18.0)
    return QualityReport(
        passed=passed,
        width=w,
        height=h,
        blur_score=blur_score,
        glare_ratio=glare_ratio,
        mean_brightness=mean_brightness,
        issues=issues,
        guidance=guidance,
    )


def preprocess_for_ocr(image_bgr: np.ndarray, *, max_dim: int = 1600) -> np.ndarray:
    """Step 3: Smart resize (downscale 12MP phone photos, upscale tiny labels) + gentle CLAHE."""
    h, w = image_bgr.shape[:2]
    img = image_bgr.copy()

    largest = max(h, w)
    smallest = min(h, w)
    if largest > max_dim:
        scale = float(max_dim) / float(largest)
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    elif smallest < 650:
        scale = min(2.2, 850.0 / float(smallest))
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    # Gentle CLAHE on luminance channel to lift dot-matrix/inkjet contrast on metallic foil strips
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_ch)
    merged = cv2.merge((l_enh, a_ch, b_ch))
    enhanced = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.1)
    return cv2.addWeighted(enhanced, 1.3, blur, -0.3, 0)


def encode_crop_data_url(image_bgr: np.ndarray, box: List[List[int]], pad: int = 10) -> Optional[str]:
    """Generate a compact base64 JPEG thumbnail for a detected text region as pharmacist review evidence."""
    if not box or len(box) < 4:
        return None
    h, w = image_bgr.shape[:2]
    xs = [int(pt[0]) for pt in box]
    ys = [int(pt[1]) for pt in box]
    x1 = max(0, min(xs) - pad)
    y1 = max(0, min(ys) - pad)
    x2 = min(w, max(xs) + pad)
    y2 = min(h, max(ys) + pad)
    if x2 <= x1 or y2 <= y1:
        return None

    crop = image_bgr[y1:y2, x1:x2]
    ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not ok:
        return None
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"

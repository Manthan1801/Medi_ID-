from __future__ import annotations

from typing import Any, Dict, List

import cv2
import numpy as np


def decode_barcodes_and_qr(image_bgr: np.ndarray) -> List[Dict[str, Any]]:
    """Step 4: Independent QR and 1D barcode decoding (never treated as fatal if absent)."""
    results: List[Dict[str, Any]] = []
    seen: set[str] = set()

    # 1. OpenCV built-in QRCodeDetector (works everywhere without external DLLs)
    try:
        detector = cv2.QRCodeDetector()
        ok, decoded_list, points, _ = detector.detectAndDecodeMulti(image_bgr)
        if ok and decoded_list:
            for idx, payload in enumerate(decoded_list):
                if payload and payload not in seen:
                    seen.add(payload)
                    bbox = points[idx].astype(int).tolist() if points is not None else None
                    results.append({
                        "symbology": "QRCODE",
                        "payload": payload,
                        "bounding_box": bbox,
                        "decoder": "opencv_qr",
                    })
        else:
            payload, pts, _ = detector.detectAndDecode(image_bgr)
            if payload and payload not in seen:
                seen.add(payload)
                bbox = pts[0].astype(int).tolist() if pts is not None else None
                results.append({
                    "symbology": "QRCODE",
                    "payload": payload,
                    "bounding_box": bbox,
                    "decoder": "opencv_qr",
                })
    except Exception:
        pass

    # 2. Optional pyzbar for 1D EAN/Code128 barcodes + fallback QR
    try:
        from pyzbar.pyzbar import decode as zbar_decode  # type: ignore

        for obj in zbar_decode(image_bgr):
            payload = obj.data.decode("utf-8", errors="replace").strip()
            if payload and payload not in seen:
                seen.add(payload)
                rect = obj.rect
                bbox = [
                    [rect.left, rect.top],
                    [rect.left + rect.width, rect.top],
                    [rect.left + rect.width, rect.top + rect.height],
                    [rect.left, rect.top + rect.height],
                ]
                results.append({
                    "symbology": str(obj.type),
                    "payload": payload,
                    "bounding_box": bbox,
                    "decoder": "pyzbar",
                })
    except Exception:
        pass

    return results

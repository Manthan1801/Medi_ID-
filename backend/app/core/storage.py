from __future__ import annotations

import uuid
from pathlib import Path
from typing import Set, Tuple

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

settings = get_settings()

ALLOWED_IMAGE_MIMES: Set[str] = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

ALLOWED_PRESCRIPTION_MIMES: Set[str] = ALLOWED_IMAGE_MIMES | {"application/pdf"}

MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def _sniff_mime(data: bytes) -> str | None:
    """Magic-byte sniffing so we never trust client-supplied Content-Type alone."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


async def save_private_upload(
    file: UploadFile,
    *,
    bucket: str,
    tenant_id: str,
    allowed_mimes: Set[str] = ALLOWED_IMAGE_MIMES,
    max_mb: int | None = None,
) -> Tuple[str, str, bytes]:
    """Validate and save an uploaded file to private tenant-scoped storage.

    Returns (relative_path, verified_mime, raw_bytes).
    """
    max_bytes = (max_mb or settings.ocr_max_upload_mb) * 1024 * 1024
    raw = await file.read()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "UPLOAD_EMPTY_FILE",
                    "message": "Uploaded file is empty.",
                    "retryable": True,
                }
            },
        )
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "error": {
                    "code": "UPLOAD_TOO_LARGE",
                    "message": f"File exceeds maximum allowed size of {max_mb or settings.ocr_max_upload_mb} MB.",
                    "retryable": False,
                }
            },
        )

    sniffed = _sniff_mime(raw)
    if sniffed not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={
                "error": {
                    "code": "UNSUPPORTED_FILE_TYPE",
                    "message": "Unsupported file format. Please upload JPG, PNG, WEBP"
                    + (" or PDF." if "application/pdf" in allowed_mimes else "."),
                    "retryable": False,
                }
            },
        )

    ext = MIME_EXTENSIONS[sniffed]
    safe_name = f"{uuid.uuid4().hex}{ext}"
    rel_dir = Path(bucket) / str(tenant_id)
    abs_dir = settings.storage_root / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    abs_path = abs_dir / safe_name
    abs_path.write_bytes(raw)
    return str((rel_dir / safe_name).as_posix()), sniffed, raw

"""Modular private file storage service for guest photos and identity documents.

NOTE: Local disk storage under `backend/private_uploads/` is temporary for local
development only. Render Free local storage is ephemeral across deploys/restarts.
Do not enable permanent production identity-document collection until durable
cloud object storage (e.g., Cloudflare R2 / AWS S3) is configured.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

PRIVATE_UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "private_uploads"
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_PHOTO_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_DOC_MIMES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}


def _safe_ext(filename: str | None, content_type: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in {".jpg", ".jpeg", ".png", ".webp", ".pdf"}:
        return ext
    return {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "application/pdf": ".pdf",
    }.get(content_type, ".bin")


async def save_private_file(
    upload: UploadFile,
    *,
    property_id: int,
    booking_id: int,
    category: str,
    allowed_mimes: set[str],
) -> tuple[str, str, int]:
    """Validate and save an uploaded file outside the public webroot."""
    content_type = (upload.content_type or "").lower().strip()
    if content_type not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{content_type}'.",
        )
    data = await upload.read()
    size = len(data)
    if size == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if size > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File size exceeds the 5 MB limit.",
        )
    rel_dir = Path(f"property_{int(property_id)}") / f"booking_{int(booking_id)}" / category
    target_dir = PRIVATE_UPLOAD_ROOT / rel_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4().hex}{_safe_ext(upload.filename, content_type)}"
    target_path = target_dir / fname
    target_path.write_bytes(data)
    return (rel_dir / fname).as_posix(), content_type, size


def resolve_private_file(rel_path: str) -> Path:
    """Resolve a stored relative path safely inside PRIVATE_UPLOAD_ROOT."""
    candidate = (PRIVATE_UPLOAD_ROOT / rel_path).resolve()
    root_resolved = PRIVATE_UPLOAD_ROOT.resolve()
    if root_resolved not in candidate.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
    if not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    return candidate


def delete_private_file(rel_path: str | None) -> None:
    """Delete a stored private file if it exists."""
    if not rel_path:
        return
    try:
        candidate = (PRIVATE_UPLOAD_ROOT / rel_path).resolve()
        if PRIVATE_UPLOAD_ROOT.resolve() in candidate.parents and candidate.is_file():
            candidate.unlink()
    except OSError:
        pass

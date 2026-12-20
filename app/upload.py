"""Validated image upload helpers for product and partner artwork."""
import base64
import binascii
import os
import re
from pathlib import Path

from .db import Session, Upload

UPLOAD_DIR = Path(__file__).parent.parent / "web" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGES = {
    "image/png": ("png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/jpeg": ("jpg", lambda b: b.startswith(b"\xff\xd8\xff")),
    "image/webp": ("webp", lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
}


async def save_base64_image(base64_data: str, prefix: str = "img") -> str:
    """Validate and save a PNG/JPEG/WebP data URL; return its public URL."""
    if not isinstance(base64_data, str) or not base64_data.startswith("data:"):
        raise ValueError("Invalid image data")
    try:
        header, encoded = base64_data.split(",", 1)
        mime = header[5:].split(";", 1)[0].lower()
        if not header.lower().endswith(";base64") or mime not in ALLOWED_IMAGES:
            raise ValueError("Unsupported image format")
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid image data") from exc

    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be between 1 byte and 5 MB")
    extension, signature_check = ALLOWED_IMAGES[mime]
    if not signature_check(raw):
        raise ValueError("Image content does not match its format")

    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]", "_", str(prefix))[:40] or "img"
    filename = f"{safe_prefix}_{os.urandom(8).hex()}.{extension}"
    async with Session() as s:
        s.add(Upload(name=filename, mime=mime, data=raw))
        await s.commit()
    return f"/static/uploads/{filename}"


async def delete_image(url: str):
    """Delete only files owned by this application's uploads directory."""
    if not url or not url.startswith("/static/uploads/"):
        return
    filename = url.rsplit("/", 1)[-1]
    if not filename or Path(filename).name != filename:
        return
    async with Session() as s:
        row = await s.get(Upload, filename)
        if row:
            await s.delete(row)
            await s.commit()
    filepath = UPLOAD_DIR / filename  # eski (diskda saqlangan) rasmlar
    if filepath.is_file():
        filepath.unlink()

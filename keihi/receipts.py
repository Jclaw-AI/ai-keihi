"""Receipt files: validate, normalize (resize + strip metadata), store."""

from __future__ import annotations

import io
import re
import uuid
from pathlib import Path

from PIL import Image, ImageOps

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
PDF_TYPE = "application/pdf"
MAX_SIDE = 2000
_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|pdf)$")


class ReceiptError(ValueError):
    pass


def sniff_type(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return PDF_TYPE
    return ""


def normalize_image(data: bytes) -> bytes:
    """Re-encode as JPEG: apply EXIF rotation, shrink, and drop all metadata (GPS etc.)."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB")
            im.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            im.save(out, format="JPEG", quality=88, optimize=True)
            return out.getvalue()
    except Exception as exc:  # Pillow raises many error types
        raise ReceiptError("画像を読み込めませんでした") from exc


def save(receipts_dir: Path, data: bytes) -> tuple[str, str]:
    """Store an upload. Returns (stored file name, media type)."""
    kind = sniff_type(data)
    if kind in IMAGE_TYPES:
        data, ext, kind = normalize_image(data), "jpg", "image/jpeg"
    elif kind == PDF_TYPE:
        ext = "pdf"
    else:
        raise ReceiptError("JPEG・PNG・WebP・PDF のみアップロードできます")
    receipts_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (receipts_dir / name).write_bytes(data)
    return name, kind


def resolve(receipts_dir: Path, name: str) -> Path | None:
    """Return the path for a stored name, or None. Rejects anything but our own names."""
    if not _NAME_RE.match(name or ""):
        return None
    p = receipts_dir / name
    return p if p.is_file() else None

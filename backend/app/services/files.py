import uuid
from pathlib import Path

from app.core.config import settings
from app.core.errors import AppError

_TYPES = (
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
)


def sniff_image(payload: bytes) -> tuple[str, str] | None:
    if payload.startswith(_TYPES[0][0]):
        return _TYPES[0][1], _TYPES[0][2]
    if payload.startswith(_TYPES[1][0]):
        return _TYPES[1][1], _TYPES[1][2]
    if len(payload) >= 12 and payload.startswith(b"RIFF") and payload[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None


def save_upload(payload: bytes, folder: str) -> tuple[str, str]:
    if len(payload) > settings.max_upload_bytes:
        raise AppError("FILE_TOO_LARGE", "Images must be 5 MB or smaller", 413)
    sniffed = sniff_image(payload)
    if sniffed is None:
        raise AppError("FILE_TYPE", "Upload a JPEG, PNG, or WebP image", 422)
    kind, ext = sniffed
    relative = Path(folder) / f"{uuid.uuid4()}{ext}"
    destination = Path(settings.upload_dir) / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)
    return str(destination), kind


def safe_path(stored: str) -> Path:
    root = Path(settings.upload_dir).resolve()
    path = Path(stored).resolve()
    if root != path and root not in path.parents:
        raise AppError("NOT_FOUND", "File not found", 404)
    if not path.is_file():
        raise AppError("NOT_FOUND", "File not found", 404)
    return path


def read_upload(path: str) -> bytes:
    return safe_path(path).read_bytes()

"""PNG / JPEG input validation and content hashing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..canonical import sha256_bytes
from ..errors import InputError

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"


@dataclass(frozen=True)
class InputAsset:
    """A validated local image and its content identity."""

    path: Path
    data: bytes
    image_sha256: str
    media_type: str
    size_bytes: int


def _detect_media_type(data: bytes, path: Path) -> str:
    if data.startswith(PNG_SIGNATURE):
        return "image/png"
    if data.startswith(JPEG_SIGNATURE):
        return "image/jpeg"
    raise InputError(f"unsupported image format (expected PNG or JPEG): {path}")


def load_image(path: str | Path) -> InputAsset:
    """Read and validate a PNG or JPEG file without external dependencies."""

    image_path = Path(path)
    if not image_path.exists():
        raise InputError(f"image not found: {image_path}")
    if not image_path.is_file():
        raise InputError(f"image path is not a file: {image_path}")

    try:
        data = image_path.read_bytes()
    except OSError as exc:
        raise InputError(f"failed to read image: {image_path}: {exc}") from exc

    if not data:
        raise InputError(f"image is empty: {image_path}")

    media_type = _detect_media_type(data, image_path)
    return InputAsset(
        path=image_path,
        data=data,
        image_sha256=sha256_bytes(data),
        media_type=media_type,
        size_bytes=len(data),
    )

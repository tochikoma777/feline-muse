"""L0 input tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from feline_muse.errors import InputError
from feline_muse.input import load_image
from helpers import JPEG_MINIMAL, PNG_1X1, sha256, write_image


def test_png_is_accepted_and_hashed(tmp_path: Path) -> None:
    path = write_image(tmp_path, "sample.png", PNG_1X1)
    asset = load_image(path)

    assert asset.media_type == "image/png"
    assert asset.image_sha256 == sha256(PNG_1X1)
    assert asset.size_bytes == len(PNG_1X1)
    assert asset.data == PNG_1X1
    assert asset.path == path


def test_jpeg_is_accepted_by_magic_bytes(tmp_path: Path) -> None:
    path = write_image(tmp_path, "sample.jpg", JPEG_MINIMAL)
    asset = load_image(path)

    assert asset.media_type == "image/jpeg"
    assert asset.image_sha256 == sha256(JPEG_MINIMAL)


def test_same_bytes_produce_same_hash(tmp_path: Path) -> None:
    first = load_image(write_image(tmp_path, "a.png", PNG_1X1))
    second = load_image(write_image(tmp_path, "b.png", PNG_1X1))

    assert first.image_sha256 == second.image_sha256


def test_different_bytes_produce_different_hash(tmp_path: Path) -> None:
    first = load_image(write_image(tmp_path, "a.png", PNG_1X1))
    second = load_image(write_image(tmp_path, "b.jpg", JPEG_MINIMAL))

    assert first.image_sha256 != second.image_sha256


def test_empty_file_is_rejected(tmp_path: Path) -> None:
    path = write_image(tmp_path, "empty.png", b"")

    with pytest.raises(InputError, match="empty"):
        load_image(path)


def test_unsupported_format_is_rejected(tmp_path: Path) -> None:
    path = write_image(tmp_path, "sample.gif", b"GIF89a")

    with pytest.raises(InputError, match="unsupported image format"):
        load_image(path)


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="not found"):
        load_image(tmp_path / "missing.png")


def test_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="not a file"):
        load_image(tmp_path)

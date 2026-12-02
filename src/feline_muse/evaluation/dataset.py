"""L4 fixed image set loading and validation."""

from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canonical import content_hash
from ..errors import DatasetValidationError, InputError
from ..input.image import PNG_SIGNATURE, load_image

HEX64 = re.compile(r"^[0-9a-f]{64}$")
IMAGE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
SUPPORTED_SCHEMA_VERSIONS = frozenset({"1"})

REQUIRED_MANIFEST_FIELDS = frozenset(
    {"schema_version", "dataset_id", "version", "license", "images"}
)
OPTIONAL_MANIFEST_FIELDS = frozenset({"generated_at", "generator"})
REQUIRED_IMAGE_FIELDS = frozenset(
    {"image_id", "file", "width", "height", "sha256", "ground_truth"}
)


def _non_empty_string(value: Any, field: str, source: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DatasetValidationError(f"{source}: field '{field}' must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field: str, source: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise DatasetValidationError(f"{source}: field '{field}' must be a positive integer")
    return value


def _hex(value: Any, field: str, source: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise DatasetValidationError(f"{source}: field '{field}' must be a 64-character hex hash")
    return value


def _validate_file(value: Any, source: str) -> str:
    file = _non_empty_string(value, "file", source)
    if Path(file).is_absolute() or Path(file).name != file or "\\" in file:
        raise DatasetValidationError(
            f"{source}: field 'file' must be a plain filename inside the manifest directory"
        )
    return file


def _validate_ground_truth(value: Any, source: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise DatasetValidationError(f"{source}: field 'ground_truth' must be an object")
    object_count = value.get("object_count")
    if isinstance(object_count, bool) or not isinstance(object_count, int) or object_count <= 0:
        raise DatasetValidationError(
            f"{source}: ground_truth.object_count must be a positive integer"
        )
    summary = value.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise DatasetValidationError(
            f"{source}: ground_truth.summary must be a non-empty string"
        )
    objects = value.get("objects")
    if objects is not None and not isinstance(objects, list):
        raise DatasetValidationError(f"{source}: ground_truth.objects must be an array")
    return value


@dataclass(frozen=True)
class FixedImage:
    """One image in the fixed evaluation set."""

    image_id: str
    relative_file: str
    path: Path
    width: int
    height: int
    sha256: str
    ground_truth: dict[str, Any]

    def payload(self) -> dict[str, Any]:
        return {
            "image_id": self.image_id,
            "file": self.relative_file,
            "width": self.width,
            "height": self.height,
            "sha256": self.sha256,
            "ground_truth": self.ground_truth,
        }


@dataclass(frozen=True)
class FixedSet:
    """A validated fixed image set and its stable content hash."""

    manifest_path: Path
    schema_version: str
    dataset_id: str
    version: str
    license: str
    images: tuple[FixedImage, ...]
    manifest: dict[str, Any]

    @property
    def dataset_sha256(self) -> str:
        payload = {
            "schema_version": self.schema_version,
            "dataset_id": self.dataset_id,
            "version": self.version,
            "license": self.license,
            "images": [
                image.payload()
                for image in sorted(self.images, key=lambda item: item.image_id)
            ],
        }
        return content_hash(payload)

    def image_by_id(self, image_id: str) -> FixedImage:
        for image in self.images:
            if image.image_id == image_id:
                return image
        raise DatasetValidationError(f"unknown image_id: {image_id}")


def _validate_png_dimensions(data: bytes, width: int, height: int, source: str) -> None:
    if not data.startswith(PNG_SIGNATURE) or len(data) < 24:
        return
    actual_width, actual_height = struct.unpack(">II", data[16:24])
    if (actual_width, actual_height) != (width, height):
        raise DatasetValidationError(
            f"{source}: PNG dimensions are {actual_width}x{actual_height}, "
            f"manifest declares {width}x{height}"
        )


def load_fixed_set(manifest_path: str | Path) -> FixedSet:
    """Load and fully validate a fixed image set manifest."""

    path = Path(manifest_path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DatasetValidationError(f"cannot read manifest: {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetValidationError(
            f"invalid manifest JSON: {path}: line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    if not isinstance(data, dict):
        raise DatasetValidationError(f"{path}: manifest must be a JSON object")

    keys = set(data)
    missing = sorted(REQUIRED_MANIFEST_FIELDS - keys)
    if missing:
        raise DatasetValidationError(f"{path}: missing required field(s): {', '.join(missing)}")
    unknown = sorted(keys - REQUIRED_MANIFEST_FIELDS - OPTIONAL_MANIFEST_FIELDS)
    if unknown:
        raise DatasetValidationError(f"{path}: unknown field(s): {', '.join(unknown)}")

    schema_version = _non_empty_string(data["schema_version"], "schema_version", str(path))
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise DatasetValidationError(
            f"{path}: unsupported schema_version '{schema_version}'"
        )

    dataset_id = _non_empty_string(data["dataset_id"], "dataset_id", str(path))
    version = _non_empty_string(data["version"], "version", str(path))
    license_value = _non_empty_string(data["license"], "license", str(path))

    raw_images = data["images"]
    if not isinstance(raw_images, list) or not raw_images:
        raise DatasetValidationError(f"{path}: field 'images' must be a non-empty array")

    images: list[FixedImage] = []
    seen_ids: set[str] = set()
    seen_files: set[str] = set()
    for index, item in enumerate(raw_images):
        source = f"{path}: images[{index}]"
        if not isinstance(item, dict):
            raise DatasetValidationError(f"{source}: image entry must be an object")
        missing_image = sorted(REQUIRED_IMAGE_FIELDS - set(item))
        if missing_image:
            raise DatasetValidationError(
                f"{source}: missing required field(s): {', '.join(missing_image)}"
            )
        unknown_image = sorted(set(item) - REQUIRED_IMAGE_FIELDS)
        if unknown_image:
            raise DatasetValidationError(
                f"{source}: unknown field(s): {', '.join(unknown_image)}"
            )

        image_id = _non_empty_string(item["image_id"], "image_id", source)
        if not IMAGE_ID.fullmatch(image_id):
            raise DatasetValidationError(
                f"{source}: image_id must match [A-Za-z0-9][A-Za-z0-9._-]*"
            )
        if image_id in seen_ids:
            raise DatasetValidationError(f"{source}: duplicate image_id '{image_id}'")
        seen_ids.add(image_id)

        relative_file = _validate_file(item["file"], source)
        if relative_file in seen_files:
            raise DatasetValidationError(f"{source}: duplicate file '{relative_file}'")
        seen_files.add(relative_file)

        width = _positive_int(item["width"], "width", source)
        height = _positive_int(item["height"], "height", source)
        sha256 = _hex(item["sha256"], "sha256", source)
        ground_truth = _validate_ground_truth(item["ground_truth"], source)

        image_path = path.parent / relative_file
        try:
            asset = load_image(image_path)
        except InputError as exc:
            raise DatasetValidationError(f"{source}: {exc}") from exc
        if asset.image_sha256 != sha256:
            raise DatasetValidationError(
                f"{source}: image hash mismatch for {relative_file}: "
                f"declared={sha256}, actual={asset.image_sha256}"
            )
        _validate_png_dimensions(asset.data, width, height, source)

        images.append(
            FixedImage(
                image_id=image_id,
                relative_file=relative_file,
                path=image_path,
                width=width,
                height=height,
                sha256=sha256,
                ground_truth=ground_truth,
            )
        )

    return FixedSet(
        manifest_path=path,
        schema_version=schema_version,
        dataset_id=dataset_id,
        version=version,
        license=license_value,
        images=tuple(images),
        manifest=data,
    )

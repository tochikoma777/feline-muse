#!/usr/bin/env python3
"""Generate the deterministic fixed image set used by L4 evaluation.

The images are synthetic, contain no third-party material, and are dedicated
to the public domain under CC0-1.0. Re-running this script must produce the
same PNG bytes and therefore the same ``image_sha256`` values.

Usage:
    python tools/generate_fixed_set.py
    python tools/generate_fixed_set.py --output datasets/fixed-set-v1
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

Color = tuple[int, int, int]

WHITE: Color = (255, 255, 255)
OFF_WHITE: Color = (246, 242, 234)
LIGHT_GRAY: Color = (232, 232, 232)
DARK_NAVY: Color = (22, 28, 44)
RED: Color = (196, 48, 43)
BLUE: Color = (42, 96, 178)
GREEN: Color = (54, 132, 74)
YELLOW: Color = (232, 190, 46)
BLACK: Color = (28, 28, 28)
GRAY: Color = (110, 110, 110)
LIGHT: Color = (238, 238, 238)

DATASET_ID = "feline-muse-fixed-set-v1"
DATASET_VERSION = "1"
LICENSE = "CC0-1.0"
GENERATED_AT = "2026-12-02T00:00:00Z"
SCHEMA_VERSION = "1"


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


@dataclass
class Canvas:
    """A tiny RGB raster with just enough drawing primitives."""

    width: int
    height: int
    background: Color

    def __post_init__(self) -> None:
        self.pixels = [bytearray(self.background * self.width) for _ in range(self.height)]

    def _fill_span(self, y: int, x0: int, x1: int, color: Color) -> None:
        if not 0 <= y < self.height:
            return
        left = max(0, x0)
        right = min(self.width, x1)
        if left >= right:
            return
        self.pixels[y][left * 3 : right * 3] = bytes(color) * (right - left)

    def rect(self, x0: int, y0: int, x1: int, y1: int, color: Color) -> None:
        for y in range(max(0, y0), min(self.height, y1)):
            self._fill_span(y, x0, x1, color)

    def circle(self, cx: int, cy: int, radius: int, color: Color) -> None:
        for y in range(cy - radius, cy + radius + 1):
            dy = y - cy
            dx = int(math.sqrt(max(0, radius * radius - dy * dy)))
            self._fill_span(y, cx - dx, cx + dx + 1, color)

    def ring(self, cx: int, cy: int, radius: int, thickness: int, color: Color) -> None:
        inner = max(0, radius - thickness)
        for y in range(cy - radius, cy + radius + 1):
            dy = y - cy
            if abs(dy) > radius:
                continue
            outer_dx = int(math.sqrt(max(0, radius * radius - dy * dy)))
            if abs(dy) <= inner:
                inner_dx = int(math.sqrt(max(0, inner * inner - dy * dy)))
            else:
                inner_dx = -1
            if inner_dx >= 0:
                self._fill_span(y, cx - outer_dx, cx - inner_dx + 1, color)
                self._fill_span(y, cx + inner_dx, cx + outer_dx + 1, color)
            else:
                self._fill_span(y, cx - outer_dx, cx + outer_dx + 1, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: Color, thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        half = thickness // 2
        while True:
            self.rect(x - half, y - half, x + half + 1, y + half + 1, color)
            if x == x1 and y == y1:
                break
            err2 = 2 * err
            if err2 >= dy:
                err += dy
                x += sx
            if err2 <= dx:
                err += dx
                y += sy

    def to_png(self) -> bytes:
        raw = b"".join(b"\x00" + bytes(row) for row in self.pixels)
        compressed = zlib.compress(raw, 9)
        header = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", compressed)
            + _png_chunk(b"IEND", b"")
        )


def cup(canvas: Canvas, x: int, y: int, width: int, height: int, color: Color) -> None:
    """A simple cup: body plus handle and a darker rim."""

    canvas.rect(x, y, x + width, y + height, color)
    canvas.rect(x - 2, y - 4, x + width + 2, y, color)
    canvas.ring(x + width + 2, y + height // 2, 12, 5, color)


def bottle(canvas: Canvas, x: int, y: int, width: int, height: int, color: Color) -> None:
    neck = width // 3
    canvas.rect(x, y + 12, x + width, y + height, color)
    canvas.rect(x + neck, y, x + width - neck, y + 12, color)
    canvas.rect(x + neck - 2, y - 3, x + width - neck + 2, y + 2, color)


def table(canvas: Canvas, y: int, color: Color = GRAY) -> None:
    canvas.rect(0, y, canvas.width, y + 4, color)


def scene_01() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, WHITE)
    table(canvas, 150)
    cup(canvas, 28, 84, 44, 54, RED)
    canvas.circle(136, 108, 34, BLUE)
    return canvas, {
        "object_count": 2,
        "summary": "白底；左侧红色杯子，右侧蓝色圆形；下方灰色桌沿。",
        "objects": [
            {"color": "red", "shape": "cup", "position": "left"},
            {"color": "blue", "shape": "circle", "position": "right"},
        ],
    }


def scene_02() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, OFF_WHITE)
    table(canvas, 146)
    cup(canvas, 26, 82, 42, 52, RED)
    cup(canvas, 112, 82, 42, 52, RED)
    return canvas, {
        "object_count": 2,
        "summary": "米白底；两只大小相近的红色杯子并排放在桌沿上。",
        "objects": [
            {"color": "red", "shape": "cup", "position": "left"},
            {"color": "red", "shape": "cup", "position": "right"},
        ],
    }


def scene_03() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, LIGHT_GRAY)
    canvas.rect(0, 164, 192, 168, BLACK)
    bottle(canvas, 122, 42, 38, 112, BLUE)
    return canvas, {
        "object_count": 2,
        "summary": "浅灰底；右侧一只高蓝色瓶子；下方一条黑色横线。",
        "objects": [
            {"color": "blue", "shape": "bottle", "position": "right"},
            {"color": "black", "shape": "horizontal line", "position": "bottom"},
        ],
    }


def scene_04() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, WHITE)
    table(canvas, 156)
    canvas.circle(112, 104, 38, BLUE)
    canvas.rect(44, 66, 108, 130, RED)
    return canvas, {
        "object_count": 2,
        "summary": "白底；红色方块在左，蓝色圆形在右，两者部分重叠，红色在前。",
        "objects": [
            {"color": "red", "shape": "square", "position": "left", "occludes": True},
            {"color": "blue", "shape": "circle", "position": "right", "occluded": True},
        ],
    }


def scene_05() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, (232, 242, 250))
    table(canvas, 150)
    cup(canvas, 12, 94, 34, 44, RED)
    bottle(canvas, 72, 66, 30, 76, GREEN)
    canvas.circle(156, 112, 30, BLUE)
    return canvas, {
        "object_count": 3,
        "summary": "浅蓝底；从左到右为红色杯子、绿色瓶子、蓝色圆形，三件物体。",
        "objects": [
            {"color": "red", "shape": "cup", "position": "left"},
            {"color": "green", "shape": "bottle", "position": "middle"},
            {"color": "blue", "shape": "circle", "position": "right"},
        ],
    }


def scene_06() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, DARK_NAVY)
    table(canvas, 152, (8, 10, 16))
    cup(canvas, 34, 86, 40, 50, LIGHT)
    canvas.circle(136, 110, 32, YELLOW)
    return canvas, {
        "object_count": 2,
        "summary": "深蓝近黑背景；左侧浅灰色杯子，右侧黄色圆形；整体低照度。",
        "objects": [
            {"color": "light gray", "shape": "cup", "position": "left"},
            {"color": "yellow", "shape": "circle", "position": "right"},
        ],
    }


def scene_07() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, WHITE)
    bottle(canvas, 74, 44, 44, 116, GREEN)
    return canvas, {
        "object_count": 1,
        "summary": "白底；中央一只绿色瓶子，没有桌沿或其他物体。",
        "objects": [
            {"color": "green", "shape": "bottle", "position": "center"},
        ],
    }


def scene_08() -> tuple[Canvas, dict]:
    canvas = Canvas(192, 192, OFF_WHITE)
    canvas.circle(78, 100, 46, RED)
    canvas.circle(120, 100, 46, BLUE)
    return canvas, {
        "object_count": 2,
        "summary": "米白底；红色圆形在左，蓝色圆形在右，两个圆形部分重叠。",
        "objects": [
            {"color": "red", "shape": "circle", "position": "left", "occludes": True},
            {"color": "blue", "shape": "circle", "position": "right", "occluded": True},
        ],
    }


SCENES = [
    ("scene-01", scene_01),
    ("scene-02", scene_02),
    ("scene-03", scene_03),
    ("scene-04", scene_04),
    ("scene-05", scene_05),
    ("scene-06", scene_06),
    ("scene-07", scene_07),
    ("scene-08", scene_08),
]


def _write_manifest(path: Path, images: Iterable[dict]) -> None:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "dataset_id": DATASET_ID,
        "version": DATASET_VERSION,
        "license": LICENSE,
        "generated_at": GENERATED_AT,
        "generator": "tools/generate_fixed_set.py",
        "images": list(images),
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_review_template(path: Path, images: Iterable[dict]) -> bool:
    if path.exists():
        return False
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["image_id", "expected_summary", "review_status", "reviewer_notes"])
        for image in images:
            writer.writerow(
                [
                    image["image_id"],
                    image["ground_truth"]["summary"],
                    "unreviewed",
                    "",
                ]
            )
    return True


def _write_readme(path: Path) -> None:
    path.write_text(
        "# Fixed image set v1\n\n"
        "This directory contains a deterministic synthetic image set for L4\n"
        "pipeline evaluation. It is not a satisfaction benchmark and it is not\n"
        "the single 64x64 image used in stage 1.\n\n"
        "- Dataset id: `feline-muse-fixed-set-v1`\n"
        "- License: CC0-1.0 (synthetic images generated for this repository)\n"
        "- Generator: `tools/generate_fixed_set.py`\n"
        "- Manifest: `manifest.json` (image hashes and known ground truth)\n"
        "- Manual review: `manual-review.csv`\n\n"
        "Regenerate with:\n\n"
        "```bash\n"
        "python tools/generate_fixed_set.py\n"
        "```\n\n"
        "Run the L4 evaluation with:\n\n"
        "```bash\n"
        "feline-muse evaluate \\\n"
        "  --dataset datasets/fixed-set-v1/manifest.json \\\n"
        "  --method <method_id> \\\n"
        "  --recipe recipes/deepseek-default.json\n"
        "```\n\n"
        "The manual hit rate stays `N/A` until a claim-level review file is\n"
        "provided with `--review`.\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("datasets/fixed-set-v1"),
        help="output directory (default: datasets/fixed-set-v1)",
    )
    args = parser.parse_args()

    output = args.output
    output.mkdir(parents=True, exist_ok=True)

    images: list[dict] = []
    for image_id, factory in SCENES:
        canvas, ground_truth = factory()
        filename = f"{image_id}.png"
        data = canvas.to_png()
        (output / filename).write_bytes(data)
        images.append(
            {
                "image_id": image_id,
                "file": filename,
                "width": canvas.width,
                "height": canvas.height,
                "sha256": hashlib.sha256(data).hexdigest(),
                "ground_truth": ground_truth,
            }
        )

    _write_manifest(output / "manifest.json", images)
    _write_review_template(output / "manual-review.csv", images)
    _write_readme(output / "README.md")

    print(f"wrote {len(images)} images to {output}")
    for image in images:
        print(f"  {image['image_id']}: {image['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

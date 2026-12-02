"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .analyze import analyze_image
from .dotenv import load_dotenv
from .errors import (
    InferenceConfigError,
    InferenceError,
    InputError,
    MethodError,
    RecipeError,
    RecordError,
)
from .methods.library import MethodLibrary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="feline-muse",
        description="Evidence-linked observation reasoning from static images.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser(
        "analyze",
        help="analyze one static image with one detective method",
    )
    analyze.add_argument("--image", required=True, help="path to a PNG or JPEG image")
    analyze.add_argument("--method", required=True, help="method_id to apply")
    analyze.add_argument("--recipe", required=True, help="path to a recipe JSON file")
    analyze.add_argument("--methods-dir", default="methods", help="method library directory")
    analyze.add_argument("--runs-dir", default="runs", help="append-only run directory")

    listing = subparsers.add_parser(
        "list-methods",
        help="list registered method identifiers",
    )
    listing.add_argument("--methods-dir", default="methods", help="method library directory")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    env_file: str | Path | None = ".env",
) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "list-methods":
        try:
            library = MethodLibrary.from_directory(args.methods_dir)
        except MethodError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print("method_id\tname\tsource_type")
        for method in library.enumerate():
            print(f"{method.method_id}\t{method.name}\t{method.source_type}")
        return 0

    if env_file is not None:
        try:
            load_dotenv(env_file)
        except OSError as exc:
            print(f"error: cannot read env file: {exc}", file=sys.stderr)
            return 2

    try:
        result = analyze_image(
            image_path=args.image,
            method_id=args.method,
            recipe_path=args.recipe,
            methods_dir=args.methods_dir,
            runs_dir=args.runs_dir,
        )
    except (InputError, MethodError, RecipeError, InferenceConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (InferenceError, RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    record = result.record
    print(f"status: {record['status']}")
    print(f"observation_id: {record['observation_id']}")
    print(f"record: {result.path}")
    print(f"record_created: {str(result.created).lower()}")

    if record["status"] == "success":
        for index, claim in enumerate(record["claims"], 1):
            print(f"claim {index}: {claim['text']}")
            print(f"  evidence: {claim['evidence']}")
            print(f"  confidence: {claim['confidence']}")
        return 0

    print(f"error: {record['error']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

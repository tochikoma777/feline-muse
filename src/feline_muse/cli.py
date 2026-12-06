"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .analyze import analyze_image
from .cost import budget_warnings, iter_records, summarize_costs
from .dotenv import load_dotenv
from .errors import (
    EvaluationError,
    InferenceConfigError,
    InferenceError,
    InputError,
    MethodError,
    RecipeError,
    RecordError,
)
from .evaluation.run import report_evaluation, run_evaluation
from .methods.library import MethodLibrary
from .records.store import ObservationStore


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

    evaluate = subparsers.add_parser(
        "evaluate",
        help="run a fixed image set through L0-L3 and store L4 metrics",
    )
    evaluate.add_argument("--dataset", required=True, help="path to fixed-set manifest.json")
    evaluate.add_argument("--method", required=True, help="method_id to apply")
    evaluate.add_argument("--recipe", required=True, help="path to a recipe JSON file")
    evaluate.add_argument("--methods-dir", default="methods", help="method library directory")
    evaluate.add_argument("--runs-dir", default="runs", help="append-only run directory")
    evaluate.add_argument(
        "--review",
        default=None,
        help="optional claim-level review CSV (observation_id,claim_index,verdict)",
    )

    report = subparsers.add_parser(
        "report",
        help="recompute L4 metrics for an existing run with a review CSV",
    )
    report.add_argument("--run", required=True, help="existing run_id")
    report.add_argument("--review", required=True, help="claim-level review CSV")
    report.add_argument("--runs-dir", default="runs", help="append-only run directory")

    web = subparsers.add_parser("web", help="run the local web UI")
    web.add_argument("--host", default="127.0.0.1", help="bind address")
    web.add_argument("--port", type=int, default=8765, help="bind port")
    web.add_argument("--methods-dir", default="methods", help="method library directory")
    web.add_argument("--recipes-dir", default="recipes", help="recipe directory")
    web.add_argument("--runs-dir", default="runs", help="append-only run directory")

    listing = subparsers.add_parser(
        "list-methods",
        help="list registered method identifiers",
    )
    listing.add_argument("--methods-dir", default="methods", help="method library directory")

    cost = subparsers.add_parser(
        "cost",
        help="summarize estimated cost from recorded usage (read-only)",
    )
    cost.add_argument("--runs-dir", default="runs", help="append-only run directory")
    return parser


def _print_metric(name: str, metric: dict[str, object]) -> None:
    print(f"{name}: {metric['display']} ({metric['numerator']}/{metric['denominator']})")


def _print_budget_warnings(
    runs_dir: str | Path, records: list[dict[str, object]]
) -> None:
    stored = iter_records(runs_dir)
    for record in records:
        for warning in budget_warnings(record, stored):
            print(warning)


def _run_cost(args: argparse.Namespace) -> int:
    summary = summarize_costs(iter_records(args.runs_dir))
    for name in ("today", "month", "all"):
        bucket = summary[name]
        print(
            f"{name}: calls={bucket['calls']} "
            f"estimated_cny={bucket['estimated_cny']:.4f}"
        )
    print("note: estimates from recorded usage; not a bill")
    return 0


def _run_evaluate(args: argparse.Namespace) -> int:
    try:
        result = run_evaluation(
            dataset_path=args.dataset,
            method_id=args.method,
            recipe_path=args.recipe,
            methods_dir=args.methods_dir,
            runs_dir=args.runs_dir,
            review_path=args.review,
        )
    except (InputError, MethodError, RecipeError, InferenceConfigError, EvaluationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (InferenceError, RecordError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    record = result.record
    print(f"run_id: {record['run_id']}")
    print(f"record: {result.path}")
    print(f"run_created: {str(result.created).lower()}")
    print(f"dataset_sha256: {record['dataset_sha256']}")
    print(f"method_id: {record['method_id']}")
    print(f"config_hash: {record['config_hash']}")
    print(
        f"total: {record['total_runs']} "
        f"success: {record['success_count']} "
        f"failure: {record['failure_count']}"
    )
    metrics = record["metrics"]
    for name in (
        "claims_per_image",
        "evidence_traceability_rate",
        "confidence_completeness_rate",
        "manual_hit_rate",
    ):
        _print_metric(name, metrics[name])
    print(f"review_template: {result.review_template}")
    for failure in record["failures"]:
        print(
            f"failure: {failure['image_id']} {failure['observation_id']} {failure['error']}",
            file=sys.stderr,
        )

    store = ObservationStore(args.runs_dir)
    run_records: list[dict[str, object]] = []
    for observation_id in record.get("observation_ids", []):
        try:
            run_records.append(store.read(observation_id))
        except RecordError:
            continue
    _print_budget_warnings(args.runs_dir, run_records)
    return 0


def _run_report(args: argparse.Namespace) -> int:
    try:
        result = report_evaluation(
            run_id=args.run,
            review_path=args.review,
            runs_dir=args.runs_dir,
        )
    except EvaluationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    record = result.record
    print(f"run_id: {record['run_id']}")
    print(f"record: {result.path}")
    print(f"run_created: {str(result.created).lower()}")
    print(f"source_run: {args.run}")
    print(f"review_source: {record['review_source']}")
    print(
        f"total: {record['total_runs']} "
        f"success: {record['success_count']} "
        f"failure: {record['failure_count']}"
    )
    metrics = record["metrics"]
    for name in (
        "claims_per_image",
        "evidence_traceability_rate",
        "confidence_completeness_rate",
        "manual_hit_rate",
    ):
        _print_metric(name, metrics[name])
    return 0


def _run_web(args: argparse.Namespace) -> int:
    from .web.server import WebConfig, run_server

    config = WebConfig(
        host=args.host,
        port=args.port,
        methods_dir=Path(args.methods_dir),
        recipes_dir=Path(args.recipes_dir),
        runs_dir=Path(args.runs_dir),
    )
    try:
        run_server(config)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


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

    if args.command == "report":
        return _run_report(args)

    if args.command == "cost":
        return _run_cost(args)

    if env_file is not None:
        try:
            load_dotenv(env_file)
        except OSError as exc:
            print(f"error: cannot read env file: {exc}", file=sys.stderr)
            return 2

    if args.command == "evaluate":
        return _run_evaluate(args)
    if args.command == "web":
        return _run_web(args)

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
    _print_budget_warnings(args.runs_dir, [record])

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

"""Command-line interface."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from .client import AuthError, connect
from .exporter import date_range, export
from .metrics import METRICS, METRICS_BY_KEY


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="garmin-exporter", description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Holds the API key, token cache and export/ (default: ./data)",
    )
    parser.add_argument(
        "--api-key-file",
        type=Path,
        default=None,
        help="Personal API key file (default: <data-dir>/personal-api-key.secret)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("export", help="Export metrics to Markdown files")
    run.add_argument("--days", type=int, default=7, help="Days back to refresh")
    run.add_argument(
        "--metric",
        action="append",
        choices=sorted(METRICS_BY_KEY),
        help="Metric to export (repeatable; default: all)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING)

    if args.days < 1:
        print("--days must be at least 1", file=sys.stderr)
        return 2
    api_key_file: Path = args.api_key_file or (
        args.data_dir / "personal-api-key.secret"
    )
    metrics = (
        tuple(METRICS_BY_KEY[key] for key in args.metric) if args.metric else METRICS
    )
    try:
        with connect(api_key_file, args.data_dir / "personal-api-token.json") as api:
            changed = export(
                api,
                args.data_dir / "export",
                date_range(date.today(), args.days),
                metrics,
            )
    except AuthError as error:
        print(error, file=sys.stderr)
        return 1

    for path in changed:
        print(f"Updated {path}")
    if not changed:
        print("No changes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

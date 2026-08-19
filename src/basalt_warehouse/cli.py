"""Command-line interface for Basalt Warehouse operations."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from .database import Warehouse, WarehouseError
from .ingestion import IngestionError, WarehouseIngestor

DEFAULT_DATABASE = ".basalt/basalt.duckdb"


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError(
            "timestamp must include a UTC offset, for example 2026-08-19T00:00:00Z"
        )
    return parsed


def _warehouse(args: argparse.Namespace) -> Warehouse:
    return Warehouse(Path(args.database))


def _cmd_init(args: argparse.Namespace) -> int:
    applied = _warehouse(args).migrate()
    print(json.dumps({"database": args.database, "applied_migrations": applied}, indent=2))
    return 0


def _cmd_ingest(args: argparse.Namespace) -> int:
    report = WarehouseIngestor(_warehouse(args), __version__).ingest_file(
        args.source,
        source_format=args.format,
        scope_key=args.scope,
        jsonl_started_at=args.started_at,
        jsonl_completed_at=args.completed_at,
    )
    print(
        json.dumps(
            {
                "batch_id": str(report.batch_id),
                "source_sha256": report.source_sha256,
                "source_format": report.source_format,
                "status": report.status,
                "duplicate": report.duplicate,
                "scan_ids": [str(scan_id) for scan_id in report.scan_ids],
                "observations_inserted": report.observations_inserted,
            },
            indent=2,
        )
    )
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    warehouse = _warehouse(args)
    if not warehouse.path.exists():
        print(f"warehouse database does not exist: {warehouse.path}", file=sys.stderr)
        return 2
    with warehouse.connect(read_only=True) as connection:
        payload: dict[str, Any] = {
            "database": str(warehouse.path),
            "migrations": connection.execute(
                "SELECT count(*) FROM raw.schema_migrations"
            ).fetchone()[0],
            "batches": connection.execute("SELECT count(*) FROM raw.ingest_batches").fetchone()[0],
            "scan_runs": connection.execute("SELECT count(*) FROM raw.scan_runs").fetchone()[0],
            "observations": connection.execute(
                "SELECT count(*) FROM raw.finding_observations"
            ).fetchone()[0],
            "latest_scan_completed_at": connection.execute(
                "SELECT max(completed_at) FROM raw.scan_runs"
            ).fetchone()[0],
        }
    print(json.dumps(payload, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="basalt-warehouse",
        description="Initialize and ingest normalized Basalt findings into a DuckDB warehouse.",
    )
    parser.add_argument("--version", action="version", version=f"basalt-warehouse {__version__}")
    parser.add_argument("--database", default=DEFAULT_DATABASE, help="DuckDB warehouse file path")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Apply versioned warehouse migrations")
    p_init.set_defaults(func=_cmd_init)

    p_ingest = sub.add_parser("ingest", help="Atomically ingest one Basalt artifact")
    p_ingest.add_argument("source", help="Native Basalt JSON or flattened JSONL artifact")
    p_ingest.add_argument("--format", choices=["auto", "basalt", "jsonl"], default="auto")
    p_ingest.add_argument("--scope", help="Required stable scan scope for flattened JSONL")
    p_ingest.add_argument(
        "--started-at", type=_parse_timestamp, help="Required scan start time for flattened JSONL"
    )
    p_ingest.add_argument(
        "--completed-at",
        type=_parse_timestamp,
        help="Required scan completion time for flattened JSONL",
    )
    p_ingest.set_defaults(func=_cmd_ingest)

    p_status = sub.add_parser("status", help="Show warehouse inventory and latest scan watermark")
    p_status.set_defaults(func=_cmd_status)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a shell-compatible exit status."""

    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (IngestionError, WarehouseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

"""Tests for warehouse operational command-line behavior."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from basalt_core import get_emitter

from basalt_warehouse.cli import _parse_timestamp, main

from .helpers import finding, scan_result, write_native_result


def test_init_ingest_and_status_form_a_local_operational_flow(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "warehouse.duckdb"
    artifact = write_native_result(
        tmp_path / "scan.json",
        scan_result(0, [finding("aws.s3-bucket-public", "bucket-a")]),
    )

    assert main(["--database", str(database), "init"]) == 0
    initialized = json.loads(capsys.readouterr().out)
    assert initialized["applied_migrations"] == ["001_initial"]

    assert main(["--database", str(database), "ingest", str(artifact)]) == 0
    ingested = json.loads(capsys.readouterr().out)
    assert ingested["observations_inserted"] == 1

    assert main(["--database", str(database), "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["batches"] == 1
    assert status["scan_runs"] == 1
    assert status["observations"] == 1


def test_status_requires_an_existing_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--database", str(tmp_path / "missing.duckdb"), "status"]) == 2
    assert "does not exist" in capsys.readouterr().err


def test_jsonl_ingest_error_is_reported_as_configuration_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "findings.jsonl"
    source.write_text(
        get_emitter("jsonl").emit_json(
            scan_result(0, [finding("aws.s3-bucket-public", "bucket-a")])
        ),
        encoding="utf-8",
    )

    assert main(["--database", str(tmp_path / "warehouse.duckdb"), "ingest", str(source)]) == 2
    assert "lacks scan-run metadata" in capsys.readouterr().err


def test_timestamp_parser_requires_timezone() -> None:
    with pytest.raises(SystemExit):
        # argparse converters surface ArgumentTypeError as a command-line exit.
        main(["ingest", "input.jsonl", "--started-at", "2026-08-19T00:00:00"])

    assert _parse_timestamp("2026-08-19T00:00:00Z").utcoffset() is not None

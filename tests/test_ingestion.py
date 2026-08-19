"""End-to-end tests for atomic Basalt artifact ingestion."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from basalt_core import get_emitter

from basalt_warehouse import IngestionError, Warehouse, WarehouseIngestor
from basalt_warehouse import __version__ as warehouse_version

from .helpers import BASE_TIME, finding, scan_result, write_native_result


def _ingestor(tmp_path: Path) -> tuple[Warehouse, WarehouseIngestor]:
    warehouse = Warehouse(tmp_path / "warehouse.duckdb")
    return warehouse, WarehouseIngestor(warehouse, warehouse_version)


def test_native_artifact_preserves_scan_provenance_and_finding_payload(tmp_path: Path) -> None:
    warehouse, ingestor = _ingestor(tmp_path)
    artifact = write_native_result(
        tmp_path / "scan.json",
        scan_result(0, [finding("aws.s3-bucket-public", "bucket-a")]),
    )

    report = ingestor.ingest_file(artifact)

    assert report.status == "committed"
    assert report.observations_inserted == 1
    with warehouse.connect(read_only=True) as connection:
        scan = connection.execute(
            "SELECT scanner, scan_provider, scope_key, checks_run, status FROM raw.scan_runs"
        ).fetchone()
        observation = connection.execute(
            """
            SELECT fingerprint, risk_score, control_ids, evidence, raw_payload
            FROM raw.finding_observations
            """
        ).fetchone()
    assert scan == (
        "basalt-aws",
        "aws",
        "scanner=basalt-aws|provider=aws|account=111122223333|regions=us-east-1",
        1,
        "complete",
    )
    assert observation is not None
    assert observation[0]
    assert observation[1] > 0
    assert "cis-aws:storage.bucket-public-access" in str(observation[2])
    assert "test evidence" in str(observation[3])
    assert '"rule_id"' in str(observation[4])


def test_empty_native_scan_is_stored_as_an_authoritative_scan_boundary(tmp_path: Path) -> None:
    warehouse, ingestor = _ingestor(tmp_path)
    artifact = write_native_result(tmp_path / "empty.json", scan_result(0, []))

    report = ingestor.ingest_file(artifact)

    assert report.observations_inserted == 0
    with warehouse.connect(read_only=True) as connection:
        assert connection.execute("SELECT count(*) FROM raw.scan_runs").fetchone()[0] == 1
        assert (
            connection.execute("SELECT count(*) FROM raw.finding_observations").fetchone()[0] == 0
        )


def test_reingesting_identical_source_is_idempotent(tmp_path: Path) -> None:
    warehouse, ingestor = _ingestor(tmp_path)
    artifact = write_native_result(
        tmp_path / "scan.json",
        scan_result(0, [finding("aws.s3-bucket-public", "bucket-a")]),
    )

    first = ingestor.ingest_file(artifact)
    second = ingestor.ingest_file(artifact)

    assert not first.duplicate
    assert second.duplicate
    assert second.batch_id == first.batch_id
    with warehouse.connect(read_only=True) as connection:
        assert connection.execute("SELECT count(*) FROM raw.ingest_batches").fetchone()[0] == 1
        assert (
            connection.execute("SELECT count(*) FROM raw.finding_observations").fetchone()[0] == 1
        )


def test_invalid_artifact_never_creates_a_partial_batch(tmp_path: Path) -> None:
    warehouse, ingestor = _ingestor(tmp_path)
    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"findings": [}', encoding="utf-8")

    with pytest.raises(IngestionError, match="invalid basalt artifact"):
        ingestor.ingest_file(invalid)

    warehouse.migrate()
    with warehouse.connect(read_only=True) as connection:
        assert connection.execute("SELECT count(*) FROM raw.ingest_batches").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM raw.scan_runs").fetchone()[0] == 0


def test_jsonl_requires_explicit_missing_scan_boundary_metadata(tmp_path: Path) -> None:
    _, ingestor = _ingestor(tmp_path)
    result = scan_result(0, [finding("aws.s3-bucket-public", "bucket-a")])
    source = tmp_path / "findings.jsonl"
    source.write_text(get_emitter("jsonl").emit_json(result), encoding="utf-8")

    with pytest.raises(IngestionError, match="lacks scan-run metadata"):
        ingestor.ingest_file(source)


def test_jsonl_ingests_when_boundary_and_scope_are_explicit(tmp_path: Path) -> None:
    warehouse, ingestor = _ingestor(tmp_path)
    result = scan_result(0, [finding("aws.s3-bucket-public", "bucket-a")])
    source = tmp_path / "findings.jsonl"
    source.write_text(get_emitter("jsonl").emit_json(result), encoding="utf-8")

    report = ingestor.ingest_file(
        source,
        scope_key="scanner=basalt-aws|provider=aws|account=111122223333|regions=us-east-1",
        jsonl_started_at=BASE_TIME,
        jsonl_completed_at=BASE_TIME + timedelta(minutes=2),
    )

    assert report.source_format == "jsonl"
    assert report.observations_inserted == 1
    with warehouse.connect(read_only=True) as connection:
        assert connection.execute("SELECT source_format FROM raw.scan_runs").fetchone() == (
            "jsonl",
        )

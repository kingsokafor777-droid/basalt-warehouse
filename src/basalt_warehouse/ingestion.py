"""Atomic and idempotent ingestion of Basalt scanner artifacts into DuckDB."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

import duckdb
from basalt_core import ScanResult

from .contracts import PreparedFinding, PreparedScan, WarehouseContractError
from .database import Warehouse

__all__ = ["IngestReport", "IngestionError", "WarehouseIngestor"]


class IngestionError(RuntimeError):
    """Raised when a scanner artifact cannot be safely ingested as a complete unit."""


@dataclass(frozen=True)
class IngestReport:
    """Auditable result of one requested source-file ingest."""

    batch_id: UUID
    source_sha256: str
    source_format: str
    status: str
    scan_ids: tuple[UUID, ...]
    observations_inserted: int
    duplicate: bool = False


class WarehouseIngestor:
    """Ingest native Basalt and bounded JSONL scanner output without recomputing findings."""

    _FORMATS = frozenset({"auto", "basalt", "jsonl"})

    def __init__(self, warehouse: Warehouse, warehouse_version: str) -> None:
        self.warehouse = warehouse
        self.warehouse_version = warehouse_version

    def ingest_file(
        self,
        source: str | Path,
        *,
        source_format: str = "auto",
        scope_key: str | None = None,
        jsonl_started_at: datetime | None = None,
        jsonl_completed_at: datetime | None = None,
    ) -> IngestReport:
        """Validate and atomically ingest one local scanner artifact.

        Native ``basalt`` documents retain full scan provenance, including empty scans. JSONL is
        supported for flattened historical observations only when callers supply the omitted
        run boundary and scope metadata explicitly.
        """

        path = Path(source).expanduser()
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise IngestionError(f"could not read {path}: {exc}") from exc
        digest = hashlib.sha256(raw).hexdigest()
        resolved_format = self._resolve_format(path, source_format)
        scans = self._prepare_scans(
            raw,
            digest,
            resolved_format,
            scope_key,
            jsonl_started_at,
            jsonl_completed_at,
        )
        self.warehouse.migrate()
        batch_id = uuid5(NAMESPACE_URL, f"basalt-warehouse:batch:{digest}")
        with self.warehouse.connect() as connection:
            connection.execute("BEGIN TRANSACTION")
            try:
                previous = connection.execute(
                    "SELECT batch_id FROM raw.ingest_batches WHERE source_sha256 = ?", [digest]
                ).fetchone()
                if previous is not None:
                    scan_ids = tuple(
                        UUID(str(row[0]))
                        for row in connection.execute(
                            "SELECT scan_id FROM raw.scan_runs WHERE batch_id = ? ORDER BY scan_id",
                            [str(previous[0])],
                        ).fetchall()
                    )
                    connection.execute("COMMIT")
                    return IngestReport(
                        batch_id=UUID(str(previous[0])),
                        source_sha256=digest,
                        source_format=resolved_format,
                        status="duplicate",
                        scan_ids=scan_ids,
                        observations_inserted=0,
                        duplicate=True,
                    )
                self._insert_batch(connection, batch_id, path, digest, resolved_format, scans)
                for scan in scans:
                    self._insert_scan(connection, batch_id, scan)
                    self._insert_findings(connection, scan)
                connection.execute("COMMIT")
            except Exception as exc:
                connection.execute("ROLLBACK")
                if isinstance(exc, IngestionError):
                    raise
                raise IngestionError(f"could not ingest {path}: {exc}") from exc
        return IngestReport(
            batch_id=batch_id,
            source_sha256=digest,
            source_format=resolved_format,
            status="committed",
            scan_ids=tuple(scan.scan_id for scan in scans),
            observations_inserted=sum(len(scan.findings) for scan in scans),
        )

    def _prepare_scans(
        self,
        raw: bytes,
        digest: str,
        source_format: str,
        scope_key: str | None,
        jsonl_started_at: datetime | None,
        jsonl_completed_at: datetime | None,
    ) -> tuple[PreparedScan, ...]:
        try:
            if source_format == "basalt":
                result = ScanResult.model_validate_json(raw)
                scan_id = uuid5(NAMESPACE_URL, f"basalt-warehouse:scan:{digest}:0")
                scope = scope_key or self._native_scope_key(result)
                return (PreparedScan.from_result(result, scan_id, scope),)
            return self._prepare_jsonl(
                raw,
                digest,
                scope_key,
                jsonl_started_at,
                jsonl_completed_at,
            )
        except (ValueError, WarehouseContractError) as exc:
            raise IngestionError(f"invalid {source_format} artifact: {exc}") from exc

    def _prepare_jsonl(
        self,
        raw: bytes,
        digest: str,
        scope_key: str | None,
        started_at: datetime | None,
        completed_at: datetime | None,
    ) -> tuple[PreparedScan, ...]:
        if scope_key is None or started_at is None or completed_at is None:
            raise IngestionError(
                "JSONL lacks scan-run metadata; provide --scope, --started-at, and --completed-at"
            )
        if started_at.tzinfo is None or completed_at.tzinfo is None:
            raise IngestionError("JSONL scan timestamps must be timezone-aware")
        if completed_at < started_at:
            raise IngestionError("JSONL completed_at cannot be earlier than started_at")
        findings: list[PreparedFinding] = []
        for line_number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise IngestionError(
                    f"JSONL line {line_number} is not valid JSON: {exc.msg}"
                ) from exc
            if not isinstance(payload, dict):
                raise IngestionError(f"JSONL line {line_number} must contain an object")
            try:
                findings.append(PreparedFinding.from_jsonl(payload))
            except WarehouseContractError as exc:
                raise IngestionError(f"JSONL line {line_number}: {exc}") from exc
        if not findings:
            raise IngestionError(
                "JSONL cannot represent an empty scan; ingest the native Basalt document"
            )
        scanner_values = {(item.scanner, item.scanner_version, item.provider) for item in findings}
        schema_versions = {item.schema_version for item in findings}
        if len(scanner_values) != 1 or len(schema_versions) != 1:
            raise IngestionError(
                "JSONL source must represent one scanner, provider, and schema version"
            )
        scanner, scanner_version, provider = next(iter(scanner_values))
        scan_id = uuid5(NAMESPACE_URL, f"basalt-warehouse:scan:{digest}:0")
        return (
            PreparedScan(
                scan_id=scan_id,
                schema_version=next(iter(schema_versions)),
                scanner=scanner,
                scanner_version=scanner_version,
                scan_provider=provider,
                scope_key=scope_key,
                account=None,
                regions="[]",
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=(completed_at - started_at).total_seconds(),
                checks_run=len(findings),
                scan_errors="[]",
                status="complete",
                source_format="jsonl",
                findings=tuple(findings),
            ),
        )

    @classmethod
    def _resolve_format(cls, path: Path, source_format: str) -> str:
        requested = source_format.casefold()
        if requested not in cls._FORMATS:
            raise IngestionError(f"unsupported source format {source_format!r}")
        if requested != "auto":
            return requested
        return "jsonl" if path.suffix.casefold() in {".jsonl", ".ndjson"} else "basalt"

    @staticmethod
    def _native_scope_key(result: ScanResult) -> str:
        metadata = result.metadata
        regions = ",".join(sorted(metadata.regions)) or "-"
        return "|".join(
            [
                f"scanner={metadata.scanner}",
                f"provider={metadata.provider.value}",
                f"account={metadata.account or '-'}",
                f"regions={regions}",
            ]
        )

    def _insert_batch(
        self,
        connection: duckdb.DuckDBPyConnection,
        batch_id: UUID,
        path: Path,
        digest: str,
        source_format: str,
        scans: Iterable[PreparedScan],
    ) -> None:
        count = sum(len(scan.findings) for scan in scans)
        connection.execute(
            """
            INSERT INTO raw.ingest_batches (
                batch_id, source_path, source_sha256, source_format, ingested_at,
                accepted_records, rejected_records, status, warehouse_version
            ) VALUES (?, ?, ?, ?, current_timestamp, ?, 0, 'committed', ?)
            """,
            [
                str(batch_id),
                str(path.resolve()),
                digest,
                source_format,
                count,
                self.warehouse_version,
            ],
        )

    @staticmethod
    def _insert_scan(
        connection: duckdb.DuckDBPyConnection, batch_id: UUID, scan: PreparedScan
    ) -> None:
        connection.execute(
            """
            INSERT INTO raw.scan_runs (
                scan_id, batch_id, schema_version, scanner, scanner_version, scan_provider,
                scope_key, account, regions, started_at, completed_at, duration_seconds,
                checks_run, scan_errors, status, source_format, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, current_timestamp)
            """,
            [
                str(scan.scan_id),
                str(batch_id),
                scan.schema_version,
                scan.scanner,
                scan.scanner_version,
                scan.scan_provider,
                scan.scope_key,
                scan.account,
                scan.regions,
                scan.started_at,
                scan.completed_at,
                scan.duration_seconds,
                scan.checks_run,
                scan.scan_errors,
                scan.status,
                scan.source_format,
            ],
        )

    @staticmethod
    def _insert_findings(connection: duckdb.DuckDBPyConnection, scan: PreparedScan) -> None:
        if not scan.findings:
            return
        columns = (
            "observation_id, scan_id, fingerprint, schema_version, rule_id, title, description, "
            "severity, severity_rank, risk_score, risk_band, exposure, exploitability, "
            "finding_state, provider, resource_urn, resource_uid, resource_type, resource_name, "
            "resource_account, resource_region, resource_tags, control_ids, frameworks, "
            "location_path, location_start_line, remediation_summary, remediation_iac_patch, "
            "remediation_references, evidence, tags, scanner, scanner_version, observed_at, "
            "raw_payload, ingested_at"
        )
        placeholders = ", ".join(["?"] * 35 + ["current_timestamp"])
        statement = f"INSERT INTO raw.finding_observations ({columns}) VALUES ({placeholders})"
        connection.executemany(
            statement,
            [
                [
                    str(uuid5(NAMESPACE_URL, f"{scan.scan_id}:{finding.fingerprint}")),
                    str(scan.scan_id),
                    finding.fingerprint,
                    finding.schema_version,
                    finding.rule_id,
                    finding.title,
                    finding.description,
                    finding.severity,
                    finding.severity_rank,
                    finding.risk_score,
                    finding.risk_band,
                    finding.exposure,
                    finding.exploitability,
                    finding.finding_state,
                    finding.provider,
                    finding.resource_urn,
                    finding.resource_uid,
                    finding.resource_type,
                    finding.resource_name,
                    finding.resource_account,
                    finding.resource_region,
                    finding.resource_tags,
                    finding.control_ids,
                    finding.frameworks,
                    finding.location_path,
                    finding.location_start_line,
                    finding.remediation_summary,
                    finding.remediation_iac_patch,
                    finding.remediation_references,
                    finding.evidence,
                    finding.tags,
                    finding.scanner,
                    finding.scanner_version,
                    finding.observed_at,
                    finding.raw_payload,
                ]
                for finding in scan.findings
            ],
        )

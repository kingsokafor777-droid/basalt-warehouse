"""Typed, database-ready records derived from Basalt scanner output."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from basalt_core import Finding, ScanResult

__all__ = ["PreparedFinding", "PreparedScan", "WarehouseContractError"]


class WarehouseContractError(ValueError):
    """Raised when an input cannot satisfy the immutable warehouse contract."""


@dataclass(frozen=True)
class PreparedFinding:
    """A normalized finding observation ready for insertion into DuckDB."""

    fingerprint: str
    schema_version: str
    rule_id: str
    title: str
    description: str
    severity: str
    severity_rank: int
    risk_score: int
    risk_band: str
    exposure: str
    exploitability: str
    finding_state: str
    provider: str
    resource_urn: str
    resource_uid: str
    resource_type: str
    resource_name: str | None
    resource_account: str | None
    resource_region: str | None
    resource_tags: str
    control_ids: str
    frameworks: str
    location_path: str | None
    location_start_line: int | None
    remediation_summary: str | None
    remediation_iac_patch: str | None
    remediation_references: str
    evidence: str
    tags: str
    scanner: str
    scanner_version: str
    observed_at: datetime
    raw_payload: str

    @classmethod
    def from_finding(cls, finding: Finding) -> PreparedFinding:
        """Materialize all lossless fields and derived risk attributes from Core's model."""

        risk = finding.risk
        remediation = finding.remediation
        return cls(
            fingerprint=finding.fingerprint,
            schema_version=finding.schema_version,
            rule_id=finding.rule_id,
            title=finding.title,
            description=finding.description,
            severity=finding.severity.value,
            severity_rank=finding.severity.rank,
            risk_score=risk.value,
            risk_band=risk.band,
            exposure=finding.exposure.value,
            exploitability=finding.exploitability.value,
            finding_state=finding.state.value,
            provider=finding.resource.provider.value,
            resource_urn=finding.resource.urn,
            resource_uid=finding.resource.uid,
            resource_type=finding.resource.resource_type,
            resource_name=finding.resource.name,
            resource_account=finding.resource.account,
            resource_region=finding.resource.region,
            resource_tags=_json(finding.resource.tags),
            control_ids=_json(finding.control_ids),
            frameworks=_json(sorted({control.split(":", 1)[0] for control in finding.control_ids})),
            location_path=finding.location.path if finding.location else None,
            location_start_line=finding.location.start_line if finding.location else None,
            remediation_summary=remediation.summary if remediation else None,
            remediation_iac_patch=remediation.iac_patch if remediation else None,
            remediation_references=_json(remediation.references if remediation else []),
            evidence=_json([item.model_dump(mode="json") for item in finding.evidence]),
            tags=_json(finding.tags),
            scanner=finding.scanner,
            scanner_version=finding.scanner_version,
            observed_at=finding.observed_at,
            raw_payload=_json(finding.model_dump(mode="json")),
        )

    @classmethod
    def from_jsonl(cls, payload: dict[str, Any]) -> PreparedFinding:
        """Build a complete warehouse observation from a flattened Core JSONL record."""

        required_strings = (
            "fingerprint",
            "schema_version",
            "rule_id",
            "title",
            "description",
            "severity",
            "risk_band",
            "exposure",
            "exploitability",
            "state",
            "provider",
            "resource_urn",
            "resource_uid",
            "resource_type",
            "scanner",
            "scanner_version",
            "observed_at",
        )
        missing = [field for field in required_strings if not isinstance(payload.get(field), str)]
        if missing:
            raise WarehouseContractError(
                f"JSONL finding misses required string fields: {', '.join(missing)}"
            )
        observed_at = _parse_timestamp(str(payload["observed_at"]), "observed_at")
        return cls(
            fingerprint=str(payload["fingerprint"]),
            schema_version=str(payload["schema_version"]),
            rule_id=str(payload["rule_id"]),
            title=str(payload["title"]),
            description=str(payload["description"]),
            severity=str(payload["severity"]),
            severity_rank=_integer(payload.get("severity_rank"), "severity_rank"),
            risk_score=_integer(payload.get("risk_score"), "risk_score"),
            risk_band=str(payload["risk_band"]),
            exposure=str(payload["exposure"]),
            exploitability=str(payload["exploitability"]),
            finding_state=str(payload["state"]),
            provider=str(payload["provider"]),
            resource_urn=str(payload["resource_urn"]),
            resource_uid=str(payload["resource_uid"]),
            resource_type=str(payload["resource_type"]),
            resource_name=_optional_string(payload.get("resource_name")),
            resource_account=_optional_string(payload.get("account")),
            resource_region=_optional_string(payload.get("region")),
            resource_tags=_json(payload.get("resource_tags", {})),
            control_ids=_json(payload.get("control_ids", [])),
            frameworks=_json(payload.get("frameworks", [])),
            location_path=_optional_string(payload.get("location_path")),
            location_start_line=_optional_integer(payload.get("location_start_line")),
            remediation_summary=_optional_string(payload.get("remediation_summary")),
            remediation_iac_patch=None,
            remediation_references=_json([]),
            evidence=_json([]),
            tags=_json(payload.get("tags", [])),
            scanner=str(payload["scanner"]),
            scanner_version=str(payload["scanner_version"]),
            observed_at=observed_at,
            raw_payload=_json(payload),
        )


@dataclass(frozen=True)
class PreparedScan:
    """A scan-run envelope and its observation set, ready for one atomic ingest."""

    scan_id: UUID
    schema_version: str
    scanner: str
    scanner_version: str
    scan_provider: str
    scope_key: str
    account: str | None
    regions: str
    started_at: datetime
    completed_at: datetime
    duration_seconds: float | None
    checks_run: int
    scan_errors: str
    status: str
    source_format: str
    findings: tuple[PreparedFinding, ...]

    @classmethod
    def from_result(cls, result: ScanResult, scan_id: UUID, scope_key: str) -> PreparedScan:
        """Convert one native Basalt result into a lossless warehouse scan envelope."""

        metadata = result.metadata
        if metadata.completed_at is None:
            raise WarehouseContractError("native Basalt result must include metadata.completed_at")
        status = "completed_with_errors" if metadata.errors else "complete"
        return cls(
            scan_id=scan_id,
            schema_version=result.schema_version,
            scanner=metadata.scanner,
            scanner_version=metadata.scanner_version,
            scan_provider=metadata.provider.value,
            scope_key=scope_key,
            account=metadata.account,
            regions=_json(metadata.regions),
            started_at=metadata.started_at,
            completed_at=metadata.completed_at,
            duration_seconds=metadata.duration_seconds,
            checks_run=metadata.checks_run,
            scan_errors=_json(metadata.errors),
            status=status,
            source_format="basalt",
            findings=tuple(PreparedFinding.from_finding(finding) for finding in result.findings),
        )


def _json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True, default=str)


def _integer(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise WarehouseContractError(f"JSONL {field} must be an integer")
    return value


def _optional_integer(value: Any) -> int | None:
    if value is None:
        return None
    return _integer(value, "location_start_line")


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise WarehouseContractError("optional JSONL fields must be strings when present")
    return value


def _parse_timestamp(value: str, field: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise WarehouseContractError(f"JSONL {field} must be timezone-aware")
    return parsed

"""Deterministic Basalt Core artifacts used by warehouse integration tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from basalt_core import (
    Evidence,
    Exploitability,
    Exposure,
    Finding,
    Provider,
    ResourceRef,
    ScanMetadata,
    ScanResult,
    Severity,
    get_emitter,
)

BASE_TIME = datetime(2026, 8, 19, 12, 0, tzinfo=timezone.utc)
SCOPE_ACCOUNT = "111122223333"


def finding(rule_id: str, resource_name: str, severity: Severity = Severity.HIGH) -> Finding:
    """Create a representative normalized finding with immutable identity inputs."""

    return Finding(
        rule_id=rule_id,
        title=f"{resource_name} violates {rule_id}",
        description="Representative finding for deterministic warehouse tests.",
        severity=severity,
        exposure=Exposure.PUBLIC,
        exploitability=Exploitability.TRIVIAL,
        resource=ResourceRef(
            provider=Provider.AWS,
            resource_type="AWS::S3::Bucket",
            uid=f"arn:aws:s3:::{resource_name}",
            name=resource_name,
            account=SCOPE_ACCOUNT,
            region="us-east-1",
            tags={"environment": "test"},
        ),
        scanner="basalt-aws",
        scanner_version="0.1.0",
        control_ids=["cis-aws:storage.bucket-public-access"],
        evidence=[Evidence(description="test evidence", observed=True, expected=False)],
        tags=["aws", "storage"],
        observed_at=BASE_TIME,
    )


def scan_result(offset_hours: int, findings: list[Finding]) -> ScanResult:
    """Create one complete Basalt scan with a deterministic time boundary."""

    started_at = BASE_TIME + timedelta(hours=offset_hours)
    completed_at = started_at + timedelta(minutes=2)
    return ScanResult(
        metadata=ScanMetadata(
            scanner="basalt-aws",
            scanner_version="0.1.0",
            provider=Provider.AWS,
            account=SCOPE_ACCOUNT,
            regions=["us-east-1"],
            started_at=started_at,
            completed_at=completed_at,
            checks_run=len(findings),
        ),
        findings=findings,
    )


def write_native_result(path: Path, result: ScanResult) -> Path:
    """Write a canonical native Basalt artifact and return the path."""

    path.write_text(get_emitter("basalt").emit_json(result), encoding="utf-8")
    return path


def three_scan_history(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Produce a history: A new; A persistent plus B new; A resolved and B persistent."""

    finding_a = finding("aws.s3-bucket-public", "bucket-a", Severity.CRITICAL)
    finding_b = finding("aws.s3-bucket-encryption", "bucket-b", Severity.HIGH)
    first = write_native_result(tmp_path / "scan-01.json", scan_result(0, [finding_a]))
    second = write_native_result(tmp_path / "scan-02.json", scan_result(24, [finding_a, finding_b]))
    third = write_native_result(tmp_path / "scan-03.json", scan_result(48, [finding_b]))
    return first, second, third

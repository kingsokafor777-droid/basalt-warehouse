# Basalt Warehouse Data Contract

## Purpose

This document is the contract between Basalt scanner producers and the warehouse consumer. The contract is deliberately strict because posture drift is meaningful only when data provenance and scan boundaries are reliable.

> A finding observation is immutable evidence that a specific scanner reported a specific fingerprint at a specific completed scan boundary. It is not an updatable status row.

## Accepted artifacts

| Format | Intended use | Required metadata | Empty successful scan supported? |
|---|---|---|---|
| Native Basalt JSON | Production ingest and drift analysis | Included in `ScanResult.metadata` | Yes |
| Flattened Core JSONL | Historical backfill and interoperability | Caller must supply scope, start, and completion timestamps | No |

Native JSON round-trips through `basalt_core.ScanResult.model_validate`. JSONL is intentionally constrained because the flattened emitter represents only findings and does not contain a scan envelope. A blank JSONL stream is not evidence of an empty completed scan.

## Journal entries and lineage

The warehouse writes three immutable journal levels in one transaction.

| Journal entry | Primary key | Meaning | Key integrity rule |
|---|---|---|---|
| `raw.ingest_batches` | `batch_id` | One source byte stream submitted for ingestion. | `source_sha256` is unique; repeated bytes are idempotent. |
| `raw.scan_runs` | `scan_id` | One scanner execution envelope. | References its batch and records scope, timing, errors, and authority status. |
| `raw.finding_observations` | `observation_id` | One fingerprint observed in one scan. | Unique by `(scan_id, fingerprint)` and references its scan. |

Each ingestion batch captures the original source path, SHA-256, source format, ingest timestamp, accepted/rejected record counts, and warehouse version. Each observation retains `raw_payload` alongside typed columns, allowing a downstream consumer to reconstruct the evidence that led to a derived fact.

## Required native scan fields

The warehouse validates the Basalt Core model before any database write. The primary fields are listed below; the Core model is authoritative for complete validation.

| Area | Required warehouse-preserved fields |
|---|---|
| Scan provenance | Schema version, scanner name/version, provider, account, regions, start/completion times, checks run, and errors. |
| Stable identity | Finding fingerprint, rule ID, resource URN/UID/type, and optional source location. |
| Risk | Severity/rank, risk score/band, exposure, and exploitability. |
| Governance | Control IDs, frameworks, tags, resource tags, evidence, remediation text, remediation patch, and references. |
| Time | Finding observation time, scan start/completion times, warehouse ingest time. |

## Scope contract

Drift is partitioned by `scope_key`. If a caller does not provide one for native JSON, the warehouse creates a deterministic key from scanner, provider, account, and lexically sorted regions.

```text
scanner=basalt-aws|provider=aws|account=111122223333|regions=us-east-1
```

A scope must correspond to comparable coverage. Do not combine different accounts, regions, scanner configurations, or partial exports under one scope key. A wider or narrower scan has a different observation boundary and can create false changes.

## Runtime flow

```text
1. Read source bytes.
2. Compute SHA-256.
3. Parse and validate the full artifact in memory.
4. Build deterministic batch and scan IDs from the content hash.
5. Apply checksummed migrations, if needed.
6. Start a DuckDB transaction.
7. If SHA-256 already exists, commit no writes and return the original batch as a duplicate.
8. Insert batch, scan run(s), and observations.
9. Commit atomically.
10. Run dbt separately to derive posture and drift marts.
```

DuckDB transaction semantics ensure changes become visible at commit and can be discarded on abort.[1]

## Failure rules

| Condition | Warehouse behavior | Rationale |
|---|---|---|
| Source cannot be read | Fail before migration/ingestion transaction. | No complete input exists. |
| Native payload fails Core validation | Reject the artifact; write no batch. | Prevents malformed partial history. |
| JSONL line is invalid or missing fields | Reject the full artifact; write no batch. | A partially accepted stream corrupts the scan boundary. |
| JSONL has no explicit scope/start/completion metadata | Reject. | Flattened output omits scan lineage. |
| JSONL is empty | Reject. | It cannot express an empty completed scan. |
| Duplicate SHA-256 | Return existing batch and scan IDs without new writes. | Makes retry safe. |
| Database insert fails | Roll back the transaction. | Batch, scan, and observations must be all-or-nothing. |
| Applied migration checksum changes | Fail closed with `MigrationChecksumError`. | Historical schema changes must be append-only. |
| Scanner recorded errors | Preserve run and observations; exclude it from drift authority. | Errors are not proof of resolution. |

## Drift model rules

The dbt intermediate model filters to scan runs whose status is exactly `complete`. Within each scope it orders scan boundaries by `(completed_at, scan_id)`.

| Event | Evaluation rule |
|---|---|
| `new` | First complete-scan presence of fingerprint in a scope. |
| `persistent` | Fingerprint is present in consecutive complete scans. |
| `reopened` | Fingerprint is present after a non-consecutive prior presence. |
| `resolved` | Fingerprint was present in the immediately preceding complete scan but is absent now. |

No model mutates a raw observation into `resolved`. Resolution is a derived event at a later scan boundary. This preserves the difference between **what a scanner observed** and **what the analytics layer inferred**.

## Query result contract

| Query surface | Expected grain | Consumer use |
|---|---|---|
| `analytics.fct_current_findings` | Scope + active fingerprint | Dashboards, current exposure, RAG retrieval. |
| `analytics.fct_posture_drift_daily` | Date + scope + provider + severity + event | Executive trend, deployment/change correlation. |
| `analytics.fct_scan_health` | Scan run | Freshness, scanner reliability, confidence indicator. |
| `analytics.int_finding_drift_events` | Fingerprint + scan boundary | Detailed audit and downstream remediation workflows. |

## Validation rules

The service and dbt project validate independently.

| Layer | Validation |
|---|---|
| Python ingestion | Pydantic validation for native Basalt, JSONL field/type checks, timezone checks, completion-after-start checks, hash idempotency, foreign-key persistence, and migration checksum verification. |
| Raw data | Primary keys, scan/finding foreign keys, unique `(scan_id, fingerprint)`, score/rank check constraints, completion ordering constraint, and source-format/status constraints. |
| dbt sources/models | `not_null`, `unique`, scan-to-finding relationship, accepted drift classifications, unique current scope/fingerprint, and resolved-event prior-presence data test. |
| Integration | Three real Basalt Core scans produce `new → persistent → resolved`, current posture excludes the resolved item, and scan health marks complete runs authoritative. |

## Minimal test cases

| Scenario | Expected outcome |
|---|---|
| One native scan with one finding | One batch, one scan, one observation, `new` drift event. |
| Same source submitted twice | Second operation is a duplicate; no extra rows. |
| Complete empty native scan | One authoritative scan with zero observations; eligible to resolve prior facts. |
| Malformed artifact | Exception and zero persisted batch/scan/observation rows. |
| JSONL without metadata | Exception explaining required scope and timestamps. |
| Finding appears across adjacent scans | `new`, then `persistent`. |
| Finding disappears in next complete scan | `resolved`; it disappears from current posture. |
| Scan with errors | Visible in health; not eligible to create resolution events. |

## Non-negotiable rules

1. **Never overwrite `raw.finding_observations`.** Corrections arrive as later scans or schema migrations, never in-place edits.
2. **Never treat a failed or errored scan as clean posture.** Only complete scan boundaries participate in drift.
3. **Never infer an empty scan from empty JSONL.** Native Basalt format is mandatory for empty-scan semantics.
4. **Never reuse a scope key for incomparable coverage.** Scope continuity is a condition for drift truthfulness.
5. **Never alter an applied migration file.** Add a new ordered migration instead.
6. **Never execute remediation during ingestion or transformation.** The warehouse is evidence and analytics infrastructure only.

## References

[1]: https://duckdb.org/docs/lts/sql/statements/transactions.html "DuckDB Transaction Management"

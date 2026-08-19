# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-08-19

Initial release. A local-first, portfolio-grade DuckDB and dbt warehouse for normalized Basalt
findings, durable scan lineage, current posture, and drift over time.

### Added

- Checksummed DuckDB migrations with UTC connections, explicit transactions, append-only raw tables,
  data-quality constraints, and migration tamper detection.
- Atomic native Basalt JSON ingestion that validates the Core `ScanResult` contract before commit and
  preserves complete empty scans, scanner errors, evidence, remediation, controls, risk factors, and
  raw payloads.
- Bounded flattened JSONL backfill path with mandatory scope and scan-boundary metadata, strict record
  validation, and an explicit rejection of ambiguous empty JSONL streams.
- SHA-256 source identity and deterministic UUIDs for retry-safe batch, scan, and observation ingest.
- dbt DuckDB project with staging, complete-scan presence, finding-drift, current-posture, daily-drift,
  and scan-health models.
- Deterministic `new`, `persistent`, `reopened`, and `resolved` event logic. Only complete scans are
  authoritative for drift; errored scans remain visible in health but cannot resolve a finding.
- dbt source, relationship, model, and custom data tests plus a Python end-to-end three-scan history
  test that proves `new → persistent → resolved` behavior.
- `basalt-warehouse` CLI, local Make targets, data contract documentation, design ADR, GitHub Actions,
  and local dbt profile configuration.

### Notes

- Requires `basalt-core>=0.1.1,<1` and `duckdb>=1.1,<2`; dbt support is available through the
  `dbt-duckdb` optional dependency and included in the development extra.
- The warehouse is local-first and does not schedule scans, contact cloud APIs, transmit artifacts,
  manage identities, mutate findings, or execute remediation.
- A stable, comparable scan scope is mandatory for drift accuracy. The warehouse refuses to infer clean
  posture from scanner errors or missing JSONL scan envelopes.

[Unreleased]: https://github.com/kingsokafor777-droid/basalt-warehouse/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/kingsokafor777-droid/basalt-warehouse/releases/tag/v0.1.0

# ADR 0001: Model posture as immutable scan observations

- **Status:** Accepted
- **Date:** 2026-08-19

## Context

Basalt receives findings from independent AWS, Azure, Terraform, and Kubernetes scanners. A UI-friendly representation might store one mutable row per finding and flip its status between open and resolved. That approach loses the crucial distinction between an upstream observation, a scanner failure, and an analytics inference. It also makes historical risk calculations non-reproducible.

The warehouse must support posture change over time while preserving scanner lineage, schema evolution, retry safety, and evidence for downstream retrieval and remediation workflows.

## Decision

The warehouse stores an append-only journal with three levels: source batch, scan run, and finding observation. A native Basalt `ScanResult` is the preferred ingest boundary. Its scan metadata records whether a scan completed and whether it emitted errors.

A dbt layer derives current posture and drift events. It sequences only scan runs whose status is `complete` inside a stable scope. It derives `new`, `persistent`, `reopened`, and `resolved` events from fingerprint presence across consecutive completed scans.

## Consequences

| Benefit | Cost / constraint |
|---|---|
| Historical observations and evidence are auditable and reproducible. | Storage grows with every scan instead of retaining only current state. |
| An errored scan cannot silently resolve a finding. | Consumers must read `fct_scan_health` alongside posture marts. |
| Retry is naturally idempotent through source hashing. | A byte-level source correction becomes a new batch, not an update. |
| dbt marts can be rebuilt without recontacting scanners. | Transformation execution is a required operational step after ingestion. |
| Empty complete scans resolve findings correctly. | JSONL without a scan envelope cannot represent this condition and is restricted. |

## Alternatives considered

### Mutable current-state table

Rejected because a status update destroys observation history and cannot distinguish a true fix from a missing or errored scan.

### Resolution timestamp supplied by scanners

Rejected because scanners observe present evidence; they cannot reliably know that a finding disappeared unless they carry a complete, comparable scan boundary. Resolution is therefore a warehouse inference.

### Treat every scan, including errors, as authoritative

Rejected because a scan with error messages may have incomplete coverage. Using it as a clean boundary produces false resolutions.

### JSONL as the sole ingest format

Rejected because flattened finding records omit scan metadata and cannot represent successful scans with zero findings. Native Basalt JSON remains the drift-grade contract.

## Operational rules

Migrations are append-only and checksummed. Every ingest is transactional. Scope keys must represent comparable coverage. No code in this repository calls cloud APIs, schedules scanners, or applies remediation.

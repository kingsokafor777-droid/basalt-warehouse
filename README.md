# Basalt Warehouse

**Basalt Warehouse** is the durable analytical core of Basalt. It ingests normalized findings from every scanner into a local **DuckDB** warehouse, preserves immutable scan provenance, and uses **dbt** to materialize current posture, scan health, and drift-over-time models.

> The central design decision is simple: a finding is an **observation made by a completed scan**, not mutable ticket state. The warehouse never overwrites an observation. It derives `new`, `persistent`, `reopened`, and `resolved` events by comparing consecutive **complete** scans inside a stable scope.

DuckDB provides ACID transactions, so a source artifact is either fully committed with its batch, scan, and observations or not written at all.[1] dbt-duckdb can persist models directly to a local `.duckdb` file without a warehouse account or authentication.[2]

## Why this repository exists

The scanners answer **what is wrong now**. This repository answers the questions needed for an actual posture-management platform:

| Question | Warehouse answer |
|---|---|
| What is currently exposed? | `analytics.fct_current_findings` contains only findings from the latest **complete** scan in each scope. |
| What changed? | `analytics.fct_posture_drift_daily` groups `new`, `persistent`, `reopened`, and `resolved` events by date, scope, provider, and severity. |
| Was a scan trustworthy? | `analytics.fct_scan_health` exposes run duration, scan errors, source format, and whether a run is authoritative for drift. |
| Can the evidence be audited? | `raw.ingest_batches`, `raw.scan_runs`, and `raw.finding_observations` preserve source hashes, versioned provenance, evidence, remediation, controls, and raw payloads. |
| Can data be reprocessed safely? | Source SHA-256 makes repeated ingestion idempotent; checksummed migrations fail closed if applied SQL is changed in place. |

## Architecture

```mermaid
flowchart LR
    A[Basalt AWS / Azure / IaC / K8s] -->|native Basalt JSON| B[Atomic ingestion service]
    A -->|bounded JSONL| B
    B --> C[(DuckDB raw schema)]
    C --> D[dbt staging models]
    D --> E[Scan presence spine]
    E --> F[Drift event model]
    F --> G[Current posture mart]
    F --> H[Daily drift mart]
    C --> I[Scan health mart]
    G --> J[Dashboard / RAG / Agent]
    H --> J
    I --> J
```

The warehouse separates responsibilities deliberately:

| Layer | Responsibility | Mutation policy |
|---|---|---|
| `raw.ingest_batches` | File hash, source path, accepted count, warehouse version, and ingest status. | Append-only; duplicate SHA-256 is a no-op. |
| `raw.scan_runs` | Scanner identity/version, scope, scan times, errors, and completion status. | Append-only. |
| `raw.finding_observations` | Full normalized finding facts, risk factors, controls, evidence, remediation, and raw payload. | Append-only; unique by `(scan_id, fingerprint)`. |
| dbt staging | Canonical typed columns over raw facts. | Views. |
| dbt intermediate | Complete-scan sequence and finding-presence spine. | Views. |
| dbt marts | Current posture, drift aggregate, and scan-health facts. | Rebuildable derived tables. |

## Quick start

```bash
# Install the warehouse and transformation tooling.
make install

# Create or migrate a local DuckDB warehouse.
basalt-warehouse --database .basalt/basalt.duckdb init

# Produce native lossless scanner artifacts. Repeat for every provider.
basalt-aws scan --format basalt --output artifacts/aws.json
basalt-azure scan --format basalt --output artifacts/azure.json
basalt-iac scan infrastructure/ --format basalt --output artifacts/iac.json
basalt-k8s scan manifests/ --format basalt --output artifacts/k8s.json

# Ingest each artifact transactionally.
basalt-warehouse --database .basalt/basalt.duckdb ingest artifacts/aws.json
basalt-warehouse --database .basalt/basalt.duckdb ingest artifacts/azure.json
basalt-warehouse --database .basalt/basalt.duckdb ingest artifacts/iac.json
basalt-warehouse --database .basalt/basalt.duckdb ingest artifacts/k8s.json

# Materialize and test the analytical layer.
make dbt-build DB=.basalt/basalt.duckdb

# Inspect warehouse lineage and the latest scan watermark.
basalt-warehouse --database .basalt/basalt.duckdb status
```

### Native Basalt JSON is the drift-grade contract

Use the scanners' lossless `--format basalt` output for production ingestion. It includes scan metadata, including empty completed scans and scan errors. An empty complete scan is essential evidence: it can resolve a previously observed finding.

Flattened Core JSONL is accepted for historical backfill only when the caller supplies the metadata JSONL omits:

```bash
basalt-warehouse --database .basalt/basalt.duckdb ingest historical.jsonl \
  --format jsonl \
  --scope 'scanner=basalt-aws|provider=aws|account=111122223333|regions=us-east-1' \
  --started-at 2026-08-19T00:00:00Z \
  --completed-at 2026-08-19T00:02:00Z
```

JSONL ingestion rejects blank artifacts because a blank flattened file cannot distinguish **an empty successful scan** from a missing or failed export. Native Basalt documents do not have this ambiguity.

## Ingestion guarantees

| Guarantee | Implementation |
|---|---|
| **Atomicity** | Schema migration and each source ingest run inside explicit DuckDB transactions. A validation or insert error rolls the transaction back. |
| **Idempotency** | Every source is SHA-256 hashed. Re-ingesting identical bytes returns the original batch and creates no duplicate scans or findings. |
| **Losslessness** | Native findings retain their normalized fields plus JSON evidence, remediation, controls, tags, resource metadata, and the original raw payload. |
| **Lineage** | Every observation points to one scan, every scan to one source batch, and every source batch records the warehouse version. |
| **Schema safety** | Ordered SQL migrations are content-hashed. Modifying SQL after it has been applied raises a `MigrationChecksumError`. |
| **Scope safety** | Drift is partitioned by a stable scope key derived from scanner, provider, account, and sorted regions unless explicitly overridden. |
| **Partial-scan safety** | dbt considers only `complete` scan runs authoritative for drift. Runs containing scanner errors remain visible in scan health but cannot silently resolve findings. |

### Data grain

| Table / model | Grain |
|---|---|
| `raw.ingest_batches` | One immutable source byte stream. |
| `raw.scan_runs` | One scanner execution represented by an ingested artifact. |
| `raw.finding_observations` | One finding fingerprint observed in one scan. |
| `analytics.int_scan_finding_presence` | One finding fingerprint present in one complete scan scope sequence. |
| `analytics.int_finding_drift_events` | One finding state transition evaluated at one complete scan boundary. |
| `analytics.fct_current_findings` | One currently present finding fingerprint in a scope. |
| `analytics.fct_posture_drift_daily` | One date × scope × provider × severity × event classification aggregate. |

## Drift semantics

A scan is eligible only when `raw.scan_runs.status = 'complete'`. For a given `scope_key`, the complete runs are ordered by `(completed_at, scan_id)`. The warehouse then applies the following deterministic rules:

| Event | Definition |
|---|---|
| `new` | The finding fingerprint appears for the first time in the scope. |
| `persistent` | The fingerprint appears in consecutive complete scans. |
| `reopened` | The fingerprint appears after one or more complete scans in which it was absent. |
| `resolved` | The fingerprint was present in the immediately prior complete scan but is absent in the current complete scan. |

This approach intentionally does **not** infer resolution from a scan that records errors. A scanner failure is an observability problem, not proof that infrastructure was fixed.

## dbt project

The bundled dbt project uses a local DuckDB profile pointing at `BASALT_WAREHOUSE_DB`, defaulting to `../.basalt/basalt.duckdb`. A local file path is the documented dbt-duckdb persistence pattern.[2]

```bash
# Build all models and run model/source/data tests.
BASALT_WAREHOUSE_DB=.basalt/basalt.duckdb \
  dbt build --project-dir dbt --profiles-dir dbt

# Execute freshness separately; dbt documents that `dbt build` does not include it.
BASALT_WAREHOUSE_DB=.basalt/basalt.duckdb \
  dbt source freshness --project-dir dbt --profiles-dir dbt
```

Source freshness is intentionally a separate command because dbt does not run freshness checks as part of `dbt build`.[3]

### Primary models

| Model | Purpose |
|---|---|
| `stg_scan_runs` | Canonical scan provenance and authority status. |
| `stg_finding_observations` | Canonical immutable finding facts. |
| `int_scan_finding_presence` | Complete-scan sequence and per-fingerprint presence spine. |
| `int_finding_drift_events` | Event-level `new`, `persistent`, `reopened`, and `resolved` logic. |
| `fct_current_findings` | Latest complete posture per scope. |
| `fct_posture_drift_daily` | Daily posture-change aggregate. |
| `fct_scan_health` | Operational scan health and authoritative-state eligibility. |

## Operational interface

```text
basalt-warehouse [--database PATH] init
basalt-warehouse [--database PATH] ingest SOURCE [--format auto|basalt|jsonl]
basalt-warehouse [--database PATH] status
```

| Command | Behavior |
|---|---|
| `init` | Applies missing checksummed migrations and returns their versions as JSON. |
| `ingest` | Validates an artifact before commit, ingests atomically, and returns batch/scan IDs, format, source hash, and observation count. |
| `status` | Returns migration, batch, scan, observation, and latest completed-scan inventory. |
| `make dbt-build` | Builds all dbt models and runs source/model/data tests. |
| `make dbt-freshness` | Runs source freshness independently, suitable for an explicit data-latency SLO. |

## Quality and test strategy

```bash
make format     # Ruff safe fixes and formatting
make check      # Ruff, strict mypy, pytest, coverage, local dbt integration
make build      # source distribution and wheel
```

The test suite creates real normalized Basalt artifacts through `basalt-core`, ingests them into temporary DuckDB files, and builds dbt locally. It verifies migrations, checksum tamper detection, native lossless ingestion, empty-scan retention, SHA-idempotency, bounded JSONL, CLI behavior, current posture, and a three-scan `new → persistent → resolved` history.

## Scope and non-goals

This is intentionally a **local-first analytical warehouse**, not a hosted multi-tenant control plane. It does not schedule scanners, call cloud APIs, transmit artifacts, mutate source findings, manage identities, or perform remediation. DuckDB is embedded and local; operational teams that need remote execution or orchestration should invoke this package from their controlled CI or workflow environment.

The initial drift algorithm expects a stable scope and comparable scan coverage. It cannot prove a finding is resolved when an upstream scanner omits a rule, scans a different account, or reports errors; those conditions are visible in lineage and scan health rather than hidden as false resolution.

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [docs/data_contract.md](docs/data_contract.md), and [docs/adr/0001-immutable-observations.md](docs/adr/0001-immutable-observations.md) for implementation details.

## References

[1]: https://duckdb.org/docs/lts/sql/statements/transactions.html "DuckDB Transaction Management"
[2]: https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup "dbt DuckDB setup"
[3]: https://docs.getdbt.com/docs/deploy/source-freshness "dbt Source Freshness"

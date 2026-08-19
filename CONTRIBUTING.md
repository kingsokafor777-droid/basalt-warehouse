# Contributing

## Setup

```bash
git clone https://github.com/kingsokafor777-droid/basalt-warehouse
cd basalt-warehouse
make install
make check
```

`make check` runs Ruff, mypy in strict mode, Python tests with branch coverage gated at 85%, and the
local dbt DuckDB integration test. Tests must be local and deterministic: do not call cloud APIs,
connect to remote databases, schedule jobs, or require credentials.

## Repository boundaries

| Component | Owns | Must not own |
|---|---|---|
| `database.py` | DuckDB connection configuration and checksummed migrations. | Ingestion parsing or analytics logic. |
| `contracts.py` | Conversion from Basalt Core models to typed database records. | SQL writes or drift inference. |
| `ingestion.py` | Source hashing, artifact validation, transaction boundaries, and raw inserts. | Data mutation after commit or dbt transformations. |
| `dbt/models/staging` | Direct canonical projections of raw facts. | Inference of status or mutation of evidence. |
| `dbt/models/intermediate` | Complete-scan sequencing and event logic. | Dashboard-specific aggregates. |
| `dbt/models/marts` | Consumer-facing current posture, drift, and health facts. | Scanner execution or raw writes. |

## Adding a migration

1. Add a new ordered file under `src/basalt_warehouse/migrations/`, such as `002_add_source_id.sql`.
2. Never alter an applied migration. The warehouse stores its SHA-256 and fails closed on a mismatch.
3. Write forward-only SQL that supports a clean database and an upgraded database.
4. Add constraints where a data invariant belongs in the raw layer.
5. Add a migration test, update the data contract, and record user-visible changes in `CHANGELOG.md`.

## Evolving the ingestion contract

1. Prefer the native Basalt `ScanResult` model. It is the only accepted path for empty-scan semantics.
2. Preserve an original field in `raw_payload` even when it has a promoted typed column.
3. Treat a payload error as a whole-artifact failure. Do not accept valid records from an invalid batch.
4. Keep source SHA-based idempotency intact. Retrying identical bytes must create no extra fact rows.
5. Define whether a new field changes scan comparability or drift scope before adding it.
6. Add native, JSONL, duplicate, invalid-artifact, and empty-scan test coverage where relevant.

## Adding a dbt model

1. Declare the source/grain in the model header or schema YAML before writing SQL.
2. Build from `ref()` or `source()`; never hard-code the physical database file or schema path.
3. Keep raw facts immutable. Derive current posture and resolution from complete-scan boundaries.
4. Add `not_null`, `unique`, relationship, accepted-values, or a custom data test for every new critical
   analytical invariant.
5. Extend the three-scan integration fixture if the model changes drift semantics.
6. Run `make dbt-build DB=/tmp/basalt.duckdb` against a real ingested test database.

## Non-negotiable engineering rules

- **Append-only raw facts.** Never update or delete raw scans or observations to change posture history.
- **No false resolutions.** A scan with errors is operational evidence, not an authoritative clean state.
- **Comparable scope only.** Do not combine different scanner coverage under one scope key.
- **Native JSON for empty scans.** A blank JSONL stream cannot prove no findings were observed.
- **No hidden I/O.** The library does not invoke scanners, run dbt, call APIs, upload artifacts, or execute
  remediation. Those actions belong to an explicit user or CI workflow.
- **No destructive migrations.** Preserve historical interpretability and provide a forward migration.
- **Schema and model metadata are public contracts.** Changes affect downstream dashboards, RAG citations,
  agents, and long-term finding history.

## Commits

Use Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`). Update the `[Unreleased]` section
of `CHANGELOG.md` for every user-visible change.

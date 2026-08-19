# Design References

| Topic | Source | Decision supported |
|---|---|---|
| Transactional writes | [DuckDB Transaction Management](https://duckdb.org/docs/lts/sql/statements/transactions.html) | Ingestion and migration execution use explicit transactions, committing only complete batch/scan/observation writes. |
| Local persisted dbt target | [dbt DuckDB setup](https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup) | The dbt profile points at the same persisted local `.duckdb` file as ingestion and exposes its path through `BASALT_WAREHOUSE_DB`. |
| dbt source freshness | [dbt Source Freshness](https://docs.getdbt.com/docs/deploy/source-freshness) | Freshness is an explicit operational command because `dbt build` does not run freshness checks. |
| Core scanner artifact | [Basalt Core native emitter](https://github.com/kingsokafor777-droid/basalt-core/blob/main/src/basalt_core/emitters/native.py) | Native Basalt JSON is the lossless drift-grade ingestion format; flattened JSONL is deliberately bounded. |

These sources support implementation mechanics. The warehouse’s scan-authority, scope, and drift semantics are Basalt product decisions recorded in [ADR 0001](adr/0001-immutable-observations.md).

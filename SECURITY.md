# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes |

## Reporting a vulnerability

Report privately through [GitHub private vulnerability reporting](https://github.com/kingsokafor777-droid/basalt-warehouse/security/advisories/new), not a public issue. Include the affected version, minimal reproduction steps, security impact, whether production artifacts are involved, and any proposed mitigation. Expect acknowledgement within 72 hours and an initial assessment within seven days.

## Local-first, non-mutating data infrastructure

`basalt-warehouse` reads local scanner artifacts and writes only to the explicitly selected DuckDB file. It does not invoke scanners, call cloud APIs, upload artifacts, start a background service, read credentials, or execute remediation. The bundled dbt project transforms only the configured local DuckDB file.

The package must not gain hidden network I/O, subprocess execution, artifact upload, scheduled execution, dynamic code evaluation, or source-remediation behavior without a documented threat model and security review.

## Warehouse and artifact sensitivity

The warehouse can contain a consolidated map of exploitable conditions across all cloud accounts, source paths, infrastructure resources, controls, evidence, remediation guidance, and observed timestamps. Treat the database and input artifacts as **sensitive security telemetry**.

- Do not commit `.duckdb` files, native Basalt JSON, JSONL exports, dbt target artifacts, or query results to public repositories.
- Keep warehouse files in encrypted storage where organizational policy requires it.
- Restrict CI artifacts and logs. Command output intentionally includes batch, scan, and source identifiers.
- Review output before attaching it to public tickets, pull requests, demos, or presentations.
- Use synthetic facts only in repository fixtures. Never place account secrets, credentials, customer identifiers, access tokens, or production evidence in test data.
- Treat a DuckDB file as a durable data asset: copying it copies raw evidence and historical posture state.

## Input and parser handling

Scanner output is untrusted input. Native artifacts are validated through the versioned Basalt Core Pydantic model. JSONL is parsed line by line and rejected as a whole on malformed data, missing fields, invalid timestamps, or missing scan-boundary metadata.

The warehouse does not partially accept an invalid source. It computes a SHA-256 before write and records the source identity only in a transaction that also records every associated scan and observation. Migration SQL is versioned and checksummed; changing applied SQL fails closed.

## Dependency handling

DuckDB, dbt-duckdb, and Basalt Core are third-party dependencies. Report upstream dependency vulnerabilities to their maintainers and open a private advisory here if the interaction creates a Basalt Warehouse-specific impact. Do not install DuckDB extensions or add external database attachments by default; those expand the attack surface beyond the local-first contract.

## Out of scope

- Correctness of a scanner's underlying finding. Scanner rule behavior belongs to the producer repository.
- Compliance mapping authority. Basalt Core catalogues are non-authoritative seed subsets until benchmark revisions are pinned.
- A false positive or false negative in a derived drift event caused by incomparable scanner coverage. This is a data-contract issue; report it with a minimal scan-history reproduction.
- Hosted deployment, multi-user authorization, remote orchestration, key management, cloud account access, and remediation execution.

"""DuckDB connection and schema-migration infrastructure for Basalt Warehouse."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import duckdb

__all__ = [
    "MigrationChecksumError",
    "MigrationError",
    "Warehouse",
    "WarehouseError",
]


class WarehouseError(RuntimeError):
    """Base error raised for warehouse infrastructure failures."""


class MigrationError(WarehouseError):
    """Raised when a schema migration cannot be applied safely."""


class MigrationChecksumError(MigrationError):
    """Raised when an already-applied migration was modified in place."""


@dataclass(frozen=True)
class _Migration:
    version: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


class Warehouse:
    """A local DuckDB warehouse with transactionally applied schema migrations."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    @contextmanager
    def connect(self, *, read_only: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
        """Yield a UTC-configured DuckDB connection and close it deterministically."""

        if not read_only and str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = duckdb.connect(str(self.path), read_only=read_only)
        try:
            connection.execute("SET TimeZone = 'UTC'")
            yield connection
        finally:
            connection.close()

    def migrate(self) -> list[str]:
        """Apply missing ordered migrations or fail if applied SQL was changed in place."""

        applied: list[str] = []
        with self.connect() as connection:
            connection.execute("BEGIN TRANSACTION")
            try:
                self._bootstrap_migration_table(connection)
                existing_rows = connection.execute(
                    "SELECT version, checksum FROM raw.schema_migrations"
                ).fetchall()
                existing = {str(version): str(checksum) for version, checksum in existing_rows}
                for migration in self._migrations():
                    previous_checksum = existing.get(migration.version)
                    if previous_checksum and previous_checksum != migration.checksum:
                        raise MigrationChecksumError(
                            f"migration {migration.version} checksum changed after application"
                        )
                    if previous_checksum:
                        continue
                    connection.execute(migration.sql)
                    connection.execute(
                        "INSERT INTO raw.schema_migrations (version, checksum) VALUES (?, ?)",
                        [migration.version, migration.checksum],
                    )
                    applied.append(migration.version)
                connection.execute("COMMIT")
            except Exception as exc:
                connection.execute("ROLLBACK")
                if isinstance(exc, MigrationError):
                    raise
                raise MigrationError(f"could not migrate {self.path}: {exc}") from exc
        return applied

    @staticmethod
    def _bootstrap_migration_table(connection: duckdb.DuckDBPyConnection) -> None:
        connection.execute("CREATE SCHEMA IF NOT EXISTS raw")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS raw.schema_migrations (
                version VARCHAR PRIMARY KEY,
                checksum VARCHAR NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT current_timestamp
            )
            """
        )

    @staticmethod
    def _migrations() -> tuple[_Migration, ...]:
        directory = files("basalt_warehouse.migrations")
        migrations = tuple(
            _Migration(version=item.name.removesuffix(".sql"), sql=item.read_text(encoding="utf-8"))
            for item in sorted(directory.iterdir(), key=lambda candidate: candidate.name)
            if item.name.endswith(".sql")
        )
        if not migrations:
            raise MigrationError("no migrations found in basalt_warehouse.migrations")
        return migrations

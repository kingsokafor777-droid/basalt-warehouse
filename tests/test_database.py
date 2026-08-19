"""Tests for DuckDB schema migration safety."""

from __future__ import annotations

from pathlib import Path

import pytest

from basalt_warehouse.database import MigrationChecksumError, Warehouse


def test_migrate_is_ordered_and_idempotent(tmp_path: Path) -> None:
    warehouse = Warehouse(tmp_path / "warehouse.duckdb")

    assert warehouse.migrate() == ["001_initial"]
    assert warehouse.migrate() == []
    with warehouse.connect(read_only=True) as connection:
        assert connection.execute("SELECT version FROM raw.schema_migrations").fetchall() == [
            ("001_initial",)
        ]


def test_migrate_rejects_modified_applied_checksum(tmp_path: Path) -> None:
    warehouse = Warehouse(tmp_path / "warehouse.duckdb")
    warehouse.migrate()
    with warehouse.connect() as connection:
        connection.execute(
            "UPDATE raw.schema_migrations SET checksum = 'tampered' WHERE version = '001_initial'"
        )

    with pytest.raises(MigrationChecksumError, match="checksum changed"):
        warehouse.migrate()

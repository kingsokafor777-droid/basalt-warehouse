"""Integration test for the dbt DuckDB posture-drift transformation project."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from basalt_warehouse import Warehouse, WarehouseIngestor
from basalt_warehouse import __version__ as warehouse_version

from .helpers import three_scan_history

PROJECT_ROOT = Path(__file__).parent.parent
DBT_DIRECTORY = PROJECT_ROOT / "dbt"


@pytest.mark.integration
def test_dbt_build_models_current_posture_and_drift(tmp_path: Path) -> None:
    database_path = tmp_path / "warehouse.duckdb"
    warehouse = Warehouse(database_path)
    ingestor = WarehouseIngestor(warehouse, warehouse_version)
    for artifact in three_scan_history(tmp_path):
        ingestor.ingest_file(artifact)

    environment = os.environ | {"BASALT_WAREHOUSE_DB": str(database_path)}
    completed = subprocess.run(
        ["dbt", "build", "--project-dir", str(DBT_DIRECTORY), "--profiles-dir", str(DBT_DIRECTORY)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )

    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
    with warehouse.connect(read_only=True) as connection:
        current = connection.execute(
            "SELECT rule_id FROM analytics.fct_current_findings ORDER BY rule_id"
        ).fetchall()
        events = connection.execute(
            """
            SELECT drift_event, count(*)
            FROM analytics.int_finding_drift_events
            GROUP BY 1
            ORDER BY 1
            """
        ).fetchall()
        health = connection.execute(
            "SELECT count(*) FROM analytics.fct_scan_health WHERE is_authoritative_for_drift"
        ).fetchone()

    assert current == [("aws.s3-bucket-encryption",)]
    assert events == [("new", 2), ("persistent", 2), ("resolved", 1)]
    assert health == (3,)

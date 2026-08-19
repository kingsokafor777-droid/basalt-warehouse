"""Basalt Warehouse: durable DuckDB ingestion and dbt posture-drift modeling."""

from .database import MigrationChecksumError, MigrationError, Warehouse, WarehouseError
from .ingestion import IngestionError, IngestReport, WarehouseIngestor

__version__ = "0.1.0"

__all__ = [
    "IngestReport",
    "IngestionError",
    "MigrationChecksumError",
    "MigrationError",
    "Warehouse",
    "WarehouseError",
    "WarehouseIngestor",
    "__version__",
]

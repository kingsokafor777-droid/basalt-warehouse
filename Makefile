.DEFAULT_GOAL := help
PY := python
DB ?= .basalt/basalt.duckdb
DBT := dbt --project-dir dbt --profiles-dir dbt

.PHONY: help install lint format typecheck test cov check init ingest dbt-build dbt-test dbt-freshness build clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS=":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Editable install with dbt and development dependencies
	$(PY) -m pip install -e ".[dev]"

lint: ## Ruff lint and format check
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format: ## Apply Ruff autofixes and formatting
	$(PY) -m ruff check --fix .
	$(PY) -m ruff format .

typecheck: ## Mypy in strict mode
	$(PY) -m mypy

test: ## Run Python unit and local dbt integration tests
	$(PY) -m pytest

cov: ## Run tests with branch-aware coverage
	$(PY) -m pytest --cov --cov-report=term-missing

check: lint typecheck cov ## Everything CI runs

init: ## Apply checksummed DuckDB migrations (DB=path)
	basalt-warehouse --database $(DB) init

ingest: ## Ingest a native Basalt artifact (SOURCE=path DB=path)
	@test -n "$(SOURCE)" || (echo "SOURCE=path is required" && exit 2)
	basalt-warehouse --database $(DB) ingest $(SOURCE)

dbt-build: ## Build and test dbt models (DB=path)
	BASALT_WAREHOUSE_DB=$(DB) $(DBT) build

dbt-test: ## Run dbt source and model tests (DB=path)
	BASALT_WAREHOUSE_DB=$(DB) $(DBT) test

dbt-freshness: ## Check raw scan freshness separately (DB=path)
	BASALT_WAREHOUSE_DB=$(DB) $(DBT) source freshness

build: ## Build the sdist and wheel
	$(PY) -m build

clean: ## Remove build, dbt, local warehouse, and cache artifacts
	rm -rf build dist *.egg-info src/*.egg-info .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage coverage.xml dbt/target dbt/dbt_packages .basalt
	find . -type d -name __pycache__ -prune -exec rm -rf {} +

from importlib import import_module

import pytest


@pytest.mark.parametrize(
    "package", ["tooldock", "mcp", "openpyxl", "duckdb", "pdfplumber", "fastapi", "pydantic", "sqlite3"]
)
def test_runtime_available(package):
    import_module(package)
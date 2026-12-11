"""Shared fixtures.

The whole SQL layer runs against a 14-line fixture, so the suite needs no
download, no network and about a second. The fixture contains every edge case
the real data has: an exact duplicate line, a line that appears in both workbook
sheets, a cancellation invoice, a negative quantity that is not a cancellation,
a zero-price line, a guest checkout and a postage line.

If the real dataset has been staged (make data), tests/test_contract.py also
checks the documented facts about it; otherwise those tests skip.
"""

from __future__ import annotations

import duckdb
import pytest

from src.build import build, lines_source
from src.config import FIXTURE_CSV, STAGED_PARQUET


@pytest.fixture(scope="session")
def tables_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("tables")


@pytest.fixture(scope="session")
def con(tables_dir) -> duckdb.DuckDBPyConnection:
    connection = build(
        lines=lines_source(csv_path=FIXTURE_CSV),
        tables_dir=tables_dir,
        con=duckdb.connect(":memory:"),
    )
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def real_data_available() -> bool:
    return STAGED_PARQUET.exists()

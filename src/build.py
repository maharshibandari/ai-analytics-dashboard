"""Run the SQL layer and export every metric table to reports/tables/*.csv.

Run:  python -m src.build

The SQL files are executed in filename order. Two tokens are substituted so the
same SQL runs against the committed test fixture and the real 1.1 M-row dataset:

    {{LINES}}        relation holding the staged lines
    {{TABLES_DIR}}   directory the exports are written to
"""

from __future__ import annotations

import sys
import time

import duckdb

from src.config import DB_PATH, LINE_COLUMNS, SQL_DIR, STAGED_PARQUET, TABLES_DIR

SQL_FILES = ("00_stage.sql", "10_star.sql", "20_metrics.sql", "30_export.sql")


def lines_source(parquet_path=STAGED_PARQUET, csv_path=None) -> str:
    """SQL snippet for the staged-line relation.

    Parquet for the real run, CSV for the fixture. Types are declared explicitly
    either way so the staging SQL never has to guess.
    """
    if csv_path is not None:
        cols = ", ".join(f"'{k}': '{v}'" for k, v in LINE_COLUMNS.items())
        return (
            f"read_csv('{csv_path.as_posix()}', header=true, columns={{{cols}}}, "
            "timestampformat='%Y-%m-%d %H:%M:%S')"
        )
    return f"read_parquet('{parquet_path.as_posix()}')"


def connect(db_path=DB_PATH) -> duckdb.DuckDBPyConnection:
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path))


def render(sql_file: str, lines: str, tables_dir=TABLES_DIR) -> str:
    sql = (SQL_DIR / sql_file).read_text()
    return sql.replace("{{LINES}}", lines).replace("{{TABLES_DIR}}", tables_dir.as_posix())


def run(con: duckdb.DuckDBPyConnection, sql_file: str, lines: str, tables_dir=TABLES_DIR) -> None:
    started = time.perf_counter()
    con.execute(render(sql_file, lines, tables_dir))
    print(f"[build] {sql_file} ({time.perf_counter() - started:.1f}s)")


def build(lines: str | None = None, tables_dir=TABLES_DIR, con=None) -> duckdb.DuckDBPyConnection:
    tables_dir.mkdir(parents=True, exist_ok=True)
    con = con or connect()
    lines = lines or lines_source()
    for sql_file in SQL_FILES:
        run(con, sql_file, lines, tables_dir)
    return con


def main() -> None:
    if not STAGED_PARQUET.exists():
        sys.exit("[build] data/staged/retail_lines.parquet is missing. Run: make data")
    con = build()
    kpis = con.execute("SELECT * FROM m_kpi_overview").fetchdf().iloc[0]
    print("\n[build] headline numbers")
    for key, value in kpis.items():
        print(f"[build]   {key:<32} {value}")
    con.close()


if __name__ == "__main__":
    main()

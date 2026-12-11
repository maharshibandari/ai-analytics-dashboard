"""Paths and shared constants for the pipeline."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
STAGED_DIR = DATA_DIR / "staged"
DB_PATH = DATA_DIR / "analytics.duckdb"
STAGED_PARQUET = STAGED_DIR / "retail_lines.parquet"
MANIFEST = STAGED_DIR / "manifest.json"

SQL_DIR = ROOT / "sql"
TABLES_DIR = ROOT / "reports" / "tables"
FIGURES_DIR = ROOT / "reports" / "figures"
REPORTS_DIR = ROOT / "reports"
FIXTURE_CSV = ROOT / "tests" / "fixtures" / "sample_retail.csv"

# UCI Machine Learning Repository, dataset 502, "Online Retail II" (CC BY 4.0).
DATASET_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
DATASET_ZIP = RAW_DIR / "online_retail_ii.zip"
DATASET_XLSX = RAW_DIR / "online_retail_II.xlsx"
SHEETS = ("Year 2009-2010", "Year 2010-2011")

# Column contract every layer depends on. The staging SQL and the test fixture
# both assume exactly these names and types.
LINE_COLUMNS = {
    "source_sheet": "VARCHAR",
    "invoice_no": "VARCHAR",
    "stock_code": "VARCHAR",
    "description": "VARCHAR",
    "quantity": "BIGINT",
    "invoice_ts": "TIMESTAMP",
    "price": "DOUBLE",
    "customer_id": "BIGINT",
    "country": "VARCHAR",
}

# Last complete day of data. Everything after this is a partial month and is
# flagged rather than dropped, so the charts cannot quietly compare a 9-day
# December against a 31-day November.
DATA_END = "2011-12-09"

CURRENCY = "GBP"

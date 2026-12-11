"""Download the UCI Online Retail II workbook and stage it as one typed table.

Run:  python -m src.load
Output: data/staged/retail_lines.parquet  (+ manifest.json with row counts)

Nothing downstream reads the xlsx again: every SQL file works off the parquet,
so the expensive Excel parse happens once.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile

import duckdb

from src.config import (
    DATASET_URL,
    DATASET_XLSX,
    DATASET_ZIP,
    MANIFEST,
    RAW_DIR,
    SHEETS,
    STAGED_DIR,
    STAGED_PARQUET,
)


def download() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if DATASET_XLSX.exists():
        print(f"[load] workbook already present: {DATASET_XLSX}")
        return
    print(f"[load] downloading {DATASET_URL}")
    with urllib.request.urlopen(DATASET_URL, timeout=180) as response:
        DATASET_ZIP.write_bytes(response.read())
    with zipfile.ZipFile(DATASET_ZIP) as archive:
        archive.extractall(RAW_DIR)
    if not DATASET_XLSX.exists():
        # The archive names the workbook online_retail_II.xlsx; find it either way.
        candidates = list(RAW_DIR.glob("*.xlsx"))
        if not candidates:
            raise FileNotFoundError("no .xlsx inside the downloaded archive")
        shutil.copy(candidates[0], DATASET_XLSX)
    print(f"[load] workbook ready: {DATASET_XLSX} ({DATASET_XLSX.stat().st_size/1e6:.1f} MB)")


def stage() -> dict:
    """Read both sheets with everything as text, then cast explicitly.

    The workbook is not cleanly typed: the Invoice column mixes integers
    (536365) with cancellation markers (C536379), so a typed read fails on the
    first cancellation. Reading as text and casting in SQL is the only read that
    works on the whole file, and it makes every cast visible in one place.
    """
    STAGED_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    try:
        con.execute("INSTALL excel; LOAD excel;")
    except Exception as exc:  # pragma: no cover - extension needs network once
        print(f"[load] could not load the duckdb excel extension: {exc}", file=sys.stderr)
        print("[load] retry with network access, or convert the workbook to CSV first.", file=sys.stderr)
        raise

    selects = []
    for sheet in SHEETS:
        selects.append(
            f"""
            SELECT
                '{sheet}' AS source_sheet,
                "Invoice" AS invoice_no,
                "StockCode" AS stock_code,
                "Description" AS description,
                TRY_CAST("Quantity" AS BIGINT) AS quantity,
                -- Excel stores the timestamp as a serial day number when read as
                -- text: 40513.351388 = 2010-12-01 08:26. Convert via the Excel epoch.
                TIMESTAMP '1899-12-30 00:00:00'
                    + INTERVAL (round(TRY_CAST("InvoiceDate" AS DOUBLE) * 86400)) SECOND AS invoice_ts,
                TRY_CAST("Price" AS DOUBLE) AS price,
                TRY_CAST("Customer ID" AS BIGINT) AS customer_id,
                "Country" AS country
            FROM read_xlsx('{DATASET_XLSX.as_posix()}', sheet='{sheet}', all_varchar=true)
            """
        )
    union = "\nUNION ALL\n".join(selects)

    con.execute(
        f"COPY ({union}) TO '{STAGED_PARQUET.as_posix()}' (FORMAT parquet, COMPRESSION zstd)"
    )

    rows = con.execute(
        f"SELECT source_sheet, count(*) AS n, min(invoice_ts) AS first_ts, max(invoice_ts) AS last_ts "
        f"FROM read_parquet('{STAGED_PARQUET.as_posix()}') GROUP BY 1 ORDER BY 1"
    ).fetchall()
    total = sum(r[1] for r in rows)
    manifest = {
        "source_url": DATASET_URL,
        "source_licence": "CC BY 4.0 (UCI Machine Learning Repository)",
        "workbook_sha256": hashlib.sha256(DATASET_XLSX.read_bytes()).hexdigest(),
        "staged_rows": total,
        "sheets": [
            {"sheet": r[0], "rows": r[1], "first_timestamp": str(r[2]), "last_timestamp": str(r[3])}
            for r in rows
        ],
        "columns": {
            "source_sheet": "VARCHAR",
            "invoice_no": "VARCHAR",
            "stock_code": "VARCHAR",
            "description": "VARCHAR",
            "quantity": "BIGINT",
            "invoice_ts": "TIMESTAMP",
            "price": "DOUBLE",
            "customer_id": "BIGINT",
            "country": "VARCHAR",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"[load] staged {total:,} rows -> {STAGED_PARQUET}")
    for sheet in manifest["sheets"]:
        print(f"[load]   {sheet['sheet']}: {sheet['rows']:,} rows "
              f"({sheet['first_timestamp']} .. {sheet['last_timestamp']})")
    return manifest


def main() -> None:
    download()
    stage()


if __name__ == "__main__":
    main()

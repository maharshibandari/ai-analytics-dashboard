"""Assertions about the real dataset, when it has been staged.

These are the checks that would catch a changed or corrupted download: the row
counts, the duplicated nine-day overlap and the date range are all properties of
this specific release of the workbook.
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def real(real_data_available):
    if not real_data_available:
        pytest.skip("run `make data` to stage the full dataset")
    import duckdb

    from src.build import build, lines_source

    return build(lines=lines_source(), con=duckdb.connect(":memory:"))


def test_delivered_row_count(real):
    assert real.execute("SELECT count(*) FROM stage_raw").fetchone()[0] == 1_067_371


def test_both_sheets_are_present(real):
    rows = dict(real.execute("SELECT source_sheet, count(*) FROM stage_raw GROUP BY 1").fetchall())
    assert rows == {"Year 2009-2010": 525_461, "Year 2010-2011": 541_910}


def test_the_nine_day_overlap_is_22523_lines(real):
    removed = real.execute("SELECT n_removed FROM stage_dedup_log WHERE step LIKE '1.%'").fetchone()[0]
    assert removed == 22_523


def test_exact_duplicates_after_the_overlap_are_11814(real):
    removed = real.execute("SELECT n_removed FROM stage_dedup_log WHERE step LIKE '2.%'").fetchone()[0]
    assert removed == 11_814


def test_date_range(real):
    first, last = real.execute("SELECT min(invoice_ts), max(invoice_ts) FROM stage_deduped").fetchone()
    assert str(first).startswith("2009-12-01")
    assert str(last).startswith("2011-12-09")


def test_guest_checkouts_are_about_23_percent_of_lines(real):
    pct = real.execute(
        "SELECT round(100.0 * sum(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) / count(*), 1)"
        " FROM stage_deduped"
    ).fetchone()[0]
    assert pct == pytest.approx(22.8, abs=0.2)


def test_no_line_is_left_unclassified(real):
    assert real.execute("SELECT count(*) FROM stage_lines WHERE line_type IS NULL").fetchone()[0] == 0


def test_every_fact_line_joins_a_dimension(real):
    assert real.execute("SELECT count(*) FROM fact_sales_line").fetchone()[0] == real.execute(
        "SELECT count(*) FROM stage_deduped"
    ).fetchone()[0]

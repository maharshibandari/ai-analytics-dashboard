"""The staging rules, checked line by line against the fixture."""

from __future__ import annotations


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def test_fixture_has_fourteen_delivered_lines(con):
    assert scalar(con, "SELECT count(*) FROM stage_raw") == 14


def test_cross_sheet_copy_is_dropped_once(con):
    log = con.execute("SELECT step, n_lines, n_removed FROM stage_dedup_log ORDER BY step").fetchall()
    assert log[0][1] == 14, "as delivered"
    assert log[1][1] == 13, "the 2010-2011 copy of invoice 500010 is dropped"
    assert log[2][1] == 12, "the duplicated line on invoice 500002 is collapsed"
    assert log[2][2] == 1


def test_invoice_500010_survives_exactly_once(con):
    assert scalar(con, "SELECT count(*) FROM stage_deduped WHERE invoice_no = '500010'") == 1


def test_line_types_are_assigned_correctly(con):
    counts = dict(con.execute("SELECT line_type, count(*) FROM stage_lines GROUP BY 1").fetchall())
    assert counts == {"sale": 8, "return": 1, "adjustment": 1, "free": 1, "fee": 1}


def test_non_product_codes_are_flagged(con):
    assert scalar(con, "SELECT is_nonproduct FROM stage_lines WHERE stock_code = 'POST'") is True
    assert scalar(con, "SELECT is_nonproduct FROM stage_lines WHERE stock_code = 'A1'") is False


def test_cancellation_and_negative_quantity_are_distinguished(con):
    assert scalar(con, "SELECT line_type FROM stage_lines WHERE invoice_no = 'C500005'") == "return"
    assert scalar(con, "SELECT line_type FROM stage_lines WHERE invoice_no = '500009'") == "adjustment"


def test_guest_checkout_has_no_customer(con):
    assert scalar(con, "SELECT count(*) FROM stage_lines WHERE invoice_no = '500006' AND customer_id IS NULL") == 1


def test_nothing_is_lost_between_staging_and_the_fact_table(con):
    assert scalar(con, "SELECT count(*) FROM fact_sales_line") == scalar(
        con, "SELECT count(*) FROM stage_deduped"
    )

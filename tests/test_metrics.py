"""Every metric, checked against numbers worked out by hand from the fixture."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def kpi(con):
    columns = [d[0] for d in con.execute("SELECT * FROM m_kpi_overview").description]
    return dict(zip(columns, con.execute("SELECT * FROM m_kpi_overview").fetchone()))


def test_revenue_reconciles_to_the_fixture(kpi):
    # 2x10 + 1x5 + 4x10 + 3x5 + 1x10 + 2x5 (guest) + 5x10 + 1x12 = 162
    assert kpi["gross_merchandise_revenue"] == pytest.approx(162.00)
    assert kpi["fee_revenue"] == pytest.approx(4.95)
    assert kpi["returns_value"] == pytest.approx(10.00)
    assert kpi["net_revenue"] == pytest.approx(156.95)


def test_order_and_customer_counts(kpi):
    assert kpi["sales_orders"] == 7
    assert kpi["identified_customers"] == 4
    assert kpi["average_order_value"] == pytest.approx(round(162 / 7, 2))


def test_guest_revenue_share_is_visible_not_hidden(kpi):
    assert kpi["revenue_anonymous_pct"] == pytest.approx(round(100 * 10 / 162, 2))
    assert kpi["revenue_identified_customer_pct"] + kpi["revenue_anonymous_pct"] == pytest.approx(100.0, abs=0.01)


def test_monthly_revenue_sums_to_the_total(con, kpi):
    total = con.execute("SELECT sum(gross_revenue) FROM m_monthly_revenue").fetchone()[0]
    assert total == pytest.approx(kpi["gross_merchandise_revenue"], abs=0.01)


def test_monthly_revenue_per_month(con):
    rows = dict(con.execute("SELECT month_id, gross_revenue FROM m_monthly_revenue").fetchall())
    assert rows == {
        "2010-01": pytest.approx(65.0),
        "2010-02": pytest.approx(25.0),
        "2010-03": pytest.approx(60.0),
        "2010-12": pytest.approx(12.0),
    }


def test_the_last_month_is_flagged_as_partial(con):
    partial = con.execute("SELECT month_id FROM m_monthly_revenue WHERE is_partial_month").fetchall()
    assert partial == [("2010-12",)]


def test_pareto_is_monotonic_and_ends_at_one_hundred(con):
    shares = [r[0] for r in con.execute(
        "SELECT cumulative_share_pct FROM m_customer_pareto ORDER BY percentile").fetchall()]
    assert shares == sorted(shares)
    assert shares[-1] == pytest.approx(100.0, abs=0.01)


def test_every_identified_customer_gets_an_rfm_segment(con):
    customers = con.execute("SELECT count(*) FROM m_rfm").fetchone()[0]
    segments = con.execute("SELECT sum(customers) FROM m_rfm_summary").fetchone()[0]
    assert customers == segments == 4
    assert con.execute("SELECT count(*) FROM m_rfm WHERE segment IS NULL").fetchone()[0] == 0


def test_rfm_revenue_matches_identified_merchandise_revenue(con, kpi):
    total = con.execute("SELECT sum(monetary) FROM m_rfm").fetchone()[0]
    identified = kpi["gross_merchandise_revenue"] * kpi["revenue_identified_customer_pct"] / 100
    assert total == pytest.approx(identified, abs=0.05)


def test_cohort_month_zero_is_always_one_hundred_percent(con):
    rows = con.execute(
        "SELECT cohort_month, retention_pct FROM m_cohort_retention WHERE month_index = 0"
    ).fetchall()
    assert rows, "there should be at least one cohort"
    assert all(pct == pytest.approx(100.0) for _, pct in rows)


def test_cohort_sizes_add_up_to_the_customer_base(con):
    total = con.execute(
        "SELECT sum(cohort_size) FROM (SELECT DISTINCT cohort_month, cohort_size FROM m_cohort_retention)"
    ).fetchone()[0]
    assert total == 4


def test_new_and_returning_revenue_adds_up(con, kpi):
    new = con.execute("SELECT sum(new_customer_revenue) FROM m_new_vs_returning").fetchone()[0]
    returning = con.execute("SELECT sum(returning_customer_revenue) FROM m_new_vs_returning").fetchone()[0]
    identified = kpi["gross_merchandise_revenue"] * kpi["revenue_identified_customer_pct"] / 100
    assert new + returning == pytest.approx(identified, abs=0.05)


def test_return_rate_matches_the_return_line(kpi):
    assert kpi["return_rate_pct"] == pytest.approx(round(100 * 10 / 162, 2))


def test_net_revenue_reconciles_to_the_dedup_log(con, kpi):
    # The staging log tracks the signed value of every line it keeps; net revenue
    # (sales + fees - returns) must land on the same number, or a line type is
    # being double counted somewhere.
    kept_value = con.execute("SELECT net_value FROM stage_dedup_log WHERE step LIKE '2.%'").fetchone()[0]
    excluded = con.execute(
        "SELECT coalesce(sum(line_revenue), 0) FROM stage_lines WHERE line_type IN ('adjustment', 'free')"
    ).fetchone()[0]
    assert kpi["net_revenue"] == pytest.approx(kept_value - excluded, abs=0.05)


def test_data_quality_ledger_accounts_for_every_dropped_line(con):
    log = dict(con.execute("SELECT step, n_removed FROM stage_dedup_log").fetchall())
    delivered = con.execute("SELECT count(*) FROM stage_raw").fetchone()[0]
    kept = con.execute("SELECT count(*) FROM stage_deduped").fetchone()[0]
    dropped = sum(v for k, v in log.items() if k.startswith(("1.", "2.")))
    assert delivered - dropped == kept

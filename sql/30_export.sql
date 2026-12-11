-- =====================================================================
-- 30_export.sql  Write every metric to reports/tables/*.csv.
--
-- The CSVs are committed so a reader can check the numbers in the README
-- without running anything, and so the charts have a stable input.
-- =====================================================================

COPY (SELECT * FROM m_kpi_overview)             TO '{{TABLES_DIR}}/kpi_overview.csv'            (HEADER);
COPY (SELECT * FROM m_yoy)                      TO '{{TABLES_DIR}}/year_over_year.csv'          (HEADER);
COPY (SELECT * FROM m_monthly_revenue)          TO '{{TABLES_DIR}}/monthly_revenue.csv'         (HEADER);
COPY (SELECT * FROM m_customer_pareto)          TO '{{TABLES_DIR}}/customer_pareto.csv'         (HEADER);
COPY (SELECT * FROM m_rfm_summary)              TO '{{TABLES_DIR}}/rfm_segments.csv'            (HEADER);
COPY (SELECT * FROM m_cohort_retention)         TO '{{TABLES_DIR}}/cohort_retention.csv'        (HEADER);
COPY (SELECT * FROM m_new_vs_returning)         TO '{{TABLES_DIR}}/new_vs_returning.csv'        (HEADER);
COPY (SELECT * FROM m_returns_by_month)         TO '{{TABLES_DIR}}/returns_by_month.csv'        (HEADER);
COPY (SELECT * FROM m_returns_by_product)       TO '{{TABLES_DIR}}/returns_by_product.csv'      (HEADER);
COPY (SELECT * FROM m_country_mix)              TO '{{TABLES_DIR}}/country_mix.csv'             (HEADER);
COPY (SELECT * FROM m_order_value_distribution) TO '{{TABLES_DIR}}/order_value_summary.csv'     (HEADER);
COPY (SELECT * FROM m_order_value_buckets)      TO '{{TABLES_DIR}}/order_value_buckets.csv'     (HEADER);
COPY (SELECT * FROM m_product_concentration)    TO '{{TABLES_DIR}}/product_concentration.csv'   (HEADER);
COPY (SELECT * FROM m_data_quality)             TO '{{TABLES_DIR}}/data_quality.csv'            (HEADER);
COPY (SELECT * FROM stage_dedup_log)            TO '{{TABLES_DIR}}/dedup_log.csv'               (HEADER);

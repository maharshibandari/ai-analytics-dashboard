-- =====================================================================
-- 20_metrics.sql  Every number the charts and the README quote.
--
-- Each metric is a view over fact_sales_line (plus the dimensions), so the
-- numbers are reproducible and the definitions live in one place. The measures
-- are always filtered on line_type: 'sale' for merchandise revenue, 'return'
-- for cancellations, 'fee' for postage and adjustments.
-- =====================================================================

-- ---------------------------------------------------------------------
-- Headline KPIs, one row. This is the dashboard's KPI strip.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_kpi_overview AS
SELECT
    (SELECT min(d.date) FROM fact_sales_line f JOIN dim_date d USING (date_key)) AS first_date,
    (SELECT max(d.date) FROM fact_sales_line f JOIN dim_date d USING (date_key)) AS last_date,
    count(*)                                                                     AS staged_lines,
    count(DISTINCT invoice_no)                                                   AS invoices,
    (SELECT count(*) FROM dim_product)                                           AS products,
    count(DISTINCT customer_key) FILTER (WHERE customer_key > 0 AND line_type = 'sale') AS identified_customers,
    round(sum(line_revenue) FILTER (WHERE line_type = 'sale'), 2)                AS gross_merchandise_revenue,
    round(sum(line_revenue) FILTER (WHERE line_type = 'fee'), 2)                 AS fee_revenue,
    round(abs(sum(line_revenue) FILTER (WHERE line_type = 'return')), 2)         AS returns_value,
    round(sum(line_revenue) FILTER (WHERE line_type IN ('sale', 'fee', 'return')), 2) AS net_revenue,
    round(
        100.0 * abs(sum(line_revenue) FILTER (WHERE line_type = 'return'))
        / nullif(sum(line_revenue) FILTER (WHERE line_type = 'sale'), 0), 2
    )                                                                            AS return_rate_pct,
    count(DISTINCT invoice_no) FILTER (WHERE line_type = 'sale')                 AS sales_orders,
    round(
        sum(line_revenue) FILTER (WHERE line_type = 'sale')
        / nullif(count(DISTINCT invoice_no) FILTER (WHERE line_type = 'sale'), 0), 2
    )                                                                            AS average_order_value,
    round(
        100.0 * sum(line_revenue) FILTER (WHERE line_type = 'sale' AND customer_key > 0)
        / nullif(sum(line_revenue) FILTER (WHERE line_type = 'sale'), 0), 2
    )                                                                            AS revenue_identified_customer_pct,
    round(
        100.0 * sum(line_revenue) FILTER (WHERE line_type = 'sale' AND customer_key = 0)
        / nullif(sum(line_revenue) FILTER (WHERE line_type = 'sale'), 0), 2
    )                                                                            AS revenue_anonymous_pct
FROM fact_sales_line;

-- ---------------------------------------------------------------------
-- Monthly revenue. is_partial_month marks the final month, which the workbook
-- cuts off on 2011-12-09; comparing it to a full month is the most common way
-- to misread this dataset.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_monthly_revenue AS
WITH last_month AS (
    SELECT date_trunc('month', max(d.date)) AS m
    FROM fact_sales_line f JOIN dim_date d USING (date_key)
),
agg AS (
    SELECT
        d.year,
        d.month,
        strftime(d.date, '%Y-%m')                                        AS month_id,
        date_trunc('month', min(d.date))::DATE                           AS month_start,
        round(sum(f.line_revenue) FILTER (WHERE f.line_type = 'sale'), 2)            AS gross_revenue,
        round(abs(sum(f.line_revenue) FILTER (WHERE f.line_type = 'return')), 2)     AS returns_value,
        round(sum(f.line_revenue) FILTER (WHERE f.line_type IN ('sale', 'fee', 'return')), 2) AS net_revenue,
        count(DISTINCT f.invoice_no) FILTER (WHERE f.line_type = 'sale')             AS orders,
        count(DISTINCT f.customer_key) FILTER (WHERE f.line_type = 'sale' AND f.customer_key > 0) AS customers,
        sum(f.quantity) FILTER (WHERE f.line_type = 'sale')                          AS units
    FROM fact_sales_line f
    JOIN dim_date d USING (date_key)
    GROUP BY 1, 2, 3
)
SELECT
    agg.*,
    round(gross_revenue / nullif(orders, 0), 2) AS average_order_value,
    round(units * 1.0 / nullif(orders, 0), 2)   AS units_per_order,
    month_start = (SELECT m FROM last_month)    AS is_partial_month
FROM agg
ORDER BY month_id;

-- ---------------------------------------------------------------------
-- Year on year. December 2011 is truncated, so the comparison uses January to
-- November for both years. Anything else compares 11 months to 12.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_yoy AS
WITH jan_nov AS (
    SELECT
        d.year,
        round(sum(f.line_revenue) FILTER (WHERE f.line_type = 'sale'), 2) AS revenue,
        count(DISTINCT f.invoice_no) FILTER (WHERE f.line_type = 'sale')  AS orders,
        count(DISTINCT f.customer_key) FILTER (WHERE f.line_type = 'sale' AND f.customer_key > 0) AS customers
    FROM fact_sales_line f
    JOIN dim_date d USING (date_key)
    WHERE d.month BETWEEN 1 AND 11
    GROUP BY 1
)
SELECT
    max(CASE WHEN year = 2010 THEN revenue END)   AS revenue_2010,
    max(CASE WHEN year = 2011 THEN revenue END)   AS revenue_2011,
    round(
        100.0 * (max(CASE WHEN year = 2011 THEN revenue END)
               - max(CASE WHEN year = 2010 THEN revenue END))
        / nullif(max(CASE WHEN year = 2010 THEN revenue END), 0), 2
    )                                             AS revenue_growth_pct,
    max(CASE WHEN year = 2010 THEN orders END)    AS orders_2010,
    max(CASE WHEN year = 2011 THEN orders END)    AS orders_2011,
    max(CASE WHEN year = 2010 THEN customers END) AS customers_2010,
    max(CASE WHEN year = 2011 THEN customers END) AS customers_2011,
    round(
        max(CASE WHEN year = 2011 THEN revenue END) / nullif(max(CASE WHEN year = 2011 THEN orders END), 0)
      - max(CASE WHEN year = 2010 THEN revenue END) / nullif(max(CASE WHEN year = 2010 THEN orders END), 0), 2
    )                                             AS aov_change
FROM jan_nov;

-- ---------------------------------------------------------------------
-- Customer concentration, one row per revenue percentile (1 = biggest spenders).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_customer_pareto AS
WITH per_customer AS (
    SELECT customer_key, sum(line_revenue) AS revenue
    FROM fact_sales_line
    WHERE line_type = 'sale' AND customer_key > 0
    GROUP BY 1
),
ranked AS (
    SELECT
        customer_key,
        revenue,
        ntile(100) OVER (ORDER BY revenue DESC) AS percentile,
        sum(revenue) OVER ()                    AS total_revenue
    FROM per_customer
)
SELECT
    percentile,
    count(*)                                             AS customers,
    round(sum(revenue), 2)                               AS revenue,
    round(100.0 * sum(revenue) / max(total_revenue), 2)  AS revenue_share_pct,
    round(100.0 * sum(sum(revenue)) OVER (ORDER BY percentile)
          / max(total_revenue), 2)                       AS cumulative_share_pct
FROM ranked
GROUP BY percentile
ORDER BY percentile;

-- ---------------------------------------------------------------------
-- RFM. Recency is measured from the last day in the data, not from today, so
-- the segmentation is reproducible whenever it is run.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_rfm AS
WITH anchor AS (
    SELECT max(d.date) AS as_of
    FROM fact_sales_line f JOIN dim_date d USING (date_key)
),
base AS (
    SELECT
        f.customer_key,
        dc.customer_id,
        dc.country,
        date_diff('day', max(d.date), (SELECT as_of FROM anchor)) AS recency_days,
        count(DISTINCT f.invoice_no)                              AS frequency,
        round(sum(f.line_revenue), 2)                             AS monetary
    FROM fact_sales_line f
    JOIN dim_date d USING (date_key)
    JOIN dim_customer dc USING (customer_key)
    WHERE f.line_type = 'sale' AND f.customer_key > 0
    GROUP BY 1, 2, 3
),
scored AS (
    SELECT
        *,
        6 - ntile(5) OVER (ORDER BY recency_days)                AS r_score,
        ntile(5) OVER (ORDER BY frequency, monetary)             AS f_score,
        ntile(5) OVER (ORDER BY monetary)                        AS m_score
    FROM base
)
SELECT
    *,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 3 AND f_score >= 3                  THEN 'Loyal'
        WHEN r_score >= 4 AND f_score <= 2                  THEN 'New / promising'
        WHEN r_score = 3 AND f_score <= 2                   THEN 'Needs attention'
        WHEN r_score <= 2 AND f_score >= 3 AND m_score >= 3 THEN 'At risk (high value)'
        WHEN r_score <= 2 AND f_score <= 2                  THEN 'Hibernating'
        ELSE 'Other'
    END AS segment
FROM scored;

CREATE OR REPLACE VIEW m_rfm_summary AS
WITH total AS (SELECT sum(monetary) AS total_revenue FROM m_rfm)
SELECT
    segment,
    count(*)                                                     AS customers,
    round(100.0 * count(*) / sum(count(*)) OVER (), 2)           AS customer_share_pct,
    round(sum(monetary), 2)                                      AS revenue,
    round(100.0 * sum(monetary) / (SELECT total_revenue FROM total), 2) AS revenue_share_pct,
    round(avg(recency_days), 1)                                  AS avg_recency_days,
    round(avg(frequency), 2)                                     AS avg_orders,
    round(avg(monetary), 2)                                      AS avg_revenue
FROM m_rfm
GROUP BY 1
ORDER BY revenue DESC;

-- ---------------------------------------------------------------------
-- Cohort retention: month of first purchase, then activity in each later month.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_cohort_retention AS
WITH firsts AS (
    SELECT f.customer_key, date_trunc('month', min(d.date)) AS cohort_month
    FROM fact_sales_line f JOIN dim_date d USING (date_key)
    WHERE f.line_type = 'sale' AND f.customer_key > 0
    GROUP BY 1
),
sizes AS (
    SELECT cohort_month, count(*) AS cohort_size FROM firsts GROUP BY 1
),
activity AS (
    SELECT
        f.customer_key,
        date_trunc('month', d.date) AS activity_month,
        sum(f.line_revenue)         AS revenue
    FROM fact_sales_line f JOIN dim_date d USING (date_key)
    WHERE f.line_type = 'sale' AND f.customer_key > 0
    GROUP BY 1, 2
)
SELECT
    strftime(firsts.cohort_month, '%Y-%m')                              AS cohort_month,
    sizes.cohort_size,
    date_diff('month', firsts.cohort_month, activity.activity_month)     AS month_index,
    count(DISTINCT activity.customer_key)                                AS active_customers,
    round(100.0 * count(DISTINCT activity.customer_key) / sizes.cohort_size, 1) AS retention_pct,
    round(sum(activity.revenue), 2)                                      AS revenue
FROM firsts
JOIN sizes     USING (cohort_month)
JOIN activity  USING (customer_key)
GROUP BY 1, 2, 3
ORDER BY 1, 3;

-- ---------------------------------------------------------------------
-- New vs returning revenue by month. "New" means the customer's first purchase
-- month equals the order month.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_new_vs_returning AS
WITH firsts AS (
    SELECT f.customer_key, date_trunc('month', min(d.date)) AS cohort_month
    FROM fact_sales_line f JOIN dim_date d USING (date_key)
    WHERE f.line_type = 'sale' AND f.customer_key > 0
    GROUP BY 1
),
monthly AS (
    SELECT
        f.customer_key,
        date_trunc('month', d.date) AS month_start,
        sum(f.line_revenue)         AS revenue
    FROM fact_sales_line f JOIN dim_date d USING (date_key)
    WHERE f.line_type = 'sale' AND f.customer_key > 0
    GROUP BY 1, 2
)
SELECT
    strftime(monthly.month_start, '%Y-%m')                                             AS month_id,
    round(sum(monthly.revenue) FILTER (WHERE firsts.cohort_month = monthly.month_start), 2) AS new_customer_revenue,
    round(coalesce(sum(monthly.revenue) FILTER (WHERE firsts.cohort_month < monthly.month_start), 0), 2) AS returning_customer_revenue,
    count(DISTINCT monthly.customer_key) FILTER (WHERE firsts.cohort_month = monthly.month_start) AS new_customers,
    count(DISTINCT monthly.customer_key) FILTER (WHERE firsts.cohort_month < monthly.month_start)::BIGINT AS returning_customers
FROM monthly
JOIN firsts USING (customer_key)
GROUP BY 1
ORDER BY 1;

-- ---------------------------------------------------------------------
-- Returns by month and by product.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_returns_by_month AS
SELECT
    strftime(d.date, '%Y-%m')                                                    AS month_id,
    round(abs(sum(f.line_revenue) FILTER (WHERE f.line_type = 'return')), 2)      AS returned_value,
    round(sum(f.line_revenue) FILTER (WHERE f.line_type = 'sale'), 2)             AS gross_revenue,
    round(
        100.0 * abs(sum(f.line_revenue) FILTER (WHERE f.line_type = 'return'))
        / nullif(sum(f.line_revenue) FILTER (WHERE f.line_type = 'sale'), 0), 2
    )                                                                            AS return_rate_pct,
    count(DISTINCT f.invoice_no) FILTER (WHERE f.line_type = 'return')            AS cancellation_invoices
FROM fact_sales_line f
JOIN dim_date d USING (date_key)
GROUP BY 1
ORDER BY 1;

CREATE OR REPLACE VIEW m_returns_by_product AS
WITH sold AS (
    SELECT product_key, sum(quantity) AS units, sum(line_revenue) AS revenue
    FROM fact_sales_line WHERE line_type = 'sale' GROUP BY 1
),
returned AS (
    SELECT product_key, abs(sum(quantity)) AS units, abs(sum(line_revenue)) AS value
    FROM fact_sales_line WHERE line_type = 'return' GROUP BY 1
)
SELECT
    p.stock_code,
    p.description,
    sold.units                                            AS sold_units,
    coalesce(returned.units, 0)                           AS returned_units,
    round(100.0 * coalesce(returned.units, 0) / sold.units, 2) AS return_rate_pct,
    round(coalesce(returned.value, 0), 2)                 AS returned_value,
    round(sold.revenue, 2)                                AS sold_revenue
FROM sold
JOIN dim_product p USING (product_key)
LEFT JOIN returned USING (product_key)
WHERE sold.units >= 500
ORDER BY return_rate_pct DESC;

-- ---------------------------------------------------------------------
-- Geography and order-size distribution.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_country_mix AS
SELECT
    dc.country,
    count(DISTINCT f.customer_key) FILTER (WHERE f.customer_key > 0)  AS customers,
    count(DISTINCT f.invoice_no)                                      AS orders,
    round(sum(f.line_revenue), 2)                                     AS revenue,
    round(100.0 * sum(f.line_revenue) / sum(sum(f.line_revenue)) OVER (), 2) AS revenue_share_pct,
    round(sum(f.line_revenue) / nullif(count(DISTINCT f.invoice_no), 0), 2)  AS average_order_value
FROM fact_sales_line f
JOIN dim_customer dc USING (customer_key)
WHERE f.line_type = 'sale'
GROUP BY 1
ORDER BY revenue DESC;

CREATE OR REPLACE VIEW m_order_value_distribution AS
WITH orders AS (
    SELECT invoice_no, sum(line_revenue) AS order_value, sum(quantity) AS units, count(*) AS lines
    FROM fact_sales_line
    WHERE line_type = 'sale'
    GROUP BY 1
)
SELECT
    count(*)                                        AS orders,
    round(avg(order_value), 2)                      AS mean_order_value,
    round(median(order_value), 2)                   AS median_order_value,
    round(quantile_cont(order_value, 0.9), 2)       AS p90_order_value,
    round(quantile_cont(order_value, 0.99), 2)      AS p99_order_value,
    round(max(order_value), 2)                      AS max_order_value,
    round(avg(units), 2)                            AS mean_units_per_order,
    round(avg(lines), 2)                            AS mean_lines_per_order
FROM orders;

CREATE OR REPLACE VIEW m_order_value_buckets AS
WITH orders AS (
    SELECT invoice_no, sum(line_revenue) AS order_value
    FROM fact_sales_line
    WHERE line_type = 'sale'
    GROUP BY 1
),
bucketed AS (
    SELECT
        order_value,
        CASE
            WHEN order_value < 50   THEN 'under 50'
            WHEN order_value < 100  THEN '50-100'
            WHEN order_value < 250  THEN '100-250'
            WHEN order_value < 500  THEN '250-500'
            WHEN order_value < 1000 THEN '500-1000'
            ELSE '1000+'
        END AS bucket,
        CASE
            WHEN order_value < 50   THEN 1
            WHEN order_value < 100  THEN 2
            WHEN order_value < 250  THEN 3
            WHEN order_value < 500  THEN 4
            WHEN order_value < 1000 THEN 5
            ELSE 6
        END AS bucket_order
    FROM orders
)
SELECT
    bucket,
    count(*)                                             AS orders,
    round(100.0 * count(*) / sum(count(*)) OVER (), 2)   AS order_share_pct,
    round(sum(order_value), 2)                           AS revenue,
    round(100.0 * sum(order_value) / sum(sum(order_value)) OVER (), 2) AS revenue_share_pct
FROM bucketed
GROUP BY bucket, bucket_order
ORDER BY bucket_order;

-- ---------------------------------------------------------------------
-- Product concentration: how few SKUs carry the revenue.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_product_concentration AS
WITH per_product AS (
    SELECT product_key, sum(line_revenue) AS revenue
    FROM fact_sales_line WHERE line_type = 'sale' GROUP BY 1
),
ranked AS (
    SELECT
        revenue,
        row_number() OVER (ORDER BY revenue DESC) AS rn,
        sum(revenue) OVER ()                      AS total_revenue
    FROM per_product
)
SELECT
    CASE
        WHEN rn <= 10  THEN 'top 10'
        WHEN rn <= 50  THEN '11-50'
        WHEN rn <= 100 THEN '51-100'
        WHEN rn <= 500 THEN '101-500'
        ELSE '501+'
    END                                              AS rank_bucket,
    count(*)                                         AS products,
    round(sum(revenue), 2)                           AS revenue,
    round(100.0 * sum(revenue) / max(total_revenue), 2) AS revenue_share_pct
FROM ranked
GROUP BY 1
ORDER BY min(rn);

-- ---------------------------------------------------------------------
-- Data quality ledger. Every cleaning decision, its size, and its money value.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW m_data_quality AS
WITH delivered AS (SELECT count(*) AS n FROM stage_raw),
step_counts AS (
    SELECT
        max(CASE WHEN step LIKE '1.%' THEN n_removed END) AS overlap_removed,
        max(CASE WHEN step LIKE '2.%' THEN n_removed END) AS dupes_removed
    FROM stage_dedup_log
)
SELECT
    'rows delivered by the workbook (both sheets)' AS issue,
    (SELECT n FROM delivered)::BIGINT              AS rows_affected,
    100.0                                          AS pct_of_delivered_rows,
    0.0                                            AS value_impact_gbp,
    'raw'                                          AS handling
UNION ALL
SELECT 'cross-sheet overlap copies dropped (2010-12-01..09)', overlap_removed,
       round(100.0 * overlap_removed / (SELECT n FROM delivered), 2),
       (SELECT round(max(net_value) FILTER (WHERE step LIKE '0.%')
                   - max(net_value) FILTER (WHERE step LIKE '1.%'), 2) FROM stage_dedup_log),
       'dropped'
FROM step_counts
UNION ALL
SELECT 'exact duplicate lines collapsed', dupes_removed,
       round(100.0 * dupes_removed / (SELECT n FROM delivered), 2),
       (SELECT round(max(net_value) FILTER (WHERE step LIKE '1.%')
                   - max(net_value) FILTER (WHERE step LIKE '2.%'), 2) FROM stage_dedup_log),
       'dropped'
FROM step_counts
UNION ALL
SELECT 'lines with no customer id',
       count(*), round(100.0 * count(*) / (SELECT n FROM delivered), 2),
       round(sum(line_revenue) FILTER (WHERE line_type = 'sale'), 2), 'kept, customer_key = 0'
FROM stage_lines WHERE customer_id IS NULL
UNION ALL
SELECT 'cancellation invoices (line_type = return)',
       count(*), round(100.0 * count(*) / (SELECT n FROM delivered), 2),
       round(abs(sum(line_revenue)), 2), 'kept, excluded from revenue'
FROM stage_lines WHERE line_type = 'return'
UNION ALL
SELECT 'negative quantity outside a cancellation invoice',
       count(*), round(100.0 * count(*) / (SELECT n FROM delivered), 2),
       round(abs(sum(line_revenue)), 2),
       'kept, line_type = adjustment (' || cast(sum(quantity) as varchar) || ' units, no price)'
FROM stage_lines WHERE line_type = 'adjustment'
UNION ALL
SELECT 'lines priced at zero',
       count(*), round(100.0 * count(*) / (SELECT n FROM delivered), 2),
       0.0,
       'kept, line_type = free (' || cast(sum(quantity) as varchar) || ' units given away)'
FROM stage_lines WHERE line_type = 'free'
UNION ALL
SELECT 'non-product lines (postage, fees, vouchers, adjustments)',
       count(*), round(100.0 * count(*) / (SELECT n FROM delivered), 2),
       round(sum(line_revenue), 2), 'kept, line_type = fee'
FROM stage_lines WHERE line_type = 'fee'
UNION ALL
SELECT 'lines with no description',
       count(*), round(100.0 * count(*) / (SELECT n FROM delivered), 2),
       0.0, 'kept, description null'
FROM stage_lines WHERE description IS NULL
ORDER BY rows_affected DESC;

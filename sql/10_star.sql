-- =====================================================================
-- 10_star.sql  A small star schema: three dimensions and one fact table.
--
-- The point of the star is that every metric below is a GROUP BY over the same
-- fact table with the same filters. It is also the shape that maps one-to-one
-- onto a Power BI model (see docs/powerbi-rebuild.md).
-- =====================================================================

CREATE OR REPLACE TABLE dim_date AS
SELECT
    CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key,
    d                                      AS date,
    year(d)                                AS year,
    quarter(d)                             AS quarter,
    month(d)                               AS month,
    strftime(d, '%B')                      AS month_name,
    strftime(d, '%b')                      AS month_short,
    week(d)                                AS iso_week,
    dayofweek(d)                           AS day_of_week,
    dayname(d)                             AS day_name,
    dayofweek(d) IN (0, 6)                 AS is_weekend
FROM (
    SELECT unnest(generate_series(DATE '2009-12-01', DATE '2011-12-31', INTERVAL 1 DAY))::DATE AS d
);

CREATE OR REPLACE TABLE dim_product AS
WITH descriptions AS (
    SELECT stock_code, description, count(*) AS n
    FROM stage_lines
    WHERE description IS NOT NULL
    GROUP BY 1, 2
),
best_description AS (
    SELECT stock_code, arg_max(description, n) AS description
    FROM descriptions
    GROUP BY 1
),
codes AS (
    SELECT
        stock_code,
        count(*)               AS n_lines,
        bool_or(is_nonproduct) AS is_nonproduct
    FROM stage_lines
    GROUP BY 1
)
SELECT
    row_number() OVER (ORDER BY codes.stock_code) AS product_key,
    codes.stock_code,
    best_description.description,
    codes.n_lines,
    coalesce(codes.is_nonproduct, false) AS is_nonproduct
FROM codes
LEFT JOIN best_description USING (stock_code);

CREATE OR REPLACE TABLE dim_customer AS
-- Built from every line, not just sales lines: a customer who only ever appears
-- on a cancelled invoice still needs a dimension row, otherwise the fact table
-- silently loses those lines on the join. The customer measures are still
-- computed from sale lines only.
WITH base AS (
    SELECT
        coalesce(customer_id, -1)                                       AS customer_join_key,
        customer_id,
        arg_max(country, n)                                             AS country,
        CAST(min(invoice_ts) FILTER (WHERE line_type = 'sale') AS DATE)  AS first_order_date,
        CAST(max(invoice_ts) FILTER (WHERE line_type = 'sale') AS DATE)  AS last_order_date,
        count(DISTINCT invoice_no) FILTER (WHERE line_type = 'sale')     AS lifetime_orders,
        round(sum(line_revenue) FILTER (WHERE line_type = 'sale'), 2)    AS lifetime_revenue
    FROM (
        SELECT
            customer_id, country, invoice_ts, invoice_no, line_revenue, line_type,
            count(*) OVER (PARTITION BY customer_id, country) AS n
        FROM stage_lines
    )
    GROUP BY 1, 2
)
SELECT
    -- customer_key 0 is reserved for guest checkouts, so every metric can use
    -- "customer_key > 0" to mean "an identified customer" and get it right.
    CASE
        WHEN customer_id IS NULL THEN 0
        ELSE row_number() OVER (PARTITION BY (customer_id IS NULL) ORDER BY customer_join_key)
    END                                            AS customer_key,
    customer_join_key,
    customer_id,
    customer_id IS NULL                            AS is_anonymous,
    CASE WHEN customer_id IS NULL THEN 'Unknown (guest checkout)' ELSE country END AS country,
    first_order_date,
    last_order_date,
    lifetime_orders,
    lifetime_revenue
FROM base;

CREATE OR REPLACE TABLE fact_sales_line AS
SELECT
    row_number() OVER ()      AS line_id,
    l.invoice_no,
    d.date_key,
    p.product_key,
    c.customer_key,
    l.quantity,
    l.price                   AS unit_price,
    round(l.line_revenue, 2)  AS line_revenue,
    l.line_type,
    l.line_type = 'sale'      AS is_sale,
    l.line_type = 'return'    AS is_return,
    l.customer_id IS NOT NULL AS is_identified_customer,
    l.country
FROM stage_lines l
JOIN dim_date d     ON d.date = l.invoice_ts::DATE
JOIN dim_product p  ON p.stock_code = l.stock_code
JOIN dim_customer c ON c.customer_join_key = coalesce(l.customer_id, -1);

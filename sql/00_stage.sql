-- =====================================================================
-- 00_stage.sql  Staging: typed lines, de-duplicated, classified.
--
-- Nothing is silently dropped. Every removal is counted in stage_dedup_log so
-- the cost of each rule is measurable, and every surviving line gets a
-- line_type so downstream SQL never re-derives what a row means.
-- =====================================================================

-- Materialised once: every later step joins this 1.1 M-row table.
CREATE OR REPLACE TABLE stage_raw AS
SELECT * FROM {{LINES}};

-- ---------------------------------------------------------------------
-- De-duplication, in two separate steps because they are two separate
-- problems:
--   1. The workbook ships two sheets that overlap for nine days
--      (2010-12-01 .. 2010-12-09). The same invoices appear in both sheets.
--   2. Exact duplicate lines exist inside the data itself.
--
-- Step 1 keeps the Year 2009-2010 copy of an overlapping line and drops the
-- Year 2010-2011 copy. The sheet names below are the workbook's own. Step 2 collapses byte-identical lines to one. Step 2 is an
-- assumption: a genuine re-scan of the same SKU at the same price on the same
-- timestamp is indistinguishable from a duplicated row, and the dataset's
-- documentation does not settle it. The cost of the assumption is quantified in
-- m_data_quality instead of being hidden.
-- ---------------------------------------------------------------------

CREATE OR REPLACE TABLE stage_step1 AS
SELECT r.*
FROM stage_raw r
WHERE NOT (
    r.source_sheet = 'Year 2010-2011'
    AND r.invoice_ts < TIMESTAMP '2010-12-10'
    AND EXISTS (
        SELECT 1
        FROM stage_raw s
        WHERE s.source_sheet = 'Year 2009-2010'
          AND s.invoice_no  = r.invoice_no
          AND s.stock_code  = r.stock_code
          AND s.quantity    = r.quantity
          AND s.invoice_ts  = r.invoice_ts
          AND s.price       = r.price
    )
);

CREATE OR REPLACE TABLE stage_deduped AS
SELECT * FROM stage_step1
QUALIFY row_number() OVER (
    PARTITION BY invoice_no, stock_code, quantity, invoice_ts, price
    ORDER BY source_sheet
) = 1;

CREATE OR REPLACE TABLE stage_dedup_log AS
SELECT '0. as delivered' AS step, count(*) AS n_lines,
       round(sum(quantity * price), 2) AS net_value, 0 AS n_removed
FROM stage_raw
UNION ALL
SELECT '1. cross-sheet overlap copies dropped', count(*), round(sum(quantity * price), 2),
       (SELECT count(*) FROM stage_raw) - count(*)
FROM stage_step1
UNION ALL
SELECT '2. exact duplicate lines collapsed', count(*), round(sum(quantity * price), 2),
       (SELECT count(*) FROM stage_step1) - count(*)
FROM stage_deduped
ORDER BY step;

-- ---------------------------------------------------------------------
-- Classification.
--
-- The workbook mixes products with postage, carriage, bank charges, manual
-- adjustments, Amazon fees, gift vouchers, discounts and a bad-debt write-off.
-- Summing Quantity x Price without separating them gives a revenue number that
-- is wrong in both directions: postage and vouchers inflate it, the Amazon fee
-- and the bad-debt line cut it.
--
-- line_type, tested in this order:
--   fee         non-product code: postage, carriage, charges, vouchers, manual
--               adjustments, Amazon fees, bad debt, and their refunds. Checked
--               first so a negative-priced "Adjust bad debt" line cannot be
--               mistaken for a giveaway.
--   return      cancellation invoice (InvoiceNo starts with C) on a product
--   adjustment  product line with quantity <= 0 that is not a cancellation
--               (stock write-offs; these carry no price at all)
--   free        product line priced at zero (samples, giveaways)
--   sale        product line at a positive price
-- ---------------------------------------------------------------------

CREATE OR REPLACE VIEW stage_lines AS
SELECT
    *,
    quantity * price AS line_revenue,
    invoice_no LIKE 'C%' AS is_cancellation,
    (
        stock_code IN ('POST', 'D', 'M', 'B', 'BANK CHARGES', 'C2', 'PAD', 'DOT', 'CRUK', 'S', 'AMAZONFEE')
        OR stock_code ILIKE 'gift_0001%'
        OR stock_code ILIKE 'TEST%'
        OR stock_code ILIKE 'ADJUST%'
    ) AS is_nonproduct,
    customer_id IS NOT NULL AS is_identified_customer,
    CASE
        WHEN (
            stock_code IN ('POST', 'D', 'M', 'B', 'BANK CHARGES', 'C2', 'PAD', 'DOT', 'CRUK', 'S', 'AMAZONFEE')
            OR stock_code ILIKE 'gift_0001%'
            OR stock_code ILIKE 'TEST%'
            OR stock_code ILIKE 'ADJUST%'
        ) THEN 'fee'
        WHEN invoice_no LIKE 'C%' THEN 'return'
        WHEN quantity <= 0        THEN 'adjustment'
        WHEN price <= 0           THEN 'free'
        ELSE 'sale'
    END AS line_type
FROM stage_deduped;

# Rebuilding this dashboard in Power BI

No `.pbix` ships with this repository. A `.pbix` is a binary only Power BI Desktop can produce
correctly, and a hand-made or renamed file would be a prop rather than a working report. What follows
is the complete rebuild: model, Power Query steps, DAX, visual layout, security and refresh. Followed in
order it reproduces `reports/dashboard.html` in about an hour.

## 1. Model

Star schema, four tables, single-direction relationships from the fact to each dimension.

| Table | Grain | Key columns |
| --- | --- | --- |
| `fact_sales_line` | one invoice line | `invoice_no`, `date_key`, `product_key`, `customer_key`, `quantity`, `unit_price`, `line_revenue`, `line_type` |
| `dim_date` | one day | `date_key`, `date`, `year`, `quarter`, `month`, `month_name`, `is_weekend` |
| `dim_product` | one stock code | `product_key`, `stock_code`, `description`, `is_nonproduct` |
| `dim_customer` | one customer id | `customer_key`, `customer_id`, `country`, `first_order_date`, `is_anonymous` |

- `fact_sales_line[date_key]` → `dim_date[date_key]` (many-to-one)
- `fact_sales_line[product_key]` → `dim_product[product_key]` (many-to-one)
- `fact_sales_line[customer_key]` → `dim_customer[customer_key]` (many-to-one)
- Mark `dim_date` as the date table; sort `month_name` by `month`.
- Hide every `*_key` column from the report view; users see `stock_code`, `country` and `date`.
- Keep `line_type` visible. It is the whole trick: it is what stops `sum(quantity * price)` from
  becoming a wrong revenue number.

To get the tables, export the model from DuckDB once:

```sql
COPY fact_sales_line TO 'fact_sales_line.parquet' (FORMAT parquet);
COPY dim_date        TO 'dim_date.parquet'        (FORMAT parquet);
COPY dim_product     TO 'dim_product.parquet'     (FORMAT parquet);
COPY dim_customer    TO 'dim_customer.parquet'    (FORMAT parquet);
```

or rebuild them in Power Query with the steps below, which is what you would do to keep the refresh
inside Power BI.

## 2. Power Query steps

1. **Source**: `data/raw/online_retail_II.xlsx`, both sheets, `Promote headers`, then set types
   manually: `Invoice` text (it contains `C`-prefixed values), `Quantity` integer, `Price` decimal,
   `InvoiceDate` date/time, `Customer ID` integer.
2. **Append** the two sheets, keeping a `source_sheet` column.
3. **Overlap rule**: drop rows where `source_sheet = "Year 2010-2011"` and `InvoiceDate < 2010-12-10`
   and a matching row exists in "Year 2009-2010". In M: filter to the overlap window, `Table.NestedJoin`
   on the five identifying columns, `Table.Join` with `JoinKind.LeftAnti`, append the untouched rows.
4. **Duplicate rule**: `Table.Distinct` on `{Invoice, StockCode, Quantity, InvoiceDate, Price}`.
5. **Classify**: add a custom column `line_type` with the same order of tests as `sql/00_stage.sql`:
   non-product codes first (`POST, D, M, B, BANK CHARGES, C2, PAD, DOT, CRUK, S, AMAZONFEE`,
   `gift_0001*`, `TEST*`, `ADJUST*`), then `Invoice` starting with `C` → return, then `Quantity <= 0` →
   adjustment, then `Price <= 0` → free, else sale.
6. **Measure column**: `line_revenue = [Quantity] * [Price]`, kept signed.
7. **Guest checkouts**: `customer_key = if [Customer ID] = null then 0 else [Customer ID]`.
8. **Date table**: `Calendar(Date(2009,12,1), Date(2011,12,31))` plus `Year`, `Month`, `Month name`,
   `Quarter`, `Is weekend`.
9. **Partial month flag**: add `is_partial_month = ([Year] = 2011 and [Month] = 12)` to `dim_date` and
   use it to grey the last bar instead of comparing nine days against a month.

## 3. DAX

Put these on a disconnected `_Measures` table.

```dax
Merchandise Revenue =
CALCULATE ( SUM ( fact_sales_line[line_revenue] ), fact_sales_line[line_type] = "sale" )

Returns Value =
CALCULATE ( -SUM ( fact_sales_line[line_revenue] ), fact_sales_line[line_type] = "return" )

Return Rate % = DIVIDE ( [Returns Value], [Merchandise Revenue] )

Fee Revenue =
CALCULATE ( SUM ( fact_sales_line[line_revenue] ), fact_sales_line[line_type] = "fee" )

Net Revenue = [Merchandise Revenue] + [Fee Revenue] - [Returns Value]

Sales Orders =
CALCULATE ( DISTINCTCOUNT ( fact_sales_line[invoice_no] ), fact_sales_line[line_type] = "sale" )

Average Order Value = DIVIDE ( [Merchandise Revenue], [Sales Orders] )

Median Order Value =
MEDIANX (
    SUMMARIZE (
        FILTER ( fact_sales_line, fact_sales_line[line_type] = "sale" ),
        fact_sales_line[invoice_no],
        "order_value", SUM ( fact_sales_line[line_revenue] )
    ),
    [order_value]
)

Revenue LY =
CALCULATE ( [Merchandise Revenue], SAMEPERIODLASTYEAR ( dim_date[date] ) )

Revenue YoY % = DIVIDE ( [Merchandise Revenue] - [Revenue LY], [Revenue LY] )

Guest Revenue % =
DIVIDE (
    CALCULATE ( [Merchandise Revenue], fact_sales_line[customer_key] = 0 ),
    [Merchandise Revenue]
)
```

RFM. Use a fixed anchor so the segmentation is reproducible:

```dax
RFM Anchor = DATE ( 2011, 12, 9 )

Recency Days =
DATEDIFF (
    CALCULATE ( MAX ( fact_sales_line[date_key] ), fact_sales_line[line_type] = "sale" ),
    [RFM Anchor],
    DAY
)

Frequency =
CALCULATE ( DISTINCTCOUNT ( fact_sales_line[invoice_no] ), fact_sales_line[line_type] = "sale" )

Monetary = [Merchandise Revenue]

R Score =
VAR r = [Recency Days]
RETURN SWITCH ( TRUE (), r <= 30, 5, r <= 90, 4, r <= 180, 3, r <= 365, 2, 1 )

F Score =
VAR f = [Frequency]
RETURN SWITCH ( TRUE (), f >= 20, 5, f >= 10, 4, f >= 5, 3, f >= 2, 2, 1 )

M Score =
VAR m = [Monetary]
RETURN SWITCH ( TRUE (), m >= 10000, 5, m >= 5000, 4, m >= 2000, 3, m >= 500, 2, 1 )

RFM Segment =
VAR r = [R Score]
VAR f = [F Score]
VAR m = [M Score]
RETURN
    SWITCH ( TRUE (),
        r >= 4 && f >= 4 && m >= 4, "Champions",
        r >= 3 && f >= 3,           "Loyal",
        r >= 4 && f <= 2,           "New / promising",
        r = 3  && f <= 2,           "Needs attention",
        r <= 2 && f >= 3 && m >= 3, "At risk (high value)",
        r <= 2 && f <= 2,           "Hibernating",
        "Other"
    )
```

Cohort retention (matrix visual: rows = cohort, columns = month index):

```dax
First Purchase Month =
CALCULATE ( MIN ( dim_date[date] ), ALLEXCEPT ( dim_customer, dim_customer[customer_key] ) )

Cohort Month = FORMAT ( [First Purchase Month], "YYYY-MM" )

Months Since First =
DATEDIFF ( [First Purchase Month], MIN ( dim_date[date] ), MONTH )

Cohort Size =
CALCULATE ( DISTINCTCOUNT ( dim_customer[customer_key] ), ALL ( dim_date ) )

Cohort Retention % =
DIVIDE ( DISTINCTCOUNT ( fact_sales_line[customer_key] ), [Cohort Size] )
```

## 4. Visuals

Matching `reports/dashboard.html`:

| Visual | Type | Fields |
| --- | --- | --- |
| KPI strip | 6 cards | Merchandise Revenue, Sales Orders, AOV, Return Rate %, top-1% share, at-risk revenue |
| Monthly revenue | column + line | `dim_date[month]` axis, Merchandise Revenue columns, Net Revenue line; conditional formatting on `is_partial_month` |
| Concentration | line | customer rank percentile on X (add a rank column in Power Query), cumulative revenue share on Y, 45-degree reference line |
| RFM | bar | `RFM Segment` on Y, Merchandise Revenue on X, tooltip with customers and average recency |
| Cohorts | matrix | `Cohort Month` rows, `Months Since First` columns, `Cohort Retention %` values, conditional colour scale |
| Returns | line + bar | monthly `Return Rate %`; top 10 SKUs by return rate (filter `sold_units >= 500`) |
| Geography | bar | `dim_customer[country]`, Merchandise Revenue, UK excluded with a card showing its share |
| Order values | column | order-value buckets from a summarised orders table |
| Forecast | line | actuals vs both baselines from `reports/tables/forecast_backtest.csv` |

Slicers: date range, `dim_customer[country]`, `line_type`. Put `is_partial_month` in the tooltip of every
monthly visual so a nine-day December can never be read as a collapse.

## 5. Security

```dax
-- Role: country manager
[country] = "United Kingdom"

-- Role: account manager (only their own accounts)
[account_owner] = USERPRINCIPALNAME ()
```

The second role needs an owner column on `dim_customer`. It is not in the source data, and pretending
otherwise would be security theatre; add it from a CRM export before using it.

## 6. Refresh and limits

- **Import mode** fits: 1.03M rows, roughly 60 MB in the model, refreshes from parquet in seconds.
- **Incremental refresh** on `dim_date[date]` with a rolling archive if the ledger keeps growing.
- **Median order value** needs the `SUMMARIZE`d table above; Power BI has no native median over a
  measure, and `AVERAGE` on order values gives a number nearly twice the median (£497 vs £301).
- **Ties**: the DuckDB RFM uses `NTILE`, which breaks ties arbitrarily. The DAX bands above are explicit
  and reproducible, which is why they are written as thresholds rather than percentiles.
- **Two years of history** means any seasonality visual shows two Novembers. Say so in the report, not
  only in the README.

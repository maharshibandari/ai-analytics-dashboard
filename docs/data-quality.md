# Data quality ledger

Every cleaning decision in this project, what it costs, and what would change the decision. The
machine-readable version is `reports/tables/data_quality.csv`, produced by `sql/20_metrics.sql` →
`m_data_quality`; the counts below come from that table.

Delivered by the workbook: **1,067,371 lines** across two worksheets.
Kept after cleaning: **1,033,034 lines**.

| # | Issue | Lines | % of delivered | Money | Decision |
| --- | --- | ---: | ---: | ---: | --- |
| 1 | The two worksheets overlap for nine days | 22,523 | 2.11% | £377,488 | dropped (copy of the other sheet) |
| 2 | Exact duplicate lines | 11,814 | 1.11% | £54,780 | dropped |
| 3 | No customer id | 235,151 | 22.03% | £2,575,294 of sales | kept, `customer_key = 0` |
| 4 | Cancellation invoices (`C…`) on products | 17,915 | 1.68% | £716,463 | kept, `line_type = 'return'` |
| 5 | Non-product codes (postage, fees, vouchers, bad debt) | 5,794 | 0.54% | net -£71,880 | kept, `line_type = 'fee'` |
| 6 | Negative quantity outside a cancellation | 3,393 | 0.32% | 0 (569,314 units) | kept, `line_type = 'adjustment'` |
| 7 | Lines priced at zero | 2,572 | 0.24% | 0 (243,643 units) | kept, `line_type = 'free'` |
| 8 | Missing description | 4,275 | 0.40% | 0 | kept, most common non-null wins |

## 1 and 2. Duplicates

Two distinct problems, applied as two rules so the cost of each stays visible:

- **The overlap is a publishing mistake.** `Year 2009-2010` runs to 2010-12-09 and `Year 2010-2011`
  starts on 2010-12-01. Invoices from 536365 onwards appear in both, line for line. The fix is a
  targeted anti-join on the five identifying columns, restricted to the overlap window so it stays fast.
- **The 11,814 remaining duplicates are inside the data.** This is the one real assumption in the
  project: a genuine second scan of the same SKU, at the same price, on the same invoice and timestamp
  is indistinguishable from a duplicated row, and the dataset documentation does not say which it is.
  Collapsing them removes £54,780 of apparent value. If the retailer confirmed those were real repeat
  scans, the rule should be dropped and the revenue restored; nothing else in the analysis depends on it.

Both are logged in `reports/tables/dedup_log.csv` with row counts and signed value before and after.

## 3. Guest checkouts

22% of lines have no `Customer ID`. That is not a small tail: it is 13.1% of revenue, £2,575,294.
Dropping those rows would quietly remove an eighth of the business, so they are kept with
`customer_key = 0` and reported separately wherever a per-customer metric appears
(`revenue_anonymous_pct` in `m_kpi_overview`, the "Unknown (guest checkout)" row in `m_country_mix`).

## 4 and 5. What counts as a return

The dataset marks cancellations with a `C` prefix on the invoice number. Two things go wrong if every
`C` invoice is treated as a return:

1. **Refunded postage and fees get counted as returned goods.** There are 1,189 such lines worth
   £745,588, more than the entire value of returned merchandise. The return rate doubles to 7.4% and
   the biggest "returns problem" turns out to be postage.
2. **Non-product codes get mixed into product revenue.** `DOTCOM POSTAGE` alone is £309,844,
   `AMAZON FEE` is -£221,521, `Adjust bad debt` is -£147,614. Net, the non-product lines are -£71,880:
   postage and vouchers add revenue, fees and bad debt remove it.

The rule used here: non-product codes are classified first, so their refunds stay with their fees, and
`line_type = 'return'` means a product came back. Merchandise return rate is then 3.65%.

The non-product list is explicit in `sql/00_stage.sql`: `POST, D, M, B, BANK CHARGES, C2, PAD, DOT,
CRUK, S, AMAZONFEE`, plus `gift_0001%`, `TEST%`, `ADJUST%`. Descriptions are deliberately not used for
classification, because "Next Day Carriage" is a product code with a carriage description and a text
rule would wrongly exclude it.

## 6. Negative quantities that are not cancellations

3,393 lines carry a negative quantity on an invoice that is not a cancellation, at a price of zero.
They are stock write-offs: 569,314 units leaving the warehouse with no revenue attached. Kept as
`line_type = 'adjustment'` because "how much stock did we write off" is a real question, but they never
enter revenue.

## 7. Zero-price lines

2,572 lines at a price of zero, 243,643 units. Samples, giveaways, goodwill. Kept as
`line_type = 'free'`: excluded from revenue, available as a cost-of-goods question.

## 8. Missing descriptions

4,275 lines have no description (mostly the write-offs above). `dim_product` takes the most common
non-null description per stock code, so one bad row does not cost a SKU its name.

## What is deliberately not cleaned

- **No inflation adjustment, no currency conversion.** Two years of one currency, GBP.
- **The largest invoices are not capped.** A £168,470 order is real and stays in; the median is reported
  next to the mean so the skew is visible rather than hidden.
- **`A`-prefixed invoices are left in place.** They are adjustment invoices (`A506401`, `A516228`) that
  carry the bad-debt lines; the non-product rule catches their content, so no separate rule was needed.
- **No outlier removal on quantity.** Wholesale order sizes are the point of this business, not noise.

## Checks that keep this honest

`tests/test_contract.py` asserts the numbers in this document against the real download: 1,067,371
delivered lines, 525,461 + 541,910 per sheet, 22,523 overlap lines, 11,814 duplicates, the exact date
range, guest checkouts at 22.8% of cleaned lines. If the dataset is re-published with different
contents, those tests fail instead of the analysis quietly changing.

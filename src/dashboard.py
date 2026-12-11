"""Build reports/dashboard.html: one self-contained page with the KPI strip,
the charts and the small tables, and screenshot it if a browser is available.

Run:  python -m src.dashboard

The page embeds every image as a data URI, so it opens offline and can be
attached or screenshotted without a web server. `--screenshot` renders it to
reports/dashboard.png with headless Chrome when Chrome is installed.
"""

from __future__ import annotations

import argparse
import base64
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from src.config import FIGURES_DIR, REPORTS_DIR, TABLES_DIR


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(TABLES_DIR / f"{name}.csv")


def image(name: str) -> str:
    data = base64.b64encode((FIGURES_DIR / name).read_bytes()).decode()
    return f"data:image/png;base64,{data}"


def money(value: float, decimals: int = 0) -> str:
    return f"£{value:,.{decimals}f}"


CSS = """
:root { --navy:#1b3a57; --blue:#2f6690; --grey:#6b7280; --line:#e5e7eb; --rust:#b5440f; }
* { box-sizing: border-box; }
body { margin:0; padding:40px 44px 56px; background:#f7f8fa; color:#111827;
       font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
.wrap { max-width:1280px; margin:0 auto; }
header { border-bottom:3px solid var(--navy); padding-bottom:16px; margin-bottom:22px; }
h1 { font-size:27px; margin:0 0 6px; color:var(--navy); letter-spacing:-0.4px; }
.sub { color:var(--grey); font-size:13.5px; }
.kpis { display:grid; grid-template-columns:repeat(6,1fr); gap:14px; margin:24px 0 26px; }
.kpi { background:#fff; border:1px solid var(--line); border-top:3px solid var(--blue);
       border-radius:6px; padding:14px 15px 12px; }
.kpi .label { font-size:11px; text-transform:uppercase; letter-spacing:0.7px; color:var(--grey); }
.kpi .value { font-size:23px; font-weight:650; color:var(--navy); margin-top:6px; line-height:1.1; }
.kpi .note { font-size:11.5px; color:var(--grey); margin-top:5px; }
.kpi.alert { border-top-color:var(--rust); }
.kpi.alert .value { color:var(--rust); }
h2 { font-size:16px; color:var(--navy); margin:30px 0 4px; }
.lede { color:var(--grey); font-size:13px; margin:0 0 12px; max-width:900px; }
.card { background:#fff; border:1px solid var(--line); border-radius:6px; padding:10px; }
.card img { width:100%; display:block; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
table { border-collapse:collapse; width:100%; font-size:12.5px; background:#fff; }
th, td { text-align:left; padding:7px 9px; border-bottom:1px solid var(--line); }
th { color:var(--grey); font-weight:600; font-size:11px; text-transform:uppercase; letter-spacing:0.5px; }
td.num { text-align:right; font-variant-numeric:tabular-nums; }
footer { margin-top:34px; color:var(--grey); font-size:11.5px; border-top:1px solid var(--line); padding-top:14px; }
"""


def build_html() -> Path:
    kpi = load("kpi_overview").iloc[0]
    yoy = load("year_over_year").iloc[0]
    rfm = load("rfm_segments")
    at_risk = rfm.loc[rfm["segment"] == "At risk (high value)"].iloc[0]
    pareto = load("customer_pareto")
    top1 = pareto.loc[pareto["percentile"] == 1, "cumulative_share_pct"].iloc[0]
    country = load("country_mix").head(6)
    forecast = load("forecast_backtest")

    cards = [
        ("Merchandise revenue", money(kpi["gross_merchandise_revenue"]),
         f"{kpi['first_date'][:7]} to {kpi['last_date'][:7]}", ""),
        ("Sales invoices", f"{int(kpi['sales_orders']):,}",
         f"avg {money(kpi['average_order_value'])}", ""),
        ("Identified customers", f"{int(kpi['identified_customers']):,}",
         f"{kpi['revenue_anonymous_pct']:.1f}% of revenue is guest", ""),
        ("Return rate", f"{kpi['return_rate_pct']:.2f}%",
         f"{money(kpi['returns_value'])} returned", ""),
        ("Top 1% of customers", f"{top1:.1f}%",
         "of identified revenue", ""),
        ("Revenue at risk", money(at_risk["revenue"]),
         f"{int(at_risk['customers']):,} high-value accounts gone quiet", "alert"),
    ]
    kpi_html = "\n".join(
        f'<div class="kpi {cls}"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="note">{note}</div></div>'
        for label, value, note, cls in cards
    )

    country_rows = "\n".join(
        f"<tr><td>{row['country']}</td><td class='num'>{int(row['customers']):,}</td>"
        f"<td class='num'>{money(row['revenue'])}</td>"
        f"<td class='num'>{row['revenue_share_pct']:.1f}%</td>"
        f"<td class='num'>{money(row['average_order_value'])}</td></tr>"
        for _, row in country.iterrows()
    )
    forecast_rows = "\n".join(
        f"<tr><td>{row['month_id']}</td><td class='num'>{money(row['actual'])}</td>"
        f"<td class='num'>{money(row['seasonal_naive'])}</td>"
        f"<td class='num'>{money(row['trend_month_model'])}</td>"
        f"<td class='num'>{row['naive_error_pct']:.1f}%</td>"
        f"<td class='num'>{row['model_error_pct']:.1f}%</td></tr>"
        for _, row in forecast.iterrows()
    )

    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Online Retail II - revenue dashboard</title>
<style>{CSS}</style></head>
<body><div class="wrap">
<header>
  <h1>Online Retail II - revenue, retention and returns</h1>
  <div class="sub">UCI Online Retail II (CC BY 4.0) &middot; 1,067,371 workbook lines reduced to
  {int(kpi['staged_lines']):,} after cleaning &middot; {kpi['first_date']} to {kpi['last_date']}
  &middot; all values GBP, merchandise lines only unless stated</div>
</header>

<div class="kpis">{kpi_html}</div>

<h2>Revenue is seasonal, and growth is coming from bigger baskets</h2>
<p class="lede">January to November revenue moved from {money(yoy['revenue_2010'])} in 2010 to
{money(yoy['revenue_2011'])} in 2011 (+{yoy['revenue_growth_pct']:.1f}%) while invoices fell from
{int(yoy['orders_2010']):,} to {int(yoy['orders_2011']):,}. Average order value rose by
{money(yoy['aov_change'])}. December 2011 is nine days of trading and is flagged, not compared.</p>
<div class="card"><img alt="Monthly revenue" src="{image('fig1_monthly_revenue.png')}"></div>

<div class="grid2" style="margin-top:16px">
  <div class="card"><img alt="Customer concentration" src="{image('fig2_customer_concentration.png')}"></div>
  <div class="card"><img alt="RFM segments" src="{image('fig3_rfm_segments.png')}"></div>
</div>

<h2>Retention after the first month</h2>
<p class="lede">Each row is a cohort of customers by first purchase month. The tail of one-off buyers is
visible as the fast drop from M0 to M1; what remains is a stable core.</p>
<div class="card"><img alt="Cohort retention" src="{image('fig4_cohort_retention.png')}"></div>

<h2>Returns</h2>
<div class="card"><img alt="Returns" src="{image('fig5_returns.png')}"></div>

<div class="grid2" style="margin-top:16px">
  <div class="card"><img alt="Revenue by country" src="{image('fig6_geography.png')}"></div>
  <div class="card"><img alt="Order value distribution" src="{image('fig8_order_value.png')}"></div>
</div>

<h2>New versus returning revenue</h2>
<div class="card"><img alt="New versus returning" src="{image('fig7_new_vs_returning.png')}"></div>

<h2>Forecast baseline, scored out of sample</h2>
<p class="lede">Both methods fitted on December 2009 to June 2011 and scored on the five months after.
Seasonal naive (same month last year) averages {forecast['naive_error_pct'].mean():.1f}% MAPE; the
trend plus month-dummy regression averages {forecast['model_error_pct'].mean():.1f}%. The simpler method
wins, so the simpler method is what the repo reports.</p>
<div class="card"><img alt="Forecast backtest" src="{image('fig9_forecast_backtest.png')}"></div>
<table style="margin-top:12px">
<tr><th>Month</th><th>Actual</th><th>Seasonal naive</th><th>Trend + month</th>
<th>Naive error</th><th>Model error</th></tr>
{forecast_rows}
</table>

<h2>Geography, top six</h2>
<table>
<tr><th>Country</th><th>Customers</th><th>Revenue</th><th>Share</th><th>Avg order</th></tr>
{country_rows}
</table>

<footer>
Generated by <code>python -m src.dashboard</code> from the DuckDB pipeline in this repository.
Charts: matplotlib. SQL: DuckDB. A Power BI rebuild of the same model is specified in
<code>docs/powerbi-rebuild.md</code>. Guest checkouts have no customer id in the source data and cannot be
attributed to a customer.
</footer>
</div></body></html>"""

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / "dashboard.html"
    path.write_text(html)
    print(f"[dashboard] wrote {path} ({path.stat().st_size / 1024:.0f} KB)")
    return path


def screenshot(html_path: Path) -> Path | None:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if chrome is None:
        print("[dashboard] no Chrome found, skipping the screenshot")
        return None
    out = REPORTS_DIR / "dashboard.png"
    subprocess.run(
        [
            chrome, "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
            "--window-size=1400,5650", "--virtual-time-budget=4000",
            f"--screenshot={out}", html_path.as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    print(f"[dashboard] wrote {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", action="store_true", help="render the page with headless Chrome")
    args = parser.parse_args()
    path = build_html()
    if args.screenshot:
        screenshot(path)


if __name__ == "__main__":
    main()

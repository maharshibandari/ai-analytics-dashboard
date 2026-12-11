"""Every chart in reports/figures, built from the exported metric tables.

Run:  python -m src.charts      (after python -m src.build)

Nothing here talks to the database. The charts read the same CSVs that are
committed in reports/tables, so any figure can be rebuilt from the data.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from src.config import TABLES_DIR
from src.style import (
    AMBER,
    BLUE,
    GREY,
    LIGHT_BLUE,
    MID_BLUE,
    NAVY,
    RUST,
    save,
    thousands,
    tidy,
)

SOURCE_NOTE = "Source: UCI Online Retail II (CC BY 4.0), Dec 2009 - Dec 2011. Merchandise lines only."


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(TABLES_DIR / f"{name}.csv")


def monthly_revenue() -> None:
    df = load("monthly_revenue")
    fig, ax = plt.subplots(figsize=(11.5, 5.2))
    colours = [RUST if partial else NAVY for partial in df["is_partial_month"]]
    bars = ax.bar(df["month_id"], df["gross_revenue"], color=colours, width=0.72, zorder=3)
    for bar, partial in zip(bars, df["is_partial_month"]):
        if partial:
            bar.set_hatch("///")
            bar.set_edgecolor("white")
    ax.plot(df["month_id"], df["net_revenue"], color=AMBER, linewidth=1.8,
            marker="o", markersize=3.5, zorder=4, label="Net revenue (after returns)")

    top = df["gross_revenue"].max()
    ax.set_ylim(0, top * 1.22)
    ax.text(0.015, 0.90,
            "Hatched bar: December 2011 is nine days of trading, not a collapse in demand",
            transform=ax.transAxes, fontsize=8.2, color=RUST, ha="left", va="top")

    ax.set_title("Monthly revenue, with a November peak that repeats")
    ax.set_ylabel("Merchandise revenue")
    ax.yaxis.set_major_formatter(lambda y, _: thousands(y))
    ax.set_xticks(range(0, len(df), 2))
    ax.set_xticklabels(df["month_id"].iloc[::2], rotation=45, ha="right")
    ax.legend(loc="upper left")
    tidy(ax)
    save(fig, "fig1_monthly_revenue.png", SOURCE_NOTE)


def concentration() -> None:
    df = load("customer_pareto")
    fig, ax = plt.subplots(figsize=(7.6, 5.0))
    ax.plot(df["percentile"], df["cumulative_share_pct"], color=NAVY, linewidth=2.4, zorder=3)
    ax.fill_between(df["percentile"], 0, df["cumulative_share_pct"], color=LIGHT_BLUE, alpha=0.35, zorder=2)
    ax.plot([0, 100], [0, 100], color=GREY, linestyle="--", linewidth=1, zorder=1)
    ax.text(58, 52, "if revenue were spread evenly", fontsize=8, color=GREY, rotation=24)

    for mark in (1, 5, 10, 20):
        share = df.loc[df["percentile"] == mark, "cumulative_share_pct"].iloc[0]
        ax.plot([mark], [share], marker="o", color=RUST, markersize=6, zorder=4)
        ax.annotate(f"top {mark}% = {share:.0f}%", xy=(mark, share), xytext=(12, -3),
                    textcoords="offset points", fontsize=8.5, color=RUST, fontweight="bold")

    ax.set_title("Revenue concentration across identified customers")
    ax.set_xlabel("Customers, ranked by spend (%)")
    ax.set_ylabel("Cumulative share of revenue (%)")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 101)
    tidy(ax, "both")
    save(fig, "fig2_customer_concentration.png",
         SOURCE_NOTE + " Guest checkouts (no customer id) are excluded from the ranking.")


def rfm() -> None:
    df = load("rfm_segments").sort_values("revenue")
    fig, ax = plt.subplots(figsize=(9.8, 4.6))
    colours = [RUST if "risk" in s else NAVY for s in df["segment"]]
    bars = ax.barh(df["segment"], df["revenue"], color=colours, height=0.66, zorder=3)
    for bar, (_, row) in zip(bars, df.iterrows()):
        ax.text(bar.get_width() + df["revenue"].max() * 0.012, bar.get_y() + bar.get_height() / 2,
                f"{thousands(row['revenue'])}  ({row['revenue_share_pct']:.1f}% of revenue, "
                f"{row['customers']:,} customers)",
                va="center", fontsize=8.4, color=GREY)
    ax.set_title("RFM segments: where the revenue sits, and how much is going quiet")
    ax.set_xlabel("Revenue")
    ax.xaxis.set_major_formatter(lambda y, _: thousands(y))
    ax.set_xlim(0, df["revenue"].max() * 1.42)
    tidy(ax, "x")
    save(fig, "fig3_rfm_segments.png", SOURCE_NOTE + " Recency measured from 2011-12-09.")


def cohorts() -> None:
    df = load("cohort_retention")
    pivot = df.pivot(index="cohort_month", columns="month_index", values="retention_pct")
    pivot = pivot.loc[:, [c for c in pivot.columns if c <= 11]]
    fig, ax = plt.subplots(figsize=(10.4, 6.0))
    data = pivot.values.astype(float)
    im = ax.imshow(data, cmap="Blues", aspect="auto", vmin=0, vmax=100)
    ax.set_xticks(range(pivot.shape[1]))
    ax.set_xticklabels([f"M{c}" for c in pivot.columns])
    ax.set_yticks(range(pivot.shape[0]))
    ax.set_yticklabels(pivot.index, fontsize=8)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            value = data[i, j]
            if pd.notna(value):
                ax.text(j, i, f"{value:.0f}", ha="center", va="center", fontsize=7.4,
                        color="white" if value > 55 else NAVY)
    ax.set_title("Monthly retention by first-purchase cohort (% of the cohort still buying)")
    ax.set_xlabel("Months since first purchase")
    ax.set_ylabel("Cohort")
    ax.grid(False)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.015, label="Retention (%)")
    save(fig, "fig4_cohort_retention.png",
         SOURCE_NOTE + " Recent cohorts have fewer observable months, so the heatmap is ragged by design.")


def returns() -> None:
    by_month = load("returns_by_month")
    by_product = load("returns_by_product").head(10).iloc[::-1]
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.4, 5.2),
        gridspec_kw={"width_ratios": [1.0, 1], "wspace": 0.55},
    )

    ax1.plot(by_month["month_id"], by_month["return_rate_pct"], color=RUST, linewidth=2,
             marker="o", markersize=3.5)
    ax1.axhline(by_month["return_rate_pct"].mean(), color=GREY, linestyle="--", linewidth=1)
    ax1.text(0.3, by_month["return_rate_pct"].mean() + 0.7,
             f"average {by_month['return_rate_pct'].mean():.1f}%", fontsize=8, color=GREY)
    spike = by_month.loc[by_month["return_rate_pct"].idxmax()]
    ax1.annotate(f"{spike['month_id']}: {spike['return_rate_pct']:.1f}%",
                 xy=(spike["month_id"], spike["return_rate_pct"]), xytext=(-14, 6),
                 textcoords="offset points", fontsize=8.5, color=RUST, ha="right", fontweight="bold")
    ax1.set_ylim(0, by_month["return_rate_pct"].max() * 1.18)
    ax1.set_title("Return rate by month")
    ax1.set_ylabel("Returned value as % of sales")
    ax1.set_xticks(range(0, len(by_month), 3))
    ax1.set_xticklabels(by_month["month_id"].iloc[::3], rotation=45, ha="right")
    tidy(ax1)

    labels = [str(d)[:20] for d in by_product["description"].fillna("(no description)")]
    ax2.barh(labels, by_product["return_rate_pct"], color=RUST, height=0.62, zorder=3)
    for y, (_, row) in enumerate(by_product.iterrows()):
        ax2.text(row["return_rate_pct"] + 1.5, y, f"{row['return_rate_pct']:.0f}%  "
                 f"({row['returned_units']:,.0f} of {row['sold_units']:,.0f} units)",
                 va="center", fontsize=7.8, color=GREY)
    ax2.set_title("Products with the highest return rate")
    ax2.set_xlabel("% of units returned")
    ax2.set_xlim(0, 168)
    ax2.tick_params(axis="y", labelsize=8)
    tidy(ax2, "x")
    save(fig, "fig5_returns.png", SOURCE_NOTE + " Products with at least 500 units sold.")


def geography() -> None:
    full = load("country_mix")
    uk = full.loc[full["country"] == "United Kingdom"].iloc[0]
    # The UK is 73% of revenue. Leaving it in squashes every other market into
    # nothing, so it comes out of the chart and into the caption.
    df = full[full["country"] != "United Kingdom"].head(9)
    fig, ax = plt.subplots(figsize=(9.8, 4.8))
    colours = [BLUE if c.startswith("Unknown") else MID_BLUE for c in df["country"]]
    bars = ax.barh(df["country"][::-1], df["revenue"][::-1], color=colours[::-1],
                   height=0.66, zorder=3)
    for bar, (_, row) in zip(bars, df.iloc[::-1].iterrows()):
        who = "no customer id" if row["country"].startswith("Unknown") else f"{int(row['customers']):,} customers"
        ax.text(bar.get_width() + df["revenue"].max() * 0.02, bar.get_y() + bar.get_height() / 2,
                f"{thousands(row['revenue'])}  ({row['revenue_share_pct']:.1f}%, {who})",
                va="center", fontsize=8.2, color=GREY)
    ax.set_title("Revenue by country, the UK excluded so the rest is legible")
    ax.set_xlabel("Merchandise revenue")
    ax.xaxis.set_major_formatter(lambda y, _: thousands(y))
    ax.set_xlim(0, df["revenue"].max() * 1.62)
    ax.text(0.985, 0.06,
            f"United Kingdom: {uk['revenue_share_pct']:.1f}% of revenue "
            f"({thousands(uk['revenue'])}, {int(uk['customers']):,} customers) - omitted here",
            transform=ax.transAxes, ha="right", fontsize=8.4, color=NAVY, fontweight="bold")
    tidy(ax, "x")
    save(fig, "fig6_geography.png",
         SOURCE_NOTE + " Three customers carry the whole Irish market; one carries most of the Dutch.")


def new_vs_returning() -> None:
    df = load("new_vs_returning")
    fig, ax = plt.subplots(figsize=(11.5, 5.0))
    ax.bar(df["month_id"], df["returning_customer_revenue"], color=NAVY, width=0.72,
           label="Existing customers", zorder=3)
    ax.bar(df["month_id"], df["new_customer_revenue"], bottom=df["returning_customer_revenue"],
           color=AMBER, width=0.72, label="Customers acquired that month", zorder=3)
    ax.set_title("Where each month's revenue came from")
    ax.set_ylabel("Merchandise revenue")
    ax.yaxis.set_major_formatter(lambda y, _: thousands(y))
    ax.set_xticks(range(0, len(df), 2))
    ax.set_xticklabels(df["month_id"].iloc[::2], rotation=45, ha="right")
    ax.legend(loc="upper left")
    tidy(ax)
    save(fig, "fig7_new_vs_returning.png", SOURCE_NOTE)


def order_values() -> None:
    df = load("order_value_buckets")
    summary = load("order_value_summary").iloc[0]
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    bars = ax.bar(df["bucket"], df["revenue_share_pct"], color=[LIGHT_BLUE] * 4 + [BLUE, NAVY],
                  width=0.66, zorder=3)
    for bar, (_, row) in zip(bars, df.iterrows()):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.7,
                f"{row['revenue_share_pct']:.1f}%", ha="center", fontsize=8.6, color=NAVY, fontweight="bold")
        ax.text(bar.get_x() + bar.get_width() / 2, 1.2, f"{row['orders']:,}\norders", ha="center",
                fontsize=7.4, color="white")
    ax.set_title("Order value distribution: the tail does the work")
    ax.set_xlabel("Order value")
    ax.set_ylabel("Share of revenue (%)")
    ax.set_ylim(0, df["revenue_share_pct"].max() * 1.22)
    tidy(ax)
    ax.text(0.5, 0.88, f"median order {thousands(summary['median_order_value'])}    "
                       f"mean {thousands(summary['mean_order_value'])}    "
                       f"largest {thousands(summary['max_order_value'])}",
            transform=ax.transAxes, ha="center", fontsize=8.6, color=GREY)
    save(fig, "fig8_order_value.png", SOURCE_NOTE)


def main() -> None:
    monthly_revenue()
    concentration()
    rfm()
    cohorts()
    returns()
    geography()
    new_vs_returning()
    order_values()


if __name__ == "__main__":
    main()

"""A forecast baseline for monthly revenue, with the error measured out of sample.

Run:  python -m src.forecast

Two methods, both simple on purpose:

  1. seasonal naive      - next month equals the same month a year earlier
  2. trend + month model - least squares on a linear trend plus month dummies

They are fitted on December 2009 - June 2011 and scored on the five months that
follow. The last month in the data (December 2011) is dropped from the series
because it is nine days of trading, not a month; including it would make the
error look better than the model is.

This is the only model in the repository. It is a baseline, and the point of
the file is the measured error, not the forecast.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import TABLES_DIR
from src.style import AMBER, BLUE, GREY, NAVY, RUST, save, thousands, tidy

HOLDOUT_MONTHS = 5


def monthly_series() -> pd.DataFrame:
    df = pd.read_csv(TABLES_DIR / "monthly_revenue.csv")
    df = df[~df["is_partial_month"]].copy()
    df["period"] = pd.PeriodIndex(df["month_id"], freq="M")
    return df.sort_values("period").reset_index(drop=True)


def trend_month_design(periods: pd.PeriodIndex) -> np.ndarray:
    t = np.arange(len(periods), dtype=float)
    months = periods.month.to_numpy()
    dummies = np.column_stack([(months == m).astype(float) for m in range(2, 13)])
    return np.column_stack([np.ones(len(periods)), t, dummies])


def fit_predict_trend_month(train: pd.DataFrame, horizon: int) -> np.ndarray:
    design = trend_month_design(pd.PeriodIndex(train["month_id"], freq="M"))
    coef, *_ = np.linalg.lstsq(design, train["gross_revenue"].to_numpy(), rcond=None)
    future = pd.period_range(train["period"].iloc[-1] + 1, periods=horizon, freq="M")
    future_design = trend_month_design(future)
    future_design[:, 1] = np.arange(len(train), len(train) + horizon, dtype=float)
    return future_design @ coef


def mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.mean(np.abs((actual - predicted) / actual)) * 100)


def backtest() -> pd.DataFrame:
    df = monthly_series()
    train = df.iloc[:-HOLDOUT_MONTHS]
    test = df.iloc[-HOLDOUT_MONTHS:]

    trend_pred = fit_predict_trend_month(train, HOLDOUT_MONTHS)
    # Seasonal naive needs the same month one year earlier, which exists for
    # every holdout month because the series covers 24 months.
    naive_pred = np.array(
        [df.loc[df["period"] == p - 12, "gross_revenue"].iloc[0] for p in test["period"]]
    )

    result = pd.DataFrame(
        {
            "month_id": test["month_id"].to_numpy(),
            "actual": test["gross_revenue"].to_numpy(),
            "seasonal_naive": naive_pred.round(2),
            "trend_month_model": trend_pred.round(2),
        }
    )
    result["naive_error_pct"] = (
        (result["actual"] - result["seasonal_naive"]).abs() / result["actual"] * 100
    ).round(2)
    result["model_error_pct"] = (
        (result["actual"] - result["trend_month_model"]).abs() / result["actual"] * 100
    ).round(2)
    result.to_csv(TABLES_DIR / "forecast_backtest.csv", index=False)
    return result


def chart(result: pd.DataFrame, train: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(10.4, 4.8))
    ax.plot(train["month_id"], train["gross_revenue"], color=GREY, linewidth=1.6, label="Training data")
    ax.plot(result["month_id"], result["actual"], color=NAVY, linewidth=2.4, marker="o",
            markersize=5, label="Actual (held out)")
    ax.plot(result["month_id"], result["trend_month_model"], color=BLUE, linewidth=2,
            linestyle="--", marker="s", markersize=4, label="Trend + month model")
    ax.plot(result["month_id"], result["seasonal_naive"], color=AMBER, linewidth=1.6,
            linestyle=":", marker="^", markersize=4, label="Seasonal naive")

    naive_mape = result["naive_error_pct"].mean()
    model_mape = result["model_error_pct"].mean()
    ax.set_title("Backtest: five months held out, both baselines scored")
    ax.set_ylabel("Merchandise revenue")
    ax.yaxis.set_major_formatter(lambda y, _: thousands(y))
    ax.set_xticks(range(0, len(train) + len(result), 3))
    labels = list(train["month_id"]) + list(result["month_id"])
    ax.set_xticklabels(labels[::3], rotation=45, ha="right")
    ax.legend(loc="upper left")
    ax.text(0.99, 0.12,
            f"MAPE over the holdout:  seasonal naive {naive_mape:.1f}%   "
            f"trend + month model {model_mape:.1f}%",
            transform=ax.transAxes, ha="right", fontsize=8.6, color=RUST)
    tidy(ax)
    save(fig, "fig9_forecast_backtest.png",
         "Fitted Dec 2009 - Jun 2011, scored Jul - Nov 2011. December 2011 excluded (nine days of trading).")


def main() -> None:
    df = monthly_series()
    result = backtest()
    chart(result, df.iloc[:-HOLDOUT_MONTHS])
    print(result.to_string(index=False))
    print(f"[forecast] seasonal naive MAPE     {result['naive_error_pct'].mean():.2f}%")
    print(f"[forecast] trend + month MAPE      {result['model_error_pct'].mean():.2f}%")


if __name__ == "__main__":
    main()

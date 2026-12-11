"""One place for the chart look: colours, fonts, and the save helper."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

from src.config import FIGURES_DIR  # noqa: E402

NAVY = "#1b3a57"
BLUE = "#2f6690"
MID_BLUE = "#5a8fb5"
LIGHT_BLUE = "#a8c6dd"
RUST = "#b5440f"
AMBER = "#c98b1b"
GREY = "#6b7280"
LIGHT_GREY = "#e5e7eb"
GREEN = "#2f7a4f"

PALETTE = [NAVY, BLUE, MID_BLUE, LIGHT_BLUE, GREY, AMBER, RUST, GREEN]

plt.rcParams.update(
    {
        "figure.dpi": 160,
        "savefig.dpi": 160,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 12.5,
        "axes.titleweight": "bold",
        "axes.titlecolor": NAVY,
        "axes.labelsize": 9.5,
        "axes.labelcolor": GREY,
        "axes.edgecolor": LIGHT_GREY,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": LIGHT_GREY,
        "grid.linewidth": 0.8,
        "xtick.color": GREY,
        "ytick.color": GREY,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.frameon": False,
        "legend.fontsize": 8.5,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
)


def tidy(ax, grid_axis: str = "y") -> None:
    """Drop the top and right spines and keep the grid on one axis only."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis=grid_axis, linestyle="-", linewidth=0.8, color=LIGHT_GREY)
    if grid_axis == "y":
        ax.grid(axis="x", visible=False)
    else:
        ax.grid(axis="y", visible=False)


def thousands(value: float) -> str:
    """1.2M / 840k / 920 for axis ticks and annotations."""
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if abs(value) >= 1_000:
        return f"{value / 1_000:.0f}k"
    return f"{value:.0f}"


def save(fig, name: str, note: str | None = None):
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    if note:
        fig.text(0.005, -0.035, note, fontsize=7.2, color=GREY, ha="left", va="top")
    path = FIGURES_DIR / name
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[charts] wrote {path}")
    return path

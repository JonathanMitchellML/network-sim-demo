"""Plot generation for demo outputs."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd


def plot_latency_summary(summary: pd.DataFrame, output_path: Path) -> None:
    """Create a mean/p95 latency bar chart."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    labels = [f"{row.scenario}\n{row.policy}" for row in summary.itertuples()]
    x_positions = range(len(labels))

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar(
        [position - 0.18 for position in x_positions],
        summary["mean_latency_ms"],
        width=0.36,
        label="Mean latency",
        color="#2f6f9f",
    )
    ax.bar(
        [position + 0.18 for position in x_positions],
        summary["p95_latency_ms"],
        width=0.36,
        label="P95 latency",
        color="#d9822b",
    )
    ax.set_ylabel("Latency (ms)")
    ax.set_title("Delivered Message Latency")
    ax.set_xticks(list(x_positions), labels)
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)


def plot_delivery_summary(summary: pd.DataFrame, output_path: Path) -> None:
    """Create a delivered-vs-dropped stacked bar chart."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    labels = [f"{row.scenario}\n{row.policy}" for row in summary.itertuples()]
    x_positions = range(len(labels))

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar(x_positions, summary["delivered"], label="Delivered", color="#3b7d3a")
    ax.bar(
        x_positions,
        summary["dropped"],
        bottom=summary["delivered"],
        label="Dropped",
        color="#b94a48",
    )
    ax.set_ylabel("Messages")
    ax.set_title("Message Delivery Outcomes")
    ax.set_xticks(list(x_positions), labels)
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)

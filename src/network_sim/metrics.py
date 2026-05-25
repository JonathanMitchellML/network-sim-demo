"""Metric aggregation helpers for simulation results."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from network_sim.simulation import Message


def _latency_series(messages: list[Message]) -> pd.Series:
    latencies = [message.latency_ms for message in messages if message.latency_ms is not None]
    return pd.Series(latencies, dtype="float64")


def calculate_latency_stats(messages: Iterable[Message]) -> dict[str, float]:
    message_list = list(messages)
    latencies = _latency_series(message_list)
    if latencies.empty:
        return {"mean_latency_ms": 0.0, "p95_latency_ms": 0.0}
    return {
        "mean_latency_ms": round(float(latencies.mean()), 2),
        "p95_latency_ms": round(float(latencies.quantile(0.95)), 2),
    }


def calculate_drop_rate(messages: Iterable[Message]) -> float:
    message_list = list(messages)
    if not message_list:
        return 0.0
    dropped = sum(1 for message in message_list if message.dropped)
    return round((dropped / len(message_list)) * 100.0, 2)


def summarize_messages(messages: Iterable[Message]) -> pd.DataFrame:
    """Summarize messages by policy and scenario."""

    message_list = list(messages)
    rows = []
    groups: dict[tuple[str, str], list[Message]] = {}
    for message in message_list:
        groups.setdefault((message.policy, message.scenario), []).append(message)

    for (policy, scenario), group in sorted(groups.items(), key=lambda item: item[0]):
        delivered = [message for message in group if message.delivered_time is not None]
        dropped = [message for message in group if message.dropped]
        latency_stats = calculate_latency_stats(delivered)
        rows.append(
            {
                "policy": policy,
                "scenario": scenario,
                "generated": len(group),
                "delivered": len(delivered),
                "dropped": len(dropped),
                "drop_rate_percent": calculate_drop_rate(group),
                "mean_latency_ms": latency_stats["mean_latency_ms"],
                "p95_latency_ms": latency_stats["p95_latency_ms"],
            }
        )

    return pd.DataFrame(
        rows,
        columns=[
            "policy",
            "scenario",
            "generated",
            "delivered",
            "dropped",
            "drop_rate_percent",
            "mean_latency_ms",
            "p95_latency_ms",
        ],
    )


def calculate_throughput_over_time(
    messages: Iterable[Message],
    bin_size: int = 100,
) -> pd.DataFrame:
    """Count delivered messages in fixed simulated-time bins."""

    rows = []
    for message in messages:
        if message.delivered_time is None:
            continue
        bin_start = int(message.delivered_time // bin_size) * bin_size
        rows.append(
            {
                "policy": message.policy,
                "scenario": message.scenario,
                "bin_start": bin_start,
                "delivered": 1,
            }
        )

    if not rows:
        return pd.DataFrame(columns=["policy", "scenario", "bin_start", "delivered"])

    return (
        pd.DataFrame(rows)
        .groupby(["policy", "scenario", "bin_start"], as_index=False)["delivered"]
        .sum()
        .sort_values(["scenario", "policy", "bin_start"])
    )

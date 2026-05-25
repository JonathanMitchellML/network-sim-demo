"""Command-line entry point for the PuLP link-upgrade optimization demo."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from network_sim.metrics import summarize_messages
from network_sim.optimization import (
    apply_link_upgrades,
    build_upgrade_candidates,
    solve_link_upgrade_plan,
)
from network_sim.plotting import plot_optimization_before_after
from network_sim.simulation import NetworkSimulation
from network_sim.topology import build_demo_topology


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the PuLP link-upgrade optimization demo.")
    parser.add_argument("--budget", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--until", type=float, default=3000.0)
    return parser.parse_args()


def _run_labeled_failure_simulation(
    graph,
    label: str,
    seed: int,
    until: float,
):
    simulation = NetworkSimulation(
        graph=graph.copy(),
        policy="adaptive",
        scenario="failure",
        seed=seed,
    )
    messages = simulation.run(until=until)
    for message in messages:
        message.scenario = label
    return messages


def _add_plan_metadata(upgrade_plan: pd.DataFrame, metadata: dict) -> pd.DataFrame:
    plan = upgrade_plan.copy()
    for key, value in metadata.items():
        plan[key] = value
    return plan


def _add_summary_metadata(summary: pd.DataFrame, metadata: dict) -> pd.DataFrame:
    enriched = summary.copy()
    enriched["upgrade_budget"] = metadata["budget"]
    enriched["selected_upgrade_count"] = metadata["selected_count"]
    enriched["total_upgrade_cost"] = metadata["total_cost"]
    enriched["total_estimated_benefit"] = metadata["total_estimated_benefit"]
    return enriched


def run_optimization_demo(
    seed: int = 42,
    budget: int = 10,
    output_dir: Path = Path("outputs"),
    until: float = 3000.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the upgrade-selection workflow and write optimization artifacts."""

    output_dir.mkdir(parents=True, exist_ok=True)

    base_graph = build_demo_topology(seed=seed)
    baseline_messages = _run_labeled_failure_simulation(
        base_graph,
        label="before_upgrade",
        seed=seed,
        until=until,
    )

    candidates = build_upgrade_candidates(base_graph)
    upgrade_plan, metadata = solve_link_upgrade_plan(candidates, budget=budget)
    upgraded_graph = apply_link_upgrades(base_graph, upgrade_plan)
    upgraded_messages = _run_labeled_failure_simulation(
        upgraded_graph,
        label="after_upgrade",
        seed=seed,
        until=until,
    )

    summary = summarize_messages([*baseline_messages, *upgraded_messages])
    summary["sort_order"] = summary["scenario"].map(
        {"before_upgrade": 0, "after_upgrade": 1}
    )
    summary = summary.sort_values("sort_order").drop(columns=["sort_order"]).reset_index(drop=True)
    summary = _add_summary_metadata(summary, metadata)

    plan_output = _add_plan_metadata(upgrade_plan, metadata)
    plan_output.to_csv(output_dir / "upgrade_plan.csv", index=False)
    summary.to_csv(output_dir / "optimization_summary.csv", index=False)
    plot_optimization_before_after(summary, output_dir / "optimization_before_after_plot.png")

    return plan_output, summary


def main() -> None:
    args = parse_args()
    upgrade_plan, summary = run_optimization_demo(
        seed=args.seed,
        budget=args.budget,
        output_dir=args.output_dir,
        until=args.until,
    )

    print("Selected link upgrades:")
    if upgrade_plan.empty:
        print("No links selected.")
    else:
        print(
            upgrade_plan[
                ["link_id", "upgrade_cost", "estimated_benefit", "criticality_score"]
            ].to_string(index=False)
        )

    print("\nBefore/after adaptive failure scenario:")
    print(
        summary[
            [
                "scenario",
                "delivered",
                "dropped",
                "drop_rate_percent",
                "mean_latency_ms",
                "p95_latency_ms",
            ]
        ].to_string(index=False)
    )
    print(f"\nWrote optimization outputs to {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()

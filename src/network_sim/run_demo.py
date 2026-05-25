"""Command-line entry point for the communications network simulation demo."""

from __future__ import annotations

import argparse
from pathlib import Path

from network_sim.metrics import calculate_throughput_over_time, summarize_messages
from network_sim.plotting import plot_delivery_summary, plot_latency_summary
from network_sim.simulation import Policy, Scenario, run_simulation

POLICIES: tuple[Policy, ...] = ("static", "adaptive")
SCENARIOS: tuple[Scenario, ...] = ("normal", "failure")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the network simulation demo.")
    parser.add_argument("--scenario", choices=["all", *SCENARIOS], default="all")
    parser.add_argument("--policy", choices=["all", *POLICIES], default="all")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--until", type=float, default=3000.0)
    return parser.parse_args()


def selected_values(selection: str, defaults: tuple[str, ...]) -> tuple[str, ...]:
    if selection == "all":
        return defaults
    return (selection,)


def run_suite(
    scenarios: tuple[Scenario, ...] = SCENARIOS,
    policies: tuple[Policy, ...] = POLICIES,
    seed: int = 42,
    output_dir: Path = Path("outputs"),
    until: float = 3000.0,
) -> tuple[object, object]:
    """Run selected scenarios and policies, then write summary artifacts."""

    output_dir.mkdir(parents=True, exist_ok=True)
    all_messages = []
    for scenario in scenarios:
        for policy in policies:
            all_messages.extend(
                run_simulation(policy=policy, scenario=scenario, seed=seed, until=until)
            )

    summary = summarize_messages(all_messages).sort_values(["scenario", "policy"])
    throughput = calculate_throughput_over_time(all_messages)

    summary.to_csv(output_dir / "summary.csv", index=False)
    throughput.to_csv(output_dir / "throughput.csv", index=False)
    plot_latency_summary(summary, output_dir / "latency_plot.png")
    plot_delivery_summary(summary, output_dir / "delivery_plot.png")

    if set(scenarios) == set(SCENARIOS) and set(policies) == set(POLICIES):
        validate_failure_story(summary)

    return summary, throughput


def validate_failure_story(summary) -> None:
    """Ensure the failure scenario visibly demonstrates adaptive recovery."""

    failure = summary[summary["scenario"] == "failure"].set_index("policy")
    if not {"static", "adaptive"}.issubset(failure.index):
        return

    adaptive = failure.loc["adaptive"]
    static = failure.loc["static"]
    adaptive_better = (
        adaptive["drop_rate_percent"] < static["drop_rate_percent"]
        or adaptive["p95_latency_ms"] < static["p95_latency_ms"]
    )
    if not adaptive_better:
        raise RuntimeError(
            "Failure scenario did not meet acceptance criterion: adaptive routing "
            "must have a lower drop rate and/or lower p95 latency than static routing."
        )


def main() -> None:
    args = parse_args()
    scenarios = selected_values(args.scenario, SCENARIOS)
    policies = selected_values(args.policy, POLICIES)
    summary, _throughput = run_suite(
        scenarios=scenarios,
        policies=policies,
        seed=args.seed,
        output_dir=args.output_dir,
        until=args.until,
    )
    print(summary.to_string(index=False))
    print(f"\nWrote outputs to {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()

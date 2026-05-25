from pathlib import Path

from network_sim.optimization import (
    apply_link_upgrades,
    build_upgrade_candidates,
    solve_link_upgrade_plan,
)
from network_sim.run_optimization_demo import run_optimization_demo
from network_sim.topology import build_demo_topology


def test_candidate_links_receive_cost_and_benefit_scores():
    graph = build_demo_topology(seed=42)
    candidates = build_upgrade_candidates(graph)

    assert {"upgrade_cost", "estimated_benefit", "criticality_score"}.issubset(candidates.columns)
    assert candidates["upgrade_cost"].ge(1).all()
    assert candidates["estimated_benefit"].gt(0).any()
    assert candidates["criticality_score"].gt(0).any()


def test_optimizer_respects_budget():
    graph = build_demo_topology(seed=42)
    candidates = build_upgrade_candidates(graph)

    selected, metadata = solve_link_upgrade_plan(candidates, budget=3)

    assert metadata["solver_status"] == "Optimal"
    assert metadata["total_cost"] <= 3
    assert selected["upgrade_cost"].sum() <= 3


def test_optimizer_selects_at_least_one_link_when_budget_allows():
    graph = build_demo_topology(seed=42)
    candidates = build_upgrade_candidates(graph)

    selected, metadata = solve_link_upgrade_plan(candidates, budget=1)

    assert metadata["selected_count"] >= 1
    assert not selected.empty


def test_applying_upgrades_copies_graph_and_changes_expected_attributes():
    graph = build_demo_topology(seed=42)
    candidates = build_upgrade_candidates(graph)
    selected, _metadata = solve_link_upgrade_plan(candidates, budget=1)
    first = selected.iloc[0]
    original = graph.edges[first.u, first.v].copy()

    upgraded = apply_link_upgrades(graph, selected.head(1))
    changed = upgraded.edges[first.u, first.v]

    assert upgraded is not graph
    assert graph.edges[first.u, first.v] == original
    assert changed["failure_probability"] == round(original["failure_probability"] * 0.5, 4)
    assert changed["latency_ms"] == round(original["latency_ms"] * 0.8, 2)
    assert changed["capacity"] == original["capacity"] + 1
    assert changed["upgraded"] is True


def test_optimization_demo_returns_before_after_summary(tmp_path: Path):
    upgrade_plan, summary = run_optimization_demo(seed=42, budget=10, output_dir=tmp_path)

    assert not upgrade_plan.empty
    assert set(summary["scenario"]) == {"before_upgrade", "after_upgrade"}
    assert (tmp_path / "upgrade_plan.csv").exists()
    assert (tmp_path / "optimization_summary.csv").exists()
    assert (tmp_path / "optimization_before_after_plot.png").exists()

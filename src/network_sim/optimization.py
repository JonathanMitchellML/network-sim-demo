"""PuLP-based link upgrade selection for the demo network."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from math import ceil

import networkx as nx
import pandas as pd
import pulp
from pulp.apis import coin_api

from network_sim.routing import shortest_latency_path
from network_sim.topology import CRITICAL_FAILURE_LINK, edge_nodes

FAILURE_PROBABILITY_MULTIPLIER = 0.5
LATENCY_MULTIPLIER = 0.8
CAPACITY_INCREMENT = 1


def _edge_key(u: str, v: str) -> tuple[str, str]:
    return tuple(sorted((u, v)))


def _edge_id(u: str, v: str) -> str:
    a, b = _edge_key(u, v)
    return f"{a}--{b}"


def _count_edges_on_paths(graph: nx.Graph, sources: Iterable[str], target: str) -> Counter:
    counts: Counter = Counter()
    for source in sources:
        try:
            path = shortest_latency_path(graph, source, target)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            continue

        for u, v in zip(path, path[1:]):
            counts[_edge_key(u, v)] += 1
    return counts


def calculate_criticality_scores(graph: nx.Graph, target: str = "command_center") -> Counter:
    """Estimate link criticality from initial and fallback shortest paths."""

    sources = edge_nodes(graph)
    criticality = _count_edges_on_paths(graph, sources, target)

    fallback_graph = graph.copy()
    if fallback_graph.has_edge(*CRITICAL_FAILURE_LINK):
        fallback_graph.remove_edge(*CRITICAL_FAILURE_LINK)
    criticality.update(_count_edges_on_paths(fallback_graph, sources, target))

    return criticality


def build_upgrade_candidates(graph: nx.Graph, target: str = "command_center") -> pd.DataFrame:
    """Build deterministic link-upgrade candidates with cost and benefit scores."""

    criticality = calculate_criticality_scores(graph, target=target)
    rows = []
    for u, v, data in graph.edges(data=True):
        score = int(criticality[_edge_key(u, v)])
        latency_ms = float(data["latency_ms"])
        failure_probability = float(data["failure_probability"])
        upgrade_cost = max(1, ceil(latency_ms / 10.0))
        estimated_benefit = latency_ms * failure_probability * score
        rows.append(
            {
                "link_id": _edge_id(u, v),
                "u": u,
                "v": v,
                "latency_ms": latency_ms,
                "capacity": int(data["capacity"]),
                "failure_probability": failure_probability,
                "criticality_score": score,
                "upgrade_cost": int(upgrade_cost),
                "estimated_benefit": round(estimated_benefit, 4),
            }
        )

    return (
        pd.DataFrame(rows)
        .sort_values(["estimated_benefit", "upgrade_cost", "link_id"], ascending=[False, True, True])
        .reset_index(drop=True)
    )


def solve_link_upgrade_plan(
    candidates: pd.DataFrame,
    budget: int,
) -> tuple[pd.DataFrame, dict]:
    """Solve the binary link-upgrade selection model."""

    if budget < 0:
        raise ValueError("budget must be non-negative")

    required_columns = {"link_id", "upgrade_cost", "estimated_benefit"}
    missing = required_columns.difference(candidates.columns)
    if missing:
        raise ValueError(f"candidates missing required columns: {sorted(missing)}")

    if candidates.empty:
        metadata = {
            "solver_status": "Not Solved",
            "budget": budget,
            "selected_count": 0,
            "total_cost": 0,
            "total_estimated_benefit": 0.0,
        }
        return candidates.copy(), metadata

    problem = pulp.LpProblem("link_upgrade_selection", pulp.LpMaximize)
    variables = {
        index: problem.add_variable(
            f"upgrade_{index}",
            lowBound=0,
            upBound=1,
            cat="Binary",
        )
        for index in candidates.index
    }

    problem += pulp.lpSum(
        float(candidates.loc[index, "estimated_benefit"]) * variables[index]
        for index in candidates.index
    )
    problem += (
        pulp.lpSum(
            int(candidates.loc[index, "upgrade_cost"]) * variables[index]
            for index in candidates.index
        )
        <= budget
    )

    problem.solve(pulp.COIN_CMD(msg=False, path=coin_api.pulp_cbc_path))

    solved = candidates.copy()
    solved["selected"] = [
        int(round(pulp.value(variables[index]) or 0))
        for index in solved.index
    ]
    selected = solved[solved["selected"] == 1].copy().reset_index(drop=True)
    selected = selected.sort_values(
        ["estimated_benefit", "upgrade_cost", "link_id"],
        ascending=[False, True, True],
    ).reset_index(drop=True)

    total_cost = int(selected["upgrade_cost"].sum()) if not selected.empty else 0
    total_benefit = float(selected["estimated_benefit"].sum()) if not selected.empty else 0.0
    metadata = {
        "solver_status": pulp.LpStatus[problem.status],
        "budget": int(budget),
        "selected_count": int(len(selected)),
        "total_cost": total_cost,
        "total_estimated_benefit": round(total_benefit, 4),
    }
    return selected, metadata


def apply_link_upgrades(graph: nx.Graph, selected_links: pd.DataFrame) -> nx.Graph:
    """Return a copied graph with deterministic upgrade effects applied."""

    upgraded = graph.copy()
    for row in selected_links.itertuples(index=False):
        u = row.u
        v = row.v
        if not upgraded.has_edge(u, v):
            raise nx.NetworkXError(f"Link does not exist: {u!r} - {v!r}")

        edge_data = upgraded.edges[u, v]
        edge_data["failure_probability"] = round(
            float(edge_data["failure_probability"]) * FAILURE_PROBABILITY_MULTIPLIER,
            4,
        )
        edge_data["latency_ms"] = round(float(edge_data["latency_ms"]) * LATENCY_MULTIPLIER, 2)
        edge_data["capacity"] = int(edge_data["capacity"]) + CAPACITY_INCREMENT
        edge_data["upgraded"] = True

    return upgraded

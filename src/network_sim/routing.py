"""Routing policies for the communications network demo."""

from __future__ import annotations

from collections.abc import Iterable

import networkx as nx


def _available_graph(graph: nx.Graph) -> nx.Graph:
    available_edges = [
        (u, v)
        for u, v, data in graph.edges(data=True)
        if data.get("status", "up") != "down"
    ]
    return graph.edge_subgraph(available_edges).copy()


def _effective_latency(edge_data: dict) -> float:
    multiplier = edge_data.get("latency_multiplier", 1.0)
    if edge_data.get("status") == "degraded":
        return float(edge_data["latency_ms"]) * float(multiplier)
    return float(edge_data["latency_ms"])


def shortest_latency_path(graph: nx.Graph, source: str, target: str) -> list[str]:
    """Return the current latency-shortest path over available links."""

    available = _available_graph(graph)
    return nx.shortest_path(
        available,
        source=source,
        target=target,
        weight=lambda _u, _v, data: _effective_latency(data),
    )


def precompute_static_routes(
    graph: nx.Graph,
    sources: Iterable[str],
    target: str,
) -> dict[tuple[str, str], list[str]]:
    """Precompute latency-shortest routes before scenario events occur."""

    return {
        (source, target): shortest_latency_path(graph, source, target)
        for source in sources
    }


def calculate_adaptive_edge_cost(edge_data: dict) -> float:
    """Calculate adaptive route cost from latency, congestion, and risk."""

    queue_penalty = float(edge_data.get("queue_length", 0)) * 15.0
    failure_risk_penalty = float(edge_data.get("failure_probability", 0.0)) * 100.0
    return _effective_latency(edge_data) + queue_penalty + failure_risk_penalty


def adaptive_path(graph: nx.Graph, source: str, target: str) -> list[str]:
    """Return a dynamic path that ignores failed links and penalizes congestion."""

    available = _available_graph(graph)
    return nx.shortest_path(
        available,
        source=source,
        target=target,
        weight=lambda _u, _v, data: calculate_adaptive_edge_cost(data),
    )

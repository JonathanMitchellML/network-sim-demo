"""Demo network topology construction and link-state helpers."""

from __future__ import annotations

import random
from typing import Literal

import networkx as nx

LinkStatus = Literal["up", "down", "degraded"]

CRITICAL_FAILURE_LINK = ("relay_gateway", "command_center")


def build_demo_topology(seed: int = 42) -> nx.Graph:
    """Build a deterministic communications-network-inspired topology.

    The initial latency-shortest route from every edge node to the command
    center crosses ``relay_gateway`` -> ``command_center``. The failure scenario
    brings that link down, which lets static and adaptive routing diverge.
    """

    rng = random.Random(seed)
    graph = nx.Graph()

    command_nodes = ["command_center", "command_backup"]
    relay_nodes = [
        "relay_west",
        "relay_south",
        "relay_east",
        "relay_gateway",
        "relay_backup",
    ]
    edge_nodes = [f"edge_sensor_{index}" for index in range(1, 7)]

    for node in command_nodes:
        graph.add_node(node, role="command")
    for node in relay_nodes:
        graph.add_node(node, role="relay")
    for node in edge_nodes:
        graph.add_node(node, role="edge")

    def jitter(base_latency: int) -> int:
        return base_latency + rng.randint(0, 2)

    def add_link(
        u: str,
        v: str,
        latency_ms: int,
        capacity: int,
        failure_probability: float,
    ) -> None:
        graph.add_edge(
            u,
            v,
            latency_ms=jitter(latency_ms),
            capacity=capacity,
            failure_probability=failure_probability,
            status="up",
            queue_length=0,
            latency_multiplier=1.0,
        )

    add_link("edge_sensor_1", "relay_west", 8, 2, 0.01)
    add_link("edge_sensor_2", "relay_west", 10, 2, 0.01)
    add_link("edge_sensor_3", "relay_south", 9, 2, 0.01)
    add_link("edge_sensor_4", "relay_south", 11, 2, 0.01)
    add_link("edge_sensor_5", "relay_east", 10, 2, 0.01)
    add_link("edge_sensor_6", "relay_east", 12, 2, 0.01)

    add_link("relay_west", "relay_gateway", 10, 2, 0.04)
    add_link("relay_south", "relay_gateway", 11, 2, 0.04)
    add_link("relay_east", "relay_gateway", 12, 2, 0.04)
    add_link("relay_gateway", "command_center", 8, 2, 0.08)

    add_link("relay_west", "relay_backup", 23, 2, 0.02)
    add_link("relay_south", "relay_backup", 21, 2, 0.02)
    add_link("relay_east", "relay_backup", 20, 2, 0.02)
    add_link("relay_gateway", "relay_backup", 20, 2, 0.02)
    add_link("relay_backup", "command_center", 18, 2, 0.02)
    add_link("relay_backup", "command_backup", 14, 2, 0.02)

    add_link("relay_west", "relay_south", 16, 1, 0.03)
    add_link("relay_south", "relay_east", 16, 1, 0.03)
    add_link("command_backup", "command_center", 35, 1, 0.01)

    return graph


def set_link_status(graph: nx.Graph, u: str, v: str, status: LinkStatus) -> None:
    """Set a link status in-place."""

    if not graph.has_edge(u, v):
        raise nx.NetworkXError(f"Link does not exist: {u!r} - {v!r}")
    graph.edges[u, v]["status"] = status


def degrade_link(graph: nx.Graph, u: str, v: str, latency_multiplier: float) -> None:
    """Mark a link degraded and multiply its simulated latency."""

    if latency_multiplier <= 1.0:
        raise ValueError("latency_multiplier must be greater than 1.0")
    if not graph.has_edge(u, v):
        raise nx.NetworkXError(f"Link does not exist: {u!r} - {v!r}")
    graph.edges[u, v]["status"] = "degraded"
    graph.edges[u, v]["latency_multiplier"] = latency_multiplier


def edge_nodes(graph: nx.Graph) -> list[str]:
    """Return edge/sensor nodes in deterministic order."""

    return sorted(node for node, data in graph.nodes(data=True) if data["role"] == "edge")


def command_nodes(graph: nx.Graph) -> list[str]:
    """Return command nodes in deterministic order."""

    return sorted(node for node, data in graph.nodes(data=True) if data["role"] == "command")

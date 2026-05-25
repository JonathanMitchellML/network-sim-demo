import networkx as nx
import pytest

from network_sim.topology import (
    CRITICAL_FAILURE_LINK,
    build_demo_topology,
    command_nodes,
    degrade_link,
    edge_nodes,
    set_link_status,
)


def test_build_demo_topology_is_deterministic():
    graph_a = build_demo_topology(seed=42)
    graph_b = build_demo_topology(seed=42)

    assert sorted(graph_a.nodes(data="role")) == sorted(graph_b.nodes(data="role"))
    assert sorted((u, v, data["latency_ms"]) for u, v, data in graph_a.edges(data=True)) == sorted(
        (u, v, data["latency_ms"]) for u, v, data in graph_b.edges(data=True)
    )


def test_topology_has_roles_and_required_edge_attributes():
    graph = build_demo_topology(seed=42)

    assert 10 <= graph.number_of_nodes() <= 20
    assert command_nodes(graph) == ["command_backup", "command_center"]
    assert len(edge_nodes(graph)) == 6

    required = {
        "latency_ms",
        "capacity",
        "failure_probability",
        "status",
        "queue_length",
        "latency_multiplier",
    }
    for _u, _v, data in graph.edges(data=True):
        assert required.issubset(data)


def test_link_status_and_degradation_helpers():
    graph = build_demo_topology(seed=42)
    set_link_status(graph, *CRITICAL_FAILURE_LINK, status="down")
    assert graph.edges[CRITICAL_FAILURE_LINK]["status"] == "down"

    with pytest.raises(nx.NetworkXError):
        set_link_status(graph, "missing", "link", status="down")

    degrade_link(graph, "relay_backup", "command_center", latency_multiplier=2.5)
    assert graph.edges["relay_backup", "command_center"]["status"] == "degraded"
    assert graph.edges["relay_backup", "command_center"]["latency_multiplier"] == 2.5

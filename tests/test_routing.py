from network_sim.routing import adaptive_path, precompute_static_routes, shortest_latency_path
from network_sim.topology import CRITICAL_FAILURE_LINK, build_demo_topology, edge_nodes, set_link_status


def path_uses_edge(path, edge):
    pairs = {tuple(sorted(pair)) for pair in zip(path, path[1:])}
    return tuple(sorted(edge)) in pairs


def test_shortest_path_uses_initial_critical_link():
    graph = build_demo_topology(seed=42)
    path = shortest_latency_path(graph, "edge_sensor_1", "command_center")

    assert path[0] == "edge_sensor_1"
    assert path[-1] == "command_center"
    assert path_uses_edge(path, CRITICAL_FAILURE_LINK)


def test_static_routes_are_precomputed_before_failure_and_kept_after_failure():
    graph = build_demo_topology(seed=42)
    routes = precompute_static_routes(graph, edge_nodes(graph), "command_center")

    set_link_status(graph, *CRITICAL_FAILURE_LINK, status="down")

    static_path = routes[("edge_sensor_1", "command_center")]
    dynamic_path = adaptive_path(graph, "edge_sensor_1", "command_center")

    assert path_uses_edge(static_path, CRITICAL_FAILURE_LINK)
    assert not path_uses_edge(dynamic_path, CRITICAL_FAILURE_LINK)


def test_adaptive_path_changes_when_congestion_changes_edge_cost():
    graph = build_demo_topology(seed=42)
    initial = adaptive_path(graph, "edge_sensor_1", "command_center")

    graph.edges[CRITICAL_FAILURE_LINK]["queue_length"] = 10
    congested = adaptive_path(graph, "edge_sensor_1", "command_center")

    assert path_uses_edge(initial, CRITICAL_FAILURE_LINK)
    assert not path_uses_edge(congested, CRITICAL_FAILURE_LINK)

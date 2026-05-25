"""SimPy discrete-event message-flow simulation."""

from __future__ import annotations

from dataclasses import dataclass, field
import random
from typing import Literal

import networkx as nx
import simpy

from network_sim.routing import adaptive_path, precompute_static_routes
from network_sim.topology import CRITICAL_FAILURE_LINK, build_demo_topology, edge_nodes, set_link_status

Policy = Literal["static", "adaptive"]
Scenario = Literal["normal", "failure"]


@dataclass
class Message:
    """A simulated message traveling from an edge node to a command node."""

    message_id: int
    source: str
    target: str
    created_time: float
    policy: str
    scenario: str
    delivered_time: float | None = None
    dropped: bool = False
    drop_reason: str | None = None
    path_taken: list[str] = field(default_factory=list)

    @property
    def latency_ms(self) -> float | None:
        if self.delivered_time is None:
            return None
        return self.delivered_time - self.created_time


class NetworkSimulation:
    """Discrete-event simulation for one policy/scenario combination."""

    def __init__(
        self,
        graph: nx.Graph,
        policy: Policy,
        scenario: Scenario,
        seed: int = 42,
        target: str = "command_center",
        failure_time: float = 500.0,
        generation_end: float = 1000.0,
        message_interval: float = 20.0,
    ) -> None:
        self.env = simpy.Environment()
        self.graph = graph
        self.policy = policy
        self.scenario = scenario
        self.seed = seed
        self.target = target
        self.failure_time = failure_time
        self.generation_end = generation_end
        self.message_interval = message_interval
        self.random = random.Random(seed)
        self.messages: list[Message] = []
        self._next_message_id = 1
        self._link_resources = {
            self._edge_key(u, v): simpy.Resource(self.env, capacity=int(data["capacity"]))
            for u, v, data in graph.edges(data=True)
        }
        self.static_routes = precompute_static_routes(graph, edge_nodes(graph), target)

    @staticmethod
    def _edge_key(u: str, v: str) -> tuple[str, str]:
        return tuple(sorted((u, v)))

    def run(self, until: float = 3000.0) -> list[Message]:
        for index, source in enumerate(edge_nodes(self.graph)):
            self.env.process(self._message_generator(source, initial_delay=index * 2.0))
        if self.scenario == "failure":
            self.env.process(self._failure_event())
        self.env.run(until=until)
        for message in self.messages:
            if message.delivered_time is None and not message.dropped:
                self._drop(message, "simulation ended before delivery")
        return self.messages

    def _message_generator(self, source: str, initial_delay: float) -> simpy.events.Event:
        yield self.env.timeout(initial_delay)
        while self.env.now < self.generation_end:
            message = Message(
                message_id=self._next_message_id,
                source=source,
                target=self.target,
                created_time=self.env.now,
                policy=self.policy,
                scenario=self.scenario,
                path_taken=[source],
            )
            self._next_message_id += 1
            self.messages.append(message)
            self.env.process(self._route_message(message))

            jitter = self.random.uniform(-3.0, 3.0)
            yield self.env.timeout(max(5.0, self.message_interval + jitter))

    def _failure_event(self) -> simpy.events.Event:
        yield self.env.timeout(self.failure_time)
        set_link_status(self.graph, *CRITICAL_FAILURE_LINK, status="down")

    def _route_message(self, message: Message) -> simpy.events.Event:
        if self.policy == "static":
            yield from self._route_static(message)
        elif self.policy == "adaptive":
            yield from self._route_adaptive(message)
        else:
            raise ValueError(f"Unsupported policy: {self.policy}")

    def _route_static(self, message: Message) -> simpy.events.Event:
        path = self.static_routes.get((message.source, message.target))
        if not path:
            self._drop(message, "no precomputed static route")
            return

        for current_node, next_node in zip(path, path[1:]):
            delivered_hop = yield self.env.process(
                self._transmit_link(message, current_node, next_node)
            )
            if not delivered_hop:
                return
            message.path_taken.append(next_node)

        message.delivered_time = self.env.now

    def _route_adaptive(self, message: Message) -> simpy.events.Event:
        current_node = message.source
        hop_guard = len(self.graph.nodes) * 2

        for _ in range(hop_guard):
            if current_node == message.target:
                message.delivered_time = self.env.now
                return

            self._refresh_queue_lengths()
            try:
                path = adaptive_path(self.graph, current_node, message.target)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                self._drop(message, f"no adaptive route from {current_node}")
                return

            if len(path) < 2:
                self._drop(message, f"invalid adaptive route from {current_node}")
                return

            next_node = path[1]
            delivered_hop = yield self.env.process(
                self._transmit_link(message, current_node, next_node)
            )
            if not delivered_hop:
                return

            current_node = next_node
            message.path_taken.append(current_node)

        self._drop(message, "adaptive hop guard exceeded")

    def _transmit_link(self, message: Message, u: str, v: str) -> simpy.events.Event:
        edge_data = self.graph.edges[u, v]
        if edge_data.get("status") == "down":
            self._drop(message, f"link down before transmit: {u}->{v}")
            return False

        resource = self._link_resources[self._edge_key(u, v)]
        request = resource.request()
        self._update_queue_length(u, v, pending=1)

        try:
            yield request
            self._update_queue_length(u, v)

            if edge_data.get("status") == "down":
                self._drop(message, f"link down after queue wait: {u}->{v}")
                return False

            latency_ms = float(edge_data["latency_ms"])
            if edge_data.get("status") == "degraded":
                latency_ms *= float(edge_data.get("latency_multiplier", 1.0))

            yield self.env.timeout(latency_ms)

            if edge_data.get("status") == "down":
                self._drop(message, f"link failed in transit: {u}->{v}")
                return False

            return True
        finally:
            if request.triggered:
                resource.release(request)
            self._update_queue_length(u, v)

    def _drop(self, message: Message, reason: str) -> None:
        message.dropped = True
        message.drop_reason = reason

    def _refresh_queue_lengths(self) -> None:
        for u, v in self.graph.edges:
            self._update_queue_length(u, v)

    def _update_queue_length(self, u: str, v: str, pending: int = 0) -> None:
        resource = self._link_resources[self._edge_key(u, v)]
        self.graph.edges[u, v]["queue_length"] = resource.count + len(resource.queue) + pending


def run_simulation(
    policy: Policy,
    scenario: Scenario,
    seed: int = 42,
    until: float = 3000.0,
) -> list[Message]:
    """Build a fresh topology and run one scenario/policy simulation."""

    graph = build_demo_topology(seed=seed)
    simulation = NetworkSimulation(graph=graph, policy=policy, scenario=scenario, seed=seed)
    return simulation.run(until=until)

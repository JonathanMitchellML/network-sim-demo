from network_sim.metrics import calculate_drop_rate, calculate_latency_stats, summarize_messages
from network_sim.simulation import Message


def test_summarize_messages_reports_delivery_drop_and_latency_metrics():
    messages = [
        Message(
            message_id=1,
            source="edge_sensor_1",
            target="command_center",
            created_time=0.0,
            delivered_time=50.0,
            policy="adaptive",
            scenario="failure",
        ),
        Message(
            message_id=2,
            source="edge_sensor_2",
            target="command_center",
            created_time=10.0,
            policy="adaptive",
            scenario="failure",
            dropped=True,
        ),
    ]

    summary = summarize_messages(messages)

    assert summary.loc[0, "generated"] == 2
    assert summary.loc[0, "delivered"] == 1
    assert summary.loc[0, "dropped"] == 1
    assert summary.loc[0, "drop_rate_percent"] == 50.0
    assert summary.loc[0, "mean_latency_ms"] == 50.0
    assert summary.loc[0, "p95_latency_ms"] == 50.0


def test_metric_helpers_handle_empty_inputs():
    assert calculate_drop_rate([]) == 0.0
    assert calculate_latency_stats([]) == {"mean_latency_ms": 0.0, "p95_latency_ms": 0.0}

import pytest

from common.config import load_settings
from common.errors import ConfigError
from finance import worker
from finance.handler import UNPAID, build_handler, calculate_amount
from finance.topology import resolve_topology


class FakeCursor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params: tuple) -> None:
        self.calls.append((sql, params))


@pytest.mark.parametrize(
    ("credits", "unit_price", "expected"),
    [(3, 500000, 1500000), (1, 500000, 500000), (4, 650000, 2600000)],
)
def test_calculate_amount(credits, unit_price, expected):
    assert calculate_amount(credits, unit_price) == expected


def test_work_queue_topology():
    topology = resolve_topology("work_queue")
    assert topology.queue == "s1.finance.work"
    assert topology.dlq == "s1.finance.work.dlq"
    assert topology.binding_key is None


def test_pubsub_topology():
    topology = resolve_topology("pubsub")
    assert topology.queue == "finance.enrolled.q"
    assert topology.dlq == "finance.enrolled.dlq"
    assert topology.binding_key == "student.enrolled"


def test_unknown_mode_is_rejected():
    with pytest.raises(ConfigError):
        resolve_topology("fanout")


def test_handler_inserts_unpaid_charge(valid_event):
    cursor = FakeCursor()
    build_handler(500000)(cursor, valid_event)
    assert len(cursor.calls) == 1
    sql, params = cursor.calls[0]
    assert "INSERT INTO tuition_charges" in sql
    assert params == (
        valid_event["event_id"],
        "ENR-3f9a1c2b7d4e",
        "SV001",
        "INT0001",
        "2026-1",
        3,
        500000,
        1500000,
        UNPAID,
    )


def test_handler_uses_configured_unit_price(valid_event):
    cursor = FakeCursor()
    build_handler(700000)(cursor, valid_event)
    params = cursor.calls[0][1]
    assert params[6] == 700000
    assert params[7] == 2100000


def test_event_payload_does_not_carry_amount(valid_event):
    assert "amount" not in valid_event["data"]


@pytest.mark.parametrize(
    ("mode", "queue", "dlq", "binding_key"),
    [
        ("work_queue", "s1.finance.work", "s1.finance.work.dlq", None),
        ("pubsub", "finance.enrolled.q", "finance.enrolled.dlq", "student.enrolled"),
    ],
)
def test_worker_wires_consumer_by_mode(monkeypatch, mode, queue, dlq, binding_key):
    env = {
        "RABBITMQ_USER": "u",
        "RABBITMQ_PASSWORD": "p",
        "CONSUME_MODE": mode,
        "WORKER_ID": "finance-worker-2",
    }
    captured = {}

    def fake_run_consumer(settings, service, queue_name, dlq_name, handler, key):
        captured.update(
            settings=settings,
            service=service,
            queue=queue_name,
            dlq=dlq_name,
            handler=handler,
            binding_key=key,
        )

    monkeypatch.setattr(worker, "load_settings", lambda: load_settings(env))
    monkeypatch.setattr(worker, "run_consumer", fake_run_consumer)
    worker.main()
    assert captured["service"] == "finance"
    assert captured["queue"] == queue
    assert captured["dlq"] == dlq
    assert captured["binding_key"] == binding_key
    assert callable(captured["handler"])
    assert captured["settings"].worker_id == "finance-worker-2"

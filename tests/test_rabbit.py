import socket

import pika
import pytest

from common import rabbit


class FakeChannel:
    def __init__(self):
        self.calls = []

    def exchange_declare(self, **kw):
        self.calls.append(("exchange_declare", kw))

    def queue_declare(self, **kw):
        self.calls.append(("queue_declare", kw))

    def queue_bind(self, **kw):
        self.calls.append(("queue_bind", kw))


def test_queue_arguments_match_contract():
    assert rabbit.queue_arguments("finance.enrolled.q") == {
        "x-queue-type": "quorum",
        "x-delivery-limit": 3,
        "x-dead-letter-exchange": "academic.dlx",
        "x-dead-letter-routing-key": "finance.enrolled.q",
        "x-delayed-retry-type": "failed",
        "x-delayed-retry-min": 2000,
        "x-delayed-retry-max": 10000,
    }


def test_declare_with_binding():
    ch = FakeChannel()
    rabbit.declare_consumer_queue(ch, "finance.enrolled.q", "finance.enrolled.dlq", "student.enrolled")
    kinds = [c[0] for c in ch.calls]
    assert kinds == [
        "exchange_declare",
        "queue_declare",
        "queue_bind",
        "queue_declare",
        "exchange_declare",
        "queue_bind",
    ]
    dlx, dlq_decl, dlq_bind, main_decl, events, main_bind = (c[1] for c in ch.calls)
    assert dlx == {"exchange": "academic.dlx", "exchange_type": "direct", "durable": True}
    assert dlq_decl == {
        "queue": "finance.enrolled.dlq",
        "durable": True,
        "arguments": {"x-queue-type": "quorum"},
    }
    assert dlq_bind == {
        "queue": "finance.enrolled.dlq",
        "exchange": "academic.dlx",
        "routing_key": "finance.enrolled.q",
    }
    assert main_decl["durable"] is True
    assert events == {"exchange": "academic.events", "exchange_type": "topic", "durable": True}
    assert main_bind == {
        "queue": "finance.enrolled.q",
        "exchange": "academic.events",
        "routing_key": "student.enrolled",
    }


def test_declare_without_binding_skips_events_exchange():
    ch = FakeChannel()
    rabbit.declare_consumer_queue(ch, "s1.finance.work", "s1.finance.work.dlq")
    assert all(c[1].get("exchange") != "academic.events" for c in ch.calls)
    assert [c[0] for c in ch.calls].count("queue_bind") == 1


def test_connect_retries_then_succeeds(monkeypatch, settings):
    attempts = []
    sentinel = object()

    def fake(parameters):
        attempts.append(parameters)
        if len(attempts) < 3:
            raise pika.exceptions.AMQPConnectionError("down")
        return sentinel

    monkeypatch.setattr(rabbit.pika, "BlockingConnection", fake)
    monkeypatch.setattr(rabbit.time, "sleep", lambda s: None)
    assert rabbit.connect(settings, attempts=5) is sentinel
    assert len(attempts) == 3
    assert attempts[0].heartbeat == 60


def test_connect_gives_up(monkeypatch, settings):
    def fake(parameters):
        raise pika.exceptions.AMQPConnectionError("down")

    monkeypatch.setattr(rabbit.pika, "BlockingConnection", fake)
    monkeypatch.setattr(rabbit.time, "sleep", lambda s: None)
    with pytest.raises(pika.exceptions.AMQPConnectionError):
        rabbit.connect(settings, attempts=2)


def test_connect_retries_while_broker_host_is_unresolvable(monkeypatch, settings):
    calls = []

    def fake(parameters):
        calls.append(parameters)
        if len(calls) < 3:
            raise socket.gaierror(-3, "Temporary failure in name resolution")
        return "connection"

    monkeypatch.setattr(rabbit.pika, "BlockingConnection", fake)
    monkeypatch.setattr(rabbit.time, "sleep", lambda s: None)
    assert rabbit.connect(settings, attempts=3) == "connection"
    assert len(calls) == 3

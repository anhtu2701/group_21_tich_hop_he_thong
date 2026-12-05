import json
import socket
from types import SimpleNamespace

import pymysql
import pytest

from common import consumer
from common.consumer import DeliveryInfo, process_delivery, read_delivery_count
from common.errors import PermanentError, TransientError


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.lastrowid = 7

    def execute(self, sql, params=()):
        if self.db.fail_on and self.db.fail_on in sql:
            raise pymysql.err.OperationalError(2013, "lost connection")
        self.db.statements.append((sql, params))

    def close(self):
        pass


class FakeDB:
    def __init__(self, fail_on=None):
        self.statements = []
        self.events = []
        self.fail_on = fail_on
        self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.events.append("commit")

    def rollback(self):
        self.events.append("rollback")

    def close(self):
        self.closed = True

    def statuses(self):
        return [p[0] for s, p in self.statements if s.startswith("UPDATE delivery_log")]


class FakeChannel:
    def __init__(self, db=None):
        self.calls = []
        self.db = db

    def basic_ack(self, delivery_tag):
        self.calls.append(("ack", delivery_tag, list(self.db.events) if self.db else None))

    def basic_reject(self, delivery_tag, requeue):
        self.calls.append(("reject", delivery_tag, requeue))


@pytest.fixture
def info():
    return DeliveryInfo(
        service="finance",
        queue="finance.enrolled.q",
        worker_id="finance-worker-1",
        delivery_tag=5,
        redelivered=False,
        delivery_count=0,
        event_id="7f0c6d1e-2b8a-4d1f-9c57-0a4f6d2b1e33",
    )


@pytest.fixture
def wire(monkeypatch, settings):
    def make(db=None):
        db = db or FakeDB()
        monkeypatch.setattr(consumer, "connect_db", lambda s: db)
        return db, FakeChannel(db)

    return make


def logs(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_success_acks_only_after_commit(wire, settings, info, valid_event, capsys):
    db, ch = wire()
    seen = []
    process_delivery(ch, settings, lambda cur, ev: seen.append(ev["event_id"]), info, json.dumps(valid_event).encode())
    assert seen == [valid_event["event_id"]]
    assert ch.calls == [("ack", 5, ["commit", "commit"])]
    assert db.statuses() == ["success"]
    assert [r["status"] for r in logs(capsys)] == ["received", "success"]
    assert db.closed


def test_received_row_committed_before_handler(wire, settings, info, valid_event):
    db, ch = wire()

    def handler(cur, ev):
        assert db.events == ["commit"]
        assert db.statements[0][0].startswith("INSERT INTO delivery_log")

    process_delivery(ch, settings, handler, info, json.dumps(valid_event).encode())
    assert ch.calls[0][0] == "ack"


def test_invalid_body_rejected_without_requeue(wire, settings, info, capsys):
    db, ch = wire()
    called = []
    process_delivery(ch, settings, lambda c, e: called.append(1), info, b"{bad")
    assert called == []
    assert ch.calls == [("reject", 5, False)]
    assert db.statuses() == ["rejected"]
    last = logs(capsys)[-1]
    assert last["status"] == "rejected" and "JSON" in last["error"]
    assert last["event_id"] == info.event_id


def test_missing_field_rejected(wire, settings, info, valid_event):
    db, ch = wire()
    del valid_event["data"]["course_code"]
    process_delivery(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode())
    assert ch.calls == [("reject", 5, False)]


def test_permanent_error_rejected_and_rolled_back(wire, settings, info, valid_event, capsys):
    db, ch = wire()

    def handler(cur, ev):
        raise PermanentError("unknown course")

    process_delivery(ch, settings, handler, info, json.dumps(valid_event).encode())
    assert ch.calls == [("reject", 5, False)]
    assert "rollback" in db.events
    assert db.statuses() == ["rejected"]
    assert logs(capsys)[-1]["status"] == "rejected"


@pytest.mark.parametrize("error", [TransientError("smtp down"), RuntimeError("boom"), pymysql.err.OperationalError(2013, "x")])
def test_other_errors_requeue(wire, settings, info, valid_event, capsys, error):
    db, ch = wire()

    def handler(cur, ev):
        raise error

    process_delivery(ch, settings, handler, info, json.dumps(valid_event).encode())
    assert ch.calls == [("reject", 5, True)]
    assert "rollback" in db.events
    assert db.statuses() == ["retry"]
    json_lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    last = json.loads(json_lines[-1])
    assert last["status"] == "retry" and last["event_id"] == valid_event["event_id"]


def test_no_ack_when_commit_fails(wire, settings, info, valid_event):
    db, ch = wire()
    original = db.commit
    state = {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] == 2:
            raise pymysql.err.OperationalError(2013, "lost")
        original()

    db.commit = flaky
    process_delivery(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode())
    assert ch.calls == [("reject", 5, True)]


def test_db_unavailable_requeues_without_ack(monkeypatch, settings, info, valid_event, capsys):
    def boom(s):
        raise pymysql.err.OperationalError(2003, "down")

    monkeypatch.setattr(consumer, "connect_db", boom)
    ch = FakeChannel()
    process_delivery(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode())
    assert ch.calls == [("reject", 5, True)]
    assert logs(capsys)[-1]["status"] == "retry"


def test_received_insert_failure_requeues(wire, settings, info, valid_event):
    db, ch = wire(FakeDB(fail_on="INSERT INTO delivery_log"))
    process_delivery(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode())
    assert ch.calls == [("reject", 5, True)]
    assert db.closed


def test_delay_is_applied(wire, settings, info, valid_event, monkeypatch):
    import dataclasses

    slept = []
    monkeypatch.setattr(consumer.time, "sleep", slept.append)
    db, ch = wire()
    delayed = dataclasses.replace(settings, processing_delay_ms=1500)
    process_delivery(ch, delayed, lambda c, e: None, info, json.dumps(valid_event).encode())
    assert slept == [1.5]


def test_redelivery_info_is_logged(wire, settings, valid_event, capsys):
    db, ch = wire()
    again = DeliveryInfo("finance", "q", "w", 9, True, 2, valid_event["event_id"])
    process_delivery(ch, settings, lambda c, e: None, again, json.dumps(valid_event).encode())
    last = logs(capsys)[-1]
    assert last["redelivered"] is True and last["delivery_count"] == 2
    assert db.statements[0][1][4:6] == (True, 2)


@pytest.mark.parametrize(
    "headers,expected",
    [(None, 0), ({}, 0), ({"x-delivery-count": 3}, 3), ({"x-delivery-count": "2"}, 2), ({"x-delivery-count": "zz"}, 0)],
)
def test_read_delivery_count(headers, expected):
    assert read_delivery_count(SimpleNamespace(headers=headers)) == expected


def sample(name, **labels):
    from prometheus_client import REGISTRY

    return REGISTRY.get_sample_value(name, labels) or 0.0


def run_and_count(ch, settings, handler, info, body, status):
    before = sample("events_processed_total", service=info.service, status=status)
    others_before = sum(
        sample("events_processed_total", service=info.service, status=s)
        for s in ("success", "duplicate", "retry", "rejected")
    )
    process_delivery(ch, settings, handler, info, body)
    after = sample("events_processed_total", service=info.service, status=status)
    others_after = sum(
        sample("events_processed_total", service=info.service, status=s)
        for s in ("success", "duplicate", "retry", "rejected")
    )
    return after - before, others_after - others_before


def test_metrics_count_success_once(wire, settings, info, valid_event):
    db, ch = wire()
    delta, total = run_and_count(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode(), "success")
    assert (delta, total) == (1, 1)


def test_metrics_count_duplicate_once(wire, settings, info, valid_event, monkeypatch):
    db, ch = wire()
    monkeypatch.setattr(consumer, "claim_event", lambda cursor, service, event_id: False)
    delta, total = run_and_count(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode(), "duplicate")
    assert (delta, total) == (1, 1)


def test_metrics_count_retry_once(wire, settings, info, valid_event):
    db, ch = wire()

    def handler(cur, ev):
        raise TransientError("smtp down")

    delta, total = run_and_count(ch, settings, handler, info, json.dumps(valid_event).encode(), "retry")
    assert (delta, total) == (1, 1)


def test_metrics_count_rejected_once(wire, settings, info):
    db, ch = wire()
    delta, total = run_and_count(ch, settings, lambda c, e: None, info, b"{bad", "rejected")
    assert (delta, total) == (1, 1)


def test_metrics_observe_duration_before_ack(wire, settings, info, valid_event):
    db, ch = wire()
    before = sample("event_processing_seconds_count", service=info.service)
    process_delivery(ch, settings, lambda c, e: None, info, json.dumps(valid_event).encode())
    assert sample("event_processing_seconds_count", service=info.service) - before == 1


def test_metrics_have_no_event_id_label():
    from common.metrics import EVENT_PROCESSING_SECONDS, EVENTS_PROCESSED

    assert EVENTS_PROCESSED._labelnames == ("service", "status")
    assert EVENT_PROCESSING_SECONDS._labelnames == ("service",)


def test_metrics_server_failure_is_logged_and_raised(monkeypatch, capsys):
    from common import metrics

    def boom(port):
        raise OSError("address already in use")

    monkeypatch.setattr(metrics, "start_http_server", boom)
    with pytest.raises(OSError):
        metrics.start_metrics_server(9100)
    assert "cannot start metrics server on port 9100" in capsys.readouterr().err


def test_initialize_metrics_exposes_every_status_at_zero():
    from common.metrics import STATUSES, initialize_metrics

    initialize_metrics("zero-service")
    for status in STATUSES:
        assert sample("events_processed_total", service="zero-service", status=status) == 0.0
    from prometheus_client import REGISTRY

    assert REGISTRY.get_sample_value("event_processing_seconds_count", {"service": "zero-service"}) == 0.0
    assert REGISTRY.get_sample_value(
        "events_processed_total", {"service": "zero-service", "status": "retry"}
    ) is not None


def test_run_consumer_initializes_metrics_before_serving(monkeypatch, settings):
    order = []
    monkeypatch.setattr(consumer, "initialize_metrics", lambda service: order.append(("init", service)))
    monkeypatch.setattr(consumer, "start_metrics_server", lambda port: order.append(("serve", port)))
    monkeypatch.setattr(consumer, "_consume", lambda *args: order.append(("consume",)))
    consumer.run_consumer(settings, "finance", "q", "dlq", lambda c, e: None)
    assert order == [("init", "finance"), ("serve", settings.metrics_port), ("consume",)]


def test_run_consumer_keeps_reconnecting_while_broker_host_is_unresolvable(monkeypatch, settings, capsys):
    attempts = []

    def consume(*args):
        attempts.append(args)
        if len(attempts) == 1:
            raise socket.gaierror(-3, "Temporary failure in name resolution")

    monkeypatch.setattr(consumer, "initialize_metrics", lambda service: None)
    monkeypatch.setattr(consumer, "start_metrics_server", lambda port: None)
    monkeypatch.setattr(consumer, "_consume", consume)
    monkeypatch.setattr(consumer.time, "sleep", lambda s: None)
    consumer.run_consumer(settings, "finance", "q", "dlq", lambda c, e: None)
    assert len(attempts) == 2
    assert "reconnecting" in capsys.readouterr().err


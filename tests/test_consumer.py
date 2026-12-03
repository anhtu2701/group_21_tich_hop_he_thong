import json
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
    records = []
    for line in capsys.readouterr().out.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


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
    last = logs(capsys)[-1]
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

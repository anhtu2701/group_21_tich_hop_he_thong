import dataclasses
import json
from types import SimpleNamespace

import pymysql
import pytest

from common import consumer, faults
from common.consumer import DeliveryInfo, process_delivery
from common.idempotency import claim_event


class Crashed(BaseException):
    pass


class MemoryDB:
    def __init__(self):
        self.claimed = set()
        self.pending_claims = set()
        self.logs = {}
        self.pending_status = {}
        self.events = []
        self.closed = False

    def cursor(self):
        return MemoryCursor(self)

    def commit(self):
        self.events.append("commit")
        self.claimed |= self.pending_claims
        self.pending_claims = set()
        for log_id, status in self.pending_status.items():
            self.logs[log_id]["status"] = status
        self.pending_status = {}

    def rollback(self):
        self.events.append("rollback")
        self.pending_claims = set()
        self.pending_status = {}

    def close(self):
        self.closed = True

    def statuses(self):
        return [row["status"] for row in self.logs.values()]


class MemoryCursor:
    def __init__(self, db):
        self.db = db
        self.lastrowid = 0

    def execute(self, sql, params=()):
        if sql.startswith("INSERT INTO processed_events"):
            key = (params[0], params[1])
            if key in self.db.claimed or key in self.db.pending_claims:
                raise pymysql.err.IntegrityError(1062, "Duplicate entry")
            self.db.pending_claims.add(key)
        elif sql.startswith("INSERT INTO delivery_log"):
            log_id = len(self.db.logs) + 1
            self.db.logs[log_id] = {"event_id": params[0], "status": "received"}
            self.lastrowid = log_id
        elif sql.startswith("UPDATE delivery_log"):
            self.db.pending_status[params[2]] = params[0]

    def close(self):
        pass


class Channel:
    def __init__(self, db):
        self.db = db
        self.calls = []

    def basic_ack(self, delivery_tag):
        self.calls.append(("ack", list(self.db.events)))

    def basic_reject(self, delivery_tag, requeue):
        self.calls.append(("reject", requeue))


class RaisingCursor:
    def __init__(self, error):
        self.error = error

    def execute(self, sql, params=()):
        raise self.error


def delivery_info(event, redelivered=False):
    return DeliveryInfo(
        service="finance",
        queue="s1.finance.work",
        worker_id="finance-worker-1",
        delivery_tag=1,
        redelivered=redelivered,
        delivery_count=1 if redelivered else 0,
        event_id=event["event_id"],
    )


@pytest.fixture
def db(monkeypatch):
    memory = MemoryDB()
    monkeypatch.setattr(consumer, "connect_db", lambda settings: memory)
    return memory


@pytest.fixture
def deliver(db, settings):
    def run(event, handler, redelivered=False, config=None):
        channel = Channel(db)
        process_delivery(
            channel,
            config or settings,
            handler,
            delivery_info(event, redelivered),
            json.dumps(event).encode(),
        )
        return channel

    return run


def crash_settings(settings, course_code="INT0001"):
    return dataclasses.replace(settings, fault_mode="crash_after_commit", fault_course_code=course_code)


@pytest.fixture
def crash(monkeypatch):
    def fake_exit(code):
        raise Crashed(code)

    monkeypatch.setattr(faults, "os", SimpleNamespace(_exit=fake_exit))


def test_claim_event_first_time_returns_true():
    db = MemoryDB()
    assert claim_event(db.cursor(), "finance", "e1") is True


def test_claim_event_duplicate_returns_false():
    db = MemoryDB()
    db.claimed.add(("finance", "e1"))
    assert claim_event(db.cursor(), "finance", "e1") is False


def test_claim_event_is_scoped_by_consumer_name():
    db = MemoryDB()
    db.claimed.add(("finance", "e1"))
    assert claim_event(db.cursor(), "analytics", "e1") is True


def test_claim_event_other_integrity_error_is_raised():
    error = pymysql.err.IntegrityError(1452, "foreign key")
    with pytest.raises(pymysql.err.IntegrityError):
        claim_event(RaisingCursor(error), "finance", "e1")


def test_claim_event_other_database_error_is_raised():
    error = pymysql.err.OperationalError(2013, "lost connection")
    with pytest.raises(pymysql.err.OperationalError):
        claim_event(RaisingCursor(error), "finance", "e1")


def test_second_delivery_of_same_event_is_duplicate(deliver, db, valid_event):
    handled = []
    handler = lambda cursor, event: handled.append(event["event_id"])
    first = deliver(valid_event, handler)
    second = deliver(valid_event, handler, redelivered=True)
    assert handled == [valid_event["event_id"]]
    assert [call[0] for call in first.calls] == ["ack"]
    assert [call[0] for call in second.calls] == ["ack"]
    assert db.statuses() == ["success", "duplicate"]


def test_duplicate_is_logged_with_event_id(deliver, valid_event, capsys):
    deliver(valid_event, lambda cursor, event: None)
    deliver(valid_event, lambda cursor, event: None, redelivered=True)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    last = lines[-1]
    assert last["status"] == "duplicate"
    assert last["event_id"] == valid_event["event_id"]
    assert last["redelivered"] is True


def test_different_events_are_both_processed(deliver, event_copy):
    other = event_copy()
    other["event_id"] = "3b9d7c52-4f1e-4a68-8d0b-6c2e9a1f7d44"
    handled = []
    handler = lambda cursor, event: handled.append(event["event_id"])
    deliver(event_copy(), handler)
    deliver(other, handler)
    assert handled == [event_copy()["event_id"], other["event_id"]]


def test_handler_failure_leaves_no_claim_and_allows_retry(deliver, db, valid_event):
    def failing(cursor, event):
        raise RuntimeError("boom")

    failed = deliver(valid_event, failing)
    assert failed.calls == [("reject", True)]
    assert db.claimed == set()
    handled = []
    retried = deliver(valid_event, lambda cursor, event: handled.append(1), redelivered=True)
    assert handled == [1]
    assert [call[0] for call in retried.calls] == ["ack"]
    assert db.statuses() == ["retry", "success"]


def test_crash_after_commit_keeps_claim_and_skips_ack(deliver, db, valid_event, settings, crash):
    handled = []
    with pytest.raises(Crashed):
        deliver(valid_event, lambda cursor, event: handled.append(1), config=crash_settings(settings))
    assert handled == [1]
    assert ("finance", valid_event["event_id"]) in db.claimed
    assert db.statuses() == ["success"]


def test_redelivery_after_crash_is_duplicate(deliver, db, valid_event, settings, crash):
    handled = []
    handler = lambda cursor, event: handled.append(1)
    config = crash_settings(settings)
    with pytest.raises(Crashed):
        deliver(valid_event, handler, config=config)
    channel = deliver(valid_event, handler, redelivered=True, config=config)
    assert handled == [1]
    assert [call[0] for call in channel.calls] == ["ack"]
    assert db.statuses() == ["success", "duplicate"]


def test_fault_runs_after_commit_and_before_ack(deliver, db, valid_event, settings, monkeypatch):
    order = []
    monkeypatch.setattr(consumer, "fault_after_commit", lambda *args: order.append(list(db.events)))
    channel = deliver(valid_event, lambda cursor, event: None)
    assert order == [["commit", "commit"]]
    assert [call[0] for call in channel.calls] == ["ack"]


def test_no_fault_when_course_does_not_match(valid_event, settings, crash):
    faults.fault_after_commit(crash_settings(settings, "INT0010"), valid_event, False)


def test_no_fault_when_mode_is_none(valid_event, settings, crash):
    config = dataclasses.replace(settings, fault_mode="none", fault_course_code="INT0001")
    faults.fault_after_commit(config, valid_event, False)


def test_no_fault_on_redelivery(valid_event, settings, crash):
    faults.fault_after_commit(crash_settings(settings), valid_event, True)


def test_fault_exits_when_configured(valid_event, settings, crash):
    with pytest.raises(Crashed):
        faults.fault_after_commit(crash_settings(settings), valid_event, False)

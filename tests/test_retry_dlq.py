import dataclasses
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pika
import pymysql
import pytest

from common import consumer
from common.consumer import DeliveryInfo, process_delivery
from common.errors import PermanentError, TransientError
from common.events import InvalidEvent
from common.faults import fault_before_handler

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("dlq_cli", ROOT / "scripts" / "dlq.py")
dlq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dlq)


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.lastrowid = 7

    def execute(self, sql, params=()):
        self.db.statements.append((sql, params))

    def close(self):
        pass


class FakeDB:
    def __init__(self):
        self.statements = []
        self.events = []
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
        return [params[0] for sql, params in self.statements if sql.startswith("UPDATE delivery_log")]


class FakeChannel:
    def __init__(self, db=None):
        self.calls = []
        self.db = db

    def basic_ack(self, delivery_tag):
        self.calls.append(("ack", delivery_tag))

    def basic_reject(self, delivery_tag, requeue):
        self.calls.append(("reject", delivery_tag, requeue))


class ScriptChannel:
    def __init__(self, messages=None, publish_error=None):
        self.messages = list(messages or [])
        self.calls = []
        self.publish_error = publish_error

    def basic_get(self, queue, auto_ack=False):
        self.calls.append(("get", queue, auto_ack))
        if not self.messages:
            return None, None, None
        return self.messages.pop(0)

    def basic_ack(self, delivery_tag):
        self.calls.append(("ack", delivery_tag))

    def basic_nack(self, delivery_tag, multiple, requeue):
        self.calls.append(("nack", delivery_tag, multiple, requeue))

    def basic_publish(self, exchange, routing_key, body, properties=None, mandatory=False):
        self.calls.append(("publish", exchange, routing_key, body, properties, mandatory))
        if self.publish_error is not None:
            raise self.publish_error

    def confirm_delivery(self):
        self.calls.append(("confirm",))

    def queue_purge(self, queue):
        self.calls.append(("purge", queue))


class ScriptConnection:
    def __init__(self, channel):
        self.channel_obj = channel
        self.is_open = True

    def channel(self):
        return self.channel_obj

    def close(self):
        self.is_open = False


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
def wire(monkeypatch):
    def make():
        db = FakeDB()
        monkeypatch.setattr(consumer, "connect_db", lambda settings: db)
        return db, FakeChannel(db)

    return make


def log_records(capsys):
    records = []
    for line in capsys.readouterr().out.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def test_consumer_does_not_call_basic_nack():
    source = Path(consumer.__file__).read_text(encoding="utf-8")
    assert "basic_nack" not in source


@pytest.mark.parametrize("error", [InvalidEvent("bad event"), PermanentError("unknown course")])
def test_permanent_errors_reject_without_requeue(wire, settings, info, valid_event, capsys, error):
    db, channel = wire()

    def handler(cursor, event):
        raise error

    process_delivery(channel, settings, handler, info, json.dumps(valid_event).encode())
    output = capsys.readouterr().out
    assert channel.calls == [("reject", 5, False)]
    assert "rollback" in db.events
    assert db.statuses() == ["rejected"]
    assert log_records_from(output)[-1]["status"] == "rejected"
    assert "Traceback" not in output


def test_invalid_event_rejects_without_requeue(wire, settings, info, capsys):
    db, channel = wire()
    process_delivery(channel, settings, lambda cursor, event: None, info, b"{bad")
    assert channel.calls == [("reject", 5, False)]
    assert db.statuses() == ["rejected"]
    assert log_records(capsys)[-1]["status"] == "rejected"


@pytest.mark.parametrize(
    "error",
    [
        TransientError("smtp down"),
        pymysql.err.OperationalError(2013, "lost"),
        ConnectionError("connection reset"),
        TimeoutError("timed out"),
        pika.exceptions.AMQPConnectionError("broker down"),
    ],
)
def test_retryable_errors_requeue(wire, settings, info, valid_event, capsys, error):
    db, channel = wire()

    def handler(cursor, event):
        raise error

    process_delivery(channel, settings, handler, info, json.dumps(valid_event).encode())
    assert channel.calls == [("reject", 5, True)]
    assert "rollback" in db.events
    assert db.statuses() == ["retry"]
    captured = capsys.readouterr()
    assert log_records_from(captured.out)[-1]["status"] == "retry"
    assert "Traceback" not in captured.out


def test_unknown_error_prints_traceback_and_requeues(wire, settings, info, valid_event, capsys):
    db, channel = wire()

    def handler(cursor, event):
        raise RuntimeError("boom")

    process_delivery(channel, settings, handler, info, json.dumps(valid_event).encode())
    assert channel.calls == [("reject", 5, True)]
    assert db.statuses() == ["retry"]
    output = capsys.readouterr().out
    assert "Traceback (most recent call last):" in output
    assert "RuntimeError: boom" in output
    assert log_records_from(output)[-1]["status"] == "retry"


def test_fault_before_handler_fail_times(settings, valid_event):
    configured = dataclasses.replace(
        settings,
        fault_mode="fail_times",
        fault_course_code="INT0001",
        fault_fail_times=2,
    )
    with pytest.raises(TransientError):
        fault_before_handler(configured, valid_event, 0)
    with pytest.raises(TransientError):
        fault_before_handler(configured, valid_event, 1)
    fault_before_handler(configured, valid_event, 2)
    other_course = dataclasses.replace(configured, fault_course_code="INT0002")
    fault_before_handler(other_course, valid_event, 0)


def test_fault_before_handler_fail_always(settings, valid_event):
    configured = dataclasses.replace(
        settings,
        fault_mode="fail_always",
        fault_course_code="INT0001",
    )
    with pytest.raises(TransientError):
        fault_before_handler(configured, valid_event, 0)
    with pytest.raises(TransientError):
        fault_before_handler(configured, valid_event, 5)
    other_course = dataclasses.replace(configured, fault_course_code="INT0002")
    fault_before_handler(other_course, valid_event, 0)


def test_fail_always_requeues_before_handler(wire, settings, info, valid_event, capsys):
    db, channel = wire()
    configured = dataclasses.replace(settings, fault_mode="fail_always", fault_course_code="INT0001")
    called = []
    process_delivery(
        channel,
        configured,
        lambda cursor, event: called.append(event["event_id"]),
        info,
        json.dumps(valid_event).encode(),
    )
    assert called == []
    assert channel.calls == [("reject", 5, True)]
    assert db.statuses() == ["retry"]
    assert "Traceback" not in capsys.readouterr().out


def test_fail_times_uses_delivery_count_from_the_message(wire, settings, info, valid_event):
    configured = dataclasses.replace(
        settings,
        fault_mode="fail_times",
        fault_course_code="INT0001",
        fault_fail_times=2,
    )
    body = json.dumps(valid_event).encode()
    db, channel = wire()
    called = []
    process_delivery(
        channel,
        configured,
        lambda cursor, event: called.append(1),
        dataclasses.replace(info, delivery_count=1),
        body,
    )
    assert called == []
    assert channel.calls == [("reject", 5, True)]

    db, channel = wire()
    called = []
    process_delivery(
        channel,
        configured,
        lambda cursor, event: called.append(1),
        dataclasses.replace(info, delivery_count=2),
        body,
    )
    assert called == [1]
    assert channel.calls[0][0] == "ack"
    assert db.statuses() == ["success"]


def log_records_from(output):
    records = []
    for line in output.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def install_script(monkeypatch, channel):
    monkeypatch.setattr(dlq, "load_settings", lambda env: object())
    monkeypatch.setattr(dlq, "connect", lambda settings: ScriptConnection(channel))
    return channel


def test_list_prints_messages_and_nacks_them_back(monkeypatch, capsys):
    body = b'{"event_id":"evt-1"}'
    first = (
        SimpleNamespace(delivery_tag=4),
        SimpleNamespace(message_id="evt-1", headers={"x-death": [{"reason": "rejected", "queue": "finance.enrolled.q"}]}),
        body,
    )
    second = (
        SimpleNamespace(delivery_tag=9),
        SimpleNamespace(message_id="evt-2", headers={"x-death": [{"reason": "delivery_limit"}]}),
        b'{"event_id":"evt-2"}',
    )
    channel = install_script(monkeypatch, ScriptChannel([first, second]))
    assert dlq.main(["list", "--dlq", "finance.enrolled.dlq"]) == 0
    output = capsys.readouterr().out
    assert "message_id=evt-1" in output
    assert "rejected" in output
    assert body.decode() in output
    assert "message_id=evt-2" in output
    assert "delivery_limit" in output
    gets = [call for call in channel.calls if call[0] == "get"]
    assert gets == [("get", "finance.enrolled.dlq", False)] * 3
    assert channel.calls[-1] == ("nack", 9, True, True)
    assert not any(call[0] == "ack" for call in channel.calls)


def test_list_of_empty_dlq_does_not_nack(monkeypatch):
    channel = install_script(monkeypatch, ScriptChannel())
    assert dlq.main(["list", "--dlq", "analytics.enrolled.dlq"]) == 0
    assert channel.calls == [("get", "analytics.enrolled.dlq", False)]


def test_replay_confirms_before_acking_and_drops_broker_headers(monkeypatch, capsys):
    body = b'{"event_id":"evt-1"}'
    properties = SimpleNamespace(
        message_id="evt-1",
        content_type="application/json",
        delivery_mode=2,
        type="student.enrolled",
        headers={
            "x-death": [{"reason": "delivery_limit", "queue": "notification.enrolled.q"}],
            "x-first-death-reason": "delivery_limit",
            "x-last-death-queue": "notification.enrolled.q",
            "x-delivery-count": 4,
            "trace": "keep",
        },
    )
    message = (SimpleNamespace(delivery_tag=3), properties, body)
    channel = install_script(monkeypatch, ScriptChannel([message, message]))
    assert dlq.main(
        ["replay", "--dlq", "notification.enrolled.dlq", "--queue", "notification.enrolled.q", "--limit", "1"]
    ) == 0
    names = [call[0] for call in channel.calls]
    assert names.index("confirm") < names.index("publish") < names.index("ack")
    publish = next(call for call in channel.calls if call[0] == "publish")
    _, exchange, routing_key, published_body, published_properties, mandatory = publish
    assert exchange == ""
    assert routing_key == "notification.enrolled.q"
    assert published_body == body
    assert mandatory is True
    assert published_properties.message_id == "evt-1"
    assert published_properties.type == "student.enrolled"
    assert published_properties.headers == {"trace": "keep"}
    assert channel.calls[-1] == ("ack", 3)
    assert "replayed=1" in capsys.readouterr().out
    assert names.count("publish") == 1


def test_replay_does_not_ack_when_publish_is_not_confirmed(monkeypatch):
    message = (
        SimpleNamespace(delivery_tag=8),
        SimpleNamespace(message_id="evt-9", headers=None, content_type=None, delivery_mode=None, type=None),
        b"{}",
    )
    channel = install_script(monkeypatch, ScriptChannel([message], publish_error=RuntimeError("nack")))
    with pytest.raises(RuntimeError, match="nack"):
        dlq.main(["replay", "--dlq", "s1.finance.work.dlq", "--queue", "s1.finance.work", "--limit", "5"])
    assert any(call[0] == "confirm" for call in channel.calls)
    assert any(call[0] == "publish" for call in channel.calls)
    assert not any(call[0] == "ack" for call in channel.calls)


@pytest.mark.parametrize("error", [pika.exceptions.UnroutableError([]), pika.exceptions.NackError([])])
def test_replay_reports_unroutable_or_nacked_publish_and_keeps_message(monkeypatch, capsys, error):
    message = (
        SimpleNamespace(delivery_tag=8),
        SimpleNamespace(message_id="evt-9", headers=None, content_type=None, delivery_mode=None, type=None),
        b"{}",
    )
    channel = install_script(monkeypatch, ScriptChannel([message], publish_error=error))
    code = dlq.main(["replay", "--dlq", "s1.finance.work.dlq", "--queue", "s1.finance.work", "--limit", "5"])
    assert code == 1
    assert not any(call[0] == "ack" for call in channel.calls)
    assert "message stays in s1.finance.work.dlq" in capsys.readouterr().err


def test_purge_requires_yes(monkeypatch, capsys):
    def fail_connect(settings):
        raise AssertionError("connect should not be called")

    monkeypatch.setattr(dlq, "connect", fail_connect)
    assert dlq.main(["purge", "--dlq", "lms.enrolled.dlq"]) == 2
    assert "requires --yes" in capsys.readouterr().err


def test_purge_with_yes_purges_the_named_queue(monkeypatch, capsys):
    channel = install_script(monkeypatch, ScriptChannel())
    assert dlq.main(["purge", "--dlq", "lms.enrolled.dlq", "--yes"]) == 0
    assert channel.calls == [("purge", "lms.enrolled.dlq")]
    assert "purged lms.enrolled.dlq" in capsys.readouterr().out


def test_dlq_command_reads_host_environment(monkeypatch):
    resolved = {"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p", "RABBITMQ_HOST": "localhost"}
    seen = []

    class FakeConnection:
        is_open = False

        def channel(self):
            return SimpleNamespace(queue_purge=lambda queue: None)

    def fake_connect(settings):
        seen.append(settings)
        return FakeConnection()

    monkeypatch.setattr(dlq, "resolve_host_env", lambda: resolved)
    monkeypatch.setattr(dlq, "connect", fake_connect)
    assert dlq.main(["purge", "--dlq", "finance.enrolled.dlq", "--yes"]) == 0
    assert seen[0].rabbitmq_user == "u"
    assert seen[0].rabbitmq_host == "localhost"

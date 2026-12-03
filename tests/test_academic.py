import asyncio
import dataclasses
import json
import os
import socket
from unittest.mock import Mock

os.environ.setdefault("RABBITMQ_USER", "u")
os.environ.setdefault("RABBITMQ_PASSWORD", "p")
os.environ.setdefault("DB_NAME", "academic_db")
os.environ.setdefault("DB_USER", "academic_user")
os.environ.setdefault("DB_PASSWORD", "x")

import pymysql
import pytest
from pika.exceptions import AMQPConnectionError, NackError, UnroutableError

from academic.main import create_app
from academic.publisher import PublishError, publish, route_for
from academic import publisher
from academic import outbox_relay
from common.config import Settings
from common.errors import ConfigError

STUDENT = {
    "student_id": "SV001",
    "full_name": "Sinh vien gia lap 001",
    "email": "sv001@example.test",
}
COURSE = {"course_code": "INT0001", "course_name": "Nhap mon", "credits": 3}
VALID_BODY = {"student_id": "SV001", "course_code": "INT0001", "semester": "2026-1"}


class RecordingCursor:
    def __init__(self, student, course, duplicate: bool = False) -> None:
        self.student = student
        self.course = course
        self.duplicate = duplicate
        self.executed: list[tuple[str, tuple | None]] = []
        self.last_sql = ""

    def execute(self, sql: str, params=None) -> None:
        self.executed.append((sql, params))
        self.last_sql = sql
        if self.duplicate and "INSERT INTO enrollments" in sql:
            raise pymysql.err.IntegrityError(1062, "Duplicate entry")

    def fetchone(self):
        if "FROM students" in self.last_sql:
            return self.student
        if "FROM courses" in self.last_sql:
            return self.course
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class RecordingConnection:
    def __init__(self, cursor: RecordingCursor) -> None:
        self.cursor_obj = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self, cursor_class=None):
        return self.cursor_obj

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed = True


class FakeChannel:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.confirmed = False
        self.declared: list[tuple] = []
        self.published = None

    def confirm_delivery(self) -> None:
        self.confirmed = True

    def exchange_declare(self, exchange: str, exchange_type: str, durable: bool) -> None:
        self.declared.append((exchange, exchange_type, durable))

    def basic_publish(self, exchange, routing_key, body, properties, mandatory) -> None:
        if self.error is not None:
            raise self.error
        self.published = {
            "exchange": exchange,
            "routing_key": routing_key,
            "body": body,
            "properties": properties,
            "mandatory": mandatory,
        }


class FakeConnection:
    def __init__(self, channel: FakeChannel) -> None:
        self._channel = channel
        self.closed = False

    def channel(self) -> FakeChannel:
        return self._channel

    def close(self) -> None:
        self.closed = True


def call(app, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | list | None]:
    body = b"" if payload is None else json.dumps(payload).encode()
    headers = []
    if payload is not None:
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    sent = {"done": False}

    async def receive():
        if sent["done"]:
            return {"type": "http.disconnect"}
        sent["done"] = True
        return {"type": "http.request", "body": body, "more_body": False}

    messages = []

    async def send(message):
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    start = next(message for message in messages if message["type"] == "http.response.start")
    raw = b"".join(
        message.get("body", b"") for message in messages if message["type"] == "http.response.body"
    )
    return start["status"], json.loads(raw) if raw else None


def install_db(monkeypatch, cursor: RecordingCursor) -> RecordingConnection:
    connection = RecordingConnection(cursor)

    def connect_db(settings, attempts: int = 10):
        return connection

    monkeypatch.setattr("academic.service.connect_db", connect_db)
    return connection


def test_health(settings):
    status, body = call(create_app(settings), "GET", "/health")
    assert status == 200
    assert body == {"status": "ok"}


def test_enroll_publishes_after_commit(monkeypatch, settings):
    cursor = RecordingCursor(STUDENT, COURSE)
    connection = install_db(monkeypatch, cursor)
    published = []

    def fake_publish(settings_arg, event, mode):
        assert connection.commits == 1
        published.append((event, mode))

    monkeypatch.setattr("academic.service.publish", fake_publish)
    status, body = call(create_app(settings), "POST", "/enrollments", VALID_BODY)
    assert status == 201
    assert body["enrollment_id"].startswith("ENR-")
    assert len(body["enrollment_id"]) == 16
    assert body["event_id"] == published[0][0]["event_id"]
    assert published[0][1] == "pubsub"
    sql_text = "\n".join(sql for sql, _ in cursor.executed)
    assert "INSERT INTO enrollments" in sql_text
    assert "INSERT INTO outbox" not in sql_text
    assert "status" in sql_text and "'pending'" in sql_text
    assert "status = 'published'" in sql_text
    assert connection.commits == 2
    assert connection.rollbacks == 0
    assert connection.closed is True


def test_outbox_api_commits_one_event(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    cursor = RecordingCursor(STUDENT, COURSE)
    connection = install_db(monkeypatch, cursor)
    direct_publish = Mock()
    monkeypatch.setattr("academic.service.publish", direct_publish)
    app = create_app(dataclasses.replace(settings, outbox_enabled=True))
    status, body = call(app, "POST", "/enrollments", VALID_BODY)
    assert status == 201
    inserts = [(sql, params) for sql, params in cursor.executed if "INSERT INTO" in sql]
    assert [sql.split()[2] for sql, _ in inserts] == ["enrollments", "published_events", "outbox"]
    _, published, outbox = (params for _, params in inserts)
    assert outbox == (body["event_id"], published[3], published[4])
    assert json.loads(outbox[1])["event_id"] == published[0] == body["event_id"]
    assert json.loads(outbox[1])["data"]["enrollment_id"] == published[1] == body["enrollment_id"]
    assert connection.commits == 1
    direct_publish.assert_not_called()


def test_outbox_write_failure_prevents_commit(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    connection = install_db(monkeypatch, RecordingCursor(STUDENT, COURSE))
    insert = Mock(side_effect=pymysql.OperationalError(1205, "lock timeout"))
    monkeypatch.setattr("academic.service.insert_outbox_event", insert)
    direct_publish = Mock()
    monkeypatch.setattr("academic.service.publish", direct_publish)
    app = create_app(dataclasses.replace(settings, outbox_enabled=True))
    with pytest.raises(pymysql.OperationalError):
        call(app, "POST", "/enrollments", VALID_BODY)
    assert connection.commits == 0
    assert connection.closed
    direct_publish.assert_not_called()


def test_relay_retries_saved_event(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, valid_event: dict
) -> None:
    cursor = RecordingCursor(STUDENT, COURSE)
    connection = RecordingConnection(cursor)
    monkeypatch.setattr(outbox_relay, "connect_db", lambda _: connection)
    row = {"event_id": valid_event["event_id"], "payload": json.dumps(valid_event), "mode": "work_queue"}
    monkeypatch.setattr(outbox_relay, "pending_outbox_events", lambda _: [row])
    send = Mock(side_effect=[PublishError("broker down"), None])
    monkeypatch.setattr(outbox_relay, "publish", send)

    outbox_relay.relay_batch(settings)
    assert connection.commits == 1
    assert len(cursor.executed) == 1
    assert "SET last_error" in cursor.executed[0][0]
    assert cursor.executed[0][1] == ("broker down", row["event_id"])

    outbox_relay.relay_batch(settings)
    assert send.call_count == 2
    assert all(call.args == (settings, valid_event, "work_queue") for call in send.call_args_list)
    assert "SET sent_at" in cursor.executed[1][0]
    assert "status = 'published'" in cursor.executed[2][0]
    assert cursor.executed[1][1] == cursor.executed[2][1]
    assert cursor.executed[1][1][1] == row["event_id"]
    assert connection.commits == 2


def test_disabled_relay_stays_alive_without_publishing(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    monkeypatch.setattr(outbox_relay, "load_settings", lambda: settings)
    batch = Mock()
    idle = Mock()
    monkeypatch.setattr(outbox_relay, "relay_batch", batch)
    monkeypatch.setattr(outbox_relay, "wait_forever", idle)
    outbox_relay.main()
    idle.assert_called_once_with()
    batch.assert_not_called()


def test_missing_student_returns_404(monkeypatch, settings):
    cursor = RecordingCursor(None, COURSE)
    connection = install_db(monkeypatch, cursor)
    monkeypatch.setattr("academic.service.publish", lambda *args: pytest.fail("published"))
    status, body = call(create_app(settings), "POST", "/enrollments", VALID_BODY)
    assert status == 404
    assert body == {"detail": "student not found"}
    assert connection.commits == 0
    assert not any("INSERT" in sql for sql, _ in cursor.executed)


def test_missing_course_returns_404(monkeypatch, settings):
    cursor = RecordingCursor(STUDENT, None)
    connection = install_db(monkeypatch, cursor)
    monkeypatch.setattr("academic.service.publish", lambda *args: pytest.fail("published"))
    status, body = call(create_app(settings), "POST", "/enrollments", VALID_BODY)
    assert status == 404
    assert body == {"detail": "course not found"}
    assert connection.commits == 0
    assert not any("INSERT" in sql for sql, _ in cursor.executed)


def test_duplicate_enrollment_returns_409(monkeypatch, settings):
    cursor = RecordingCursor(STUDENT, COURSE, duplicate=True)
    connection = install_db(monkeypatch, cursor)
    monkeypatch.setattr("academic.service.publish", lambda *args: pytest.fail("published"))
    status, body = call(create_app(settings), "POST", "/enrollments", VALID_BODY)
    assert status == 409
    assert body == {"detail": "enrollment already exists"}
    assert connection.commits == 0
    assert connection.rollbacks == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"student_id": "SV001", "course_code": "INT0001", "semester": "2026-9"},
        {"student_id": "SV1", "course_code": "INT0001", "semester": "2026-1"},
        {"student_id": "SV001", "course_code": "CS0001", "semester": "2026-1"},
        {
            "student_id": "SV001",
            "course_code": "INT0001",
            "semester": "2026-1",
            "email": "sv001@example.test",
            "credits": 3,
        },
    ],
)
def test_invalid_request_returns_422(monkeypatch, settings, payload):
    monkeypatch.setattr("academic.service.connect_db", lambda *args, **kwargs: pytest.fail("db"))
    status, body = call(create_app(settings), "POST", "/enrollments", payload)
    assert status == 422
    assert "detail" in body


def test_publish_failure_returns_503_and_marks_failed(monkeypatch, settings):
    cursor = RecordingCursor(STUDENT, COURSE)
    connection = install_db(monkeypatch, cursor)

    def fake_publish(settings_arg, event, mode):
        assert connection.commits == 1
        raise PublishError("unroutable message")

    monkeypatch.setattr("academic.service.publish", fake_publish)
    status, body = call(create_app(settings), "POST", "/enrollments", VALID_BODY)
    assert status == 503
    assert body["detail"] == "unroutable message"
    assert body["enrollment_id"].startswith("ENR-")
    assert body["event_id"]
    failed = [sql for sql, _ in cursor.executed if "status = 'failed'" in sql]
    assert len(failed) == 1
    error_params = [params for sql, params in cursor.executed if "status = 'failed'" in sql][0]
    assert error_params[0] == "unroutable message"
    assert error_params[1] == body["event_id"]
    assert connection.commits == 2
    assert connection.closed is True


def test_unknown_mode_stops_startup(settings):
    with pytest.raises(ConfigError, match="unknown publish mode"):
        create_app(dataclasses.replace(settings, publish_mode="fanout"))


@pytest.mark.parametrize(
    ("mode", "exchange", "routing_key"),
    [
        ("work_queue", "", "s1.finance.work"),
        ("pubsub", "academic.events", "student.enrolled"),
    ],
)
def test_route_for(mode, exchange, routing_key):
    assert route_for(mode) == (exchange, routing_key)


def test_publish_confirms_persistent_message(monkeypatch, settings, valid_event):
    channel = FakeChannel()
    connection = FakeConnection(channel)
    seen_attempts = []

    def fake_connect(settings_arg, attempts=30):
        seen_attempts.append(attempts)
        return connection

    monkeypatch.setattr(publisher, "connect", fake_connect)
    publish(settings, valid_event, "pubsub")
    assert seen_attempts == [2]
    assert channel.confirmed is True
    assert channel.declared == [("academic.events", "topic", True)]
    assert channel.published["exchange"] == "academic.events"
    assert channel.published["routing_key"] == "student.enrolled"
    assert channel.published["mandatory"] is True
    assert json.loads(channel.published["body"]) == valid_event
    properties = channel.published["properties"]
    assert properties.delivery_mode == 2
    assert properties.content_type == "application/json"
    assert properties.message_id == valid_event["event_id"]
    assert properties.type == "student.enrolled"
    assert connection.closed is True


def test_work_queue_publish_skips_exchange_declare(monkeypatch, settings, valid_event):
    channel = FakeChannel()
    monkeypatch.setattr(publisher, "connect", lambda settings_arg, attempts=30: FakeConnection(channel))
    publish(settings, valid_event, "work_queue")
    assert channel.declared == []
    assert channel.published["exchange"] == ""
    assert channel.published["routing_key"] == "s1.finance.work"


CONNECTION_ERRORS = (AMQPConnectionError, OSError)


@pytest.mark.parametrize(
    "error",
    [
        UnroutableError([]),
        NackError([]),
        AMQPConnectionError("broker down"),
        socket.gaierror(-2, "Name or service not known"),
        ConnectionRefusedError("connection refused"),
    ],
)
def test_broker_errors_become_publish_error(monkeypatch, settings, valid_event, error):
    channel = FakeChannel(error=error)

    def fake_connect(settings_arg, attempts=30):
        if isinstance(error, CONNECTION_ERRORS):
            raise error
        return FakeConnection(channel)

    monkeypatch.setattr(publisher, "connect", fake_connect)
    with pytest.raises(PublishError, match="publish failed"):
        publish(settings, valid_event, "pubsub")

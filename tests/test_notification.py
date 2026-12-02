from email.message import EmailMessage
import json
import smtplib
from typing import Any

import pymysql
import pytest

from common import consumer
from common.config import load_settings
from common.consumer import DeliveryInfo, process_delivery
from common.errors import TransientError
from notification import mailer, worker
from notification.handler import build_handler
from notification.mailer import (
    SENDER_ADDRESS,
    SMTP_TIMEOUT_SECONDS,
    build_enrollment_email,
    build_subject,
    send_email,
)


class FakeCursor:
    def __init__(self, events: list[str] | None = None, duplicate: bool = False) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.events = events if events is not None else []
        self.duplicate = duplicate
        self.lastrowid = 11

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        if self.duplicate and "INSERT INTO processed_events" in sql:
            raise pymysql.err.IntegrityError(1062, "Duplicate entry")
        self.calls.append((sql, params))
        self.events.append("sql")

    def close(self) -> None:
        pass


class FakeDB:
    def __init__(self, duplicate: bool = False) -> None:
        self.duplicate = duplicate
        self.cursors: list[FakeCursor] = []
        self.events: list[str] = []
        self.closed = False

    def cursor(self) -> FakeCursor:
        cur = FakeCursor(events=self.events, duplicate=self.duplicate)
        self.cursors.append(cur)
        return cur

    def commit(self) -> None:
        self.events.append("commit")

    def rollback(self) -> None:
        self.events.append("rollback")

    def close(self) -> None:
        self.closed = True


class FakeChannel:
    def __init__(self, db: FakeDB) -> None:
        self.db = db
        self.calls: list[tuple[Any, ...]] = []

    def basic_ack(self, delivery_tag: int) -> None:
        self.calls.append(("ack", delivery_tag, list(self.db.events)))

    def basic_reject(self, delivery_tag: int, requeue: bool) -> None:
        self.calls.append(("reject", delivery_tag, requeue))


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host: str = "", port: int = 0, timeout: float | None = None) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sent: list[EmailMessage] = []
        self.closed = False
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.closed = True

    def send_message(self, message: EmailMessage) -> None:
        self.sent.append(message)


def test_build_enrollment_email_headers_and_body(valid_event: dict[str, Any]) -> None:
    message = build_enrollment_email(valid_event)
    assert message["From"] == SENDER_ADDRESS
    assert message["To"] == "sv001@example.test"
    assert message["Subject"] == build_subject("INT0001")
    assert message["Subject"] == "Xác nhận đăng ký học phần INT0001"
    body = message.get_content()
    assert "SV001" in body
    assert "Sinh vien gia lap 001" in body
    assert "INT0001" in body
    assert "3" in body
    assert "2026-1" in body
    assert valid_event["event_id"] in body


def test_build_enrollment_email_does_not_claim_paid(valid_event: dict[str, Any]) -> None:
    message = build_enrollment_email(valid_event)
    combined = f"{message['Subject']}\n{message.get_content()}".lower()
    assert "thanh toán" not in combined
    assert "đã đóng" not in combined
    assert "paid" not in combined


def test_send_email_uses_smtp_host_port_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
    valid_event: dict[str, Any],
) -> None:
    FakeSMTP.instances.clear()
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    message = build_enrollment_email(valid_event)
    send_email(message, "mailpit", 1025)
    assert len(FakeSMTP.instances) == 1
    smtp_client = FakeSMTP.instances[0]
    assert smtp_client.host == "mailpit"
    assert smtp_client.port == 1025
    assert smtp_client.timeout == SMTP_TIMEOUT_SECONDS
    assert smtp_client.timeout > 0
    assert smtp_client.sent == [message]
    assert smtp_client.closed is True


def test_handler_sends_email_before_inserting_notification(valid_event: dict[str, Any]) -> None:
    events: list[str] = []
    sent_messages: list[EmailMessage] = []
    cursor = FakeCursor(events=events)

    def fake_sender(message: EmailMessage) -> None:
        events.append("mail")
        sent_messages.append(message)

    handler = build_handler("mailpit", 1025, sender=fake_sender)
    handler(cursor, valid_event)
    assert events == ["mail", "sql"]
    assert len(sent_messages) == 1
    assert len(cursor.calls) == 1
    sql, params = cursor.calls[0]
    assert "INSERT INTO sent_notifications" in sql
    assert params == (
        valid_event["event_id"],
        "sv001@example.test",
        "Xác nhận đăng ký học phần INT0001",
    )


@pytest.mark.parametrize(
    "smtp_error",
    [
        smtplib.SMTPConnectError(421, b"service not available"),
        smtplib.SMTPServerDisconnected("connection unexpectedly closed"),
        ConnectionRefusedError("mailpit refused"),
        TimeoutError("smtp timed out"),
    ],
)
def test_handler_wraps_smtp_errors_as_transient_error(
    valid_event: dict[str, Any],
    smtp_error: Exception,
) -> None:
    cursor = FakeCursor()

    def failing_sender(message: EmailMessage) -> None:
        raise smtp_error

    handler = build_handler("mailpit", 1025, sender=failing_sender)
    with pytest.raises(TransientError):
        handler(cursor, valid_event)
    assert cursor.calls == []


def test_process_delivery_acks_after_commit_and_logs_event_id(
    monkeypatch: pytest.MonkeyPatch,
    valid_event: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = FakeDB()
    channel = FakeChannel(db)
    monkeypatch.setattr(consumer, "connect_db", lambda s: db)
    sent_messages: list[EmailMessage] = []
    notification_settings = load_settings(
        {
            "RABBITMQ_USER": "u",
            "RABBITMQ_PASSWORD": "p",
            "DB_NAME": "notification_db",
            "DB_USER": "notification_user",
            "DB_PASSWORD": "x",
            "WORKER_ID": "notification",
            "SMTP_HOST": "mailpit",
            "SMTP_PORT": "1025",
        }
    )
    info = DeliveryInfo(
        service="notification",
        queue="notification.enrolled.q",
        worker_id="notification",
        delivery_tag=3,
        redelivered=False,
        delivery_count=0,
        event_id=valid_event["event_id"],
    )
    handler = build_handler("mailpit", 1025, sender=sent_messages.append)
    process_delivery(channel, notification_settings, handler, info, json.dumps(valid_event).encode())
    assert len(sent_messages) == 1
    assert channel.calls[0][0] == "ack"
    assert channel.calls[0][1] == 3
    assert channel.calls[0][2][-1] == "commit"
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r["status"] for r in records] == ["received", "success"]
    assert all(r["event_id"] == valid_event["event_id"] for r in records)
    assert all(r["service"] == "notification" for r in records)
    assert all(r["queue"] == "notification.enrolled.q" for r in records)


def test_process_delivery_skips_duplicate_without_resending_email(
    monkeypatch: pytest.MonkeyPatch,
    valid_event: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = FakeDB(duplicate=True)
    channel = FakeChannel(db)
    monkeypatch.setattr(consumer, "connect_db", lambda s: db)
    sent_messages: list[EmailMessage] = []
    notification_settings = load_settings(
        {
            "RABBITMQ_USER": "u",
            "RABBITMQ_PASSWORD": "p",
            "DB_NAME": "notification_db",
            "DB_USER": "notification_user",
            "DB_PASSWORD": "x",
            "WORKER_ID": "notification",
        }
    )
    info = DeliveryInfo(
        service="notification",
        queue="notification.enrolled.q",
        worker_id="notification",
        delivery_tag=4,
        redelivered=True,
        delivery_count=1,
        event_id=valid_event["event_id"],
    )
    handler = build_handler("mailpit", 1025, sender=sent_messages.append)
    process_delivery(channel, notification_settings, handler, info, json.dumps(valid_event).encode())
    assert sent_messages == []
    assert channel.calls[0][0] == "ack"
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r["status"] for r in records] == ["received", "duplicate"]
    assert records[-1]["event_id"] == valid_event["event_id"]


def test_worker_wires_notification_consumer(
    monkeypatch: pytest.MonkeyPatch,
    valid_event: dict[str, Any],
) -> None:
    env = {
        "RABBITMQ_USER": "u",
        "RABBITMQ_PASSWORD": "p",
        "WORKER_ID": "notification",
        "SMTP_HOST": "mailpit-test",
        "SMTP_PORT": "2525",
    }
    captured: dict[str, Any] = {}

    def fake_run_consumer(
        settings: Any,
        service: str,
        queue_name: str,
        dlq_name: str,
        handler: Any,
        binding_key: str | None = None,
    ) -> None:
        captured.update(
            settings=settings,
            service=service,
            queue=queue_name,
            dlq=dlq_name,
            handler=handler,
            binding_key=binding_key,
        )

    FakeSMTP.instances.clear()
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(worker, "load_settings", lambda: load_settings(env))
    monkeypatch.setattr(worker, "run_consumer", fake_run_consumer)
    worker.main()
    assert captured["service"] == "notification"
    assert captured["queue"] == "notification.enrolled.q"
    assert captured["dlq"] == "notification.enrolled.dlq"
    assert captured["binding_key"] == "student.enrolled"
    cursor = FakeCursor()
    captured["handler"](cursor, valid_event)
    assert len(FakeSMTP.instances) == 1
    assert FakeSMTP.instances[0].host == "mailpit-test"
    assert FakeSMTP.instances[0].port == 2525
